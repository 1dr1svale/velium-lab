/**
 * KLab (integrated into lab\.opencode\tool - ROOT patched to lab\VM)
 * Original: VM\.opencode\tool\lab.ts - opencode custom tools for the kernel test VM (Hyper-V).
 * Each tool is a typed wrapper over lab.ps1 (which prints a JSON envelope
 * { ok, command, data, error, hint, ms }). Tool names: lab_<export>.
 */
import { tool } from "@opencode-ai/plugin"
import { spawn } from "node:child_process"
import { readFileSync } from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "VM")
const LAB = path.join(ROOT, "lab.ps1")
const z = tool.schema

function runLab(args: string[], abort?: AbortSignal, timeoutMs = 45 * 60_000): Promise<string> {
  return new Promise((resolve) => {
    const p = spawn("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", LAB, ...args], {
      cwd: ROOT,
      windowsHide: true,
    })
    let out = ""
    let err = ""
    p.stdout.on("data", (d) => (out += d.toString("utf8")))
    p.stderr.on("data", (d) => (err += d.toString("utf8")))
    const kill = () => {
      try { p.kill() } catch {}
    }
    const t = setTimeout(kill, timeoutMs)
    abort?.addEventListener("abort", kill)
    p.on("close", (code) => {
      clearTimeout(t)
      const s = out.trim()
      if (s) return resolve(s)
      resolve(JSON.stringify({ ok: false, error: err.trim() || `lab.ps1 exited with ${code} and no output` }))
    })
  })
}

/** Builds the CLI arguments: undefined/false are dropped, true -> switch. */
function argv(positional: (string | undefined)[], opts: Record<string, string | number | boolean | undefined>) {
  const a = positional.filter((x): x is string => !!x)
  for (const [k, v] of Object.entries(opts)) {
    if (v === undefined || v === false || v === "") continue
    a.push(`-${k}`)
    if (v !== true) a.push(String(v))
  }
  return a
}

export const vm = tool({
  description:
    "Control the KLab VM (Windows guest for kernel tests). status = full state (guest, boot config, kd, recent crashes). " +
    "revert = back to the 'clean' checkpoint in a few seconds (DO THIS before every test). doctor = environment check. " +
    "nmi = force a BSOD+dump when the guest hangs.",
  args: {
    action: z.enum(["status", "doctor", "info", "start", "stop", "restart", "wait", "revert", "snapshot", "snapshots", "snapshot-delete", "nmi"]),
    name: z.string().optional().describe("Checkpoint name (revert/snapshot/snapshot-delete). Default for revert: clean"),
    force: z.boolean().optional().describe("stop/restart: hard power-off/reset"),
    timeout: z.number().optional().describe("Seconds (start/wait)"),
  },
  async execute(a, ctx) {
    return runLab(argv([a.action, a.name], { Force: a.force, Timeout: a.timeout }), ctx.abort)
  },
})

export const exec = tool({
  description:
    "Run PowerShell code IN THE GUEST (admin, cwd C:\\Tests). Returns stdout, stderr, exitCode. " +
    "`exit N` is supported. If the guest crashes during execution: guestLost=true + crash diagnostics.",
  args: {
    code: z.string().describe("PowerShell code run in the guest"),
    timeout: z.number().optional().describe("Seconds, default 300"),
  },
  async execute(a, ctx) {
    const b64 = Buffer.from(a.code, "utf8").toString("base64")
    return runLab(argv(["exec"], { CodeB64: b64, Timeout: a.timeout }), ctx.abort)
  },
})

export const files = tool({
  description: "Copy files host<->guest. push: host -> guest (default C:\\Tests\\). pull: guest -> host (default artifacts\\pulled\\).",
  args: {
    action: z.enum(["push", "pull"]),
    src: z.string().describe("Source (host path for push, guest path for pull)"),
    dest: z.string().optional().describe("Destination (ending with \\ = folder)"),
  },
  async execute(a, ctx) {
    return runLab([a.action, a.src, ...(a.dest ? [a.dest] : [])], ctx.abort)
  },
})

export const driver = tool({
  description:
    "Kernel drivers in the guest. install <host .sys|.inf> (copies .sys/.pdb/.cat and creates the service), " +
    "start/stop/remove/query <name> (parsed Win32 error + hint), list, verifier_on <x.sys>/verifier_off/verifier_query.",
  args: {
    action: z.enum(["install", "start", "stop", "remove", "query", "list", "verifier_on", "verifier_off", "verifier_query"]),
    target: z.string().optional().describe("Host .sys/.inf path (install) or service name / x.sys"),
    name: z.string().optional().describe("Service name (install) if different from the file name"),
    verifierFlags: z.string().optional().describe("e.g. '/standard' (default) or '/flags 0x209BB'"),
    force: z.boolean().optional().describe("verifier_on: reboot right away"),
  },
  async execute(a, ctx) {
    if (a.action.startsWith("verifier_")) {
      return runLab(argv(["verifier", a.action.split("_")[1], a.target], { VerifierFlags: a.verifierFlags, Force: a.force }), ctx.abort)
    }
    return runLab(argv(["driver", a.action, a.target], { Name: a.name }), ctx.abort)
  },
})

export const cycle = tool({
  description:
    "MAIN TOOL - full and reproducible driver test: revert clean -> install -> load -> [test] -> unload, " +
    "with automatic detection of BSODs (Hyper-V event, reboot, kd), hangs (NMI -> dump) and load errors. " +
    "On a crash: pulls the dump and returns the !analyze (bugcheck, module, symbol, stack, source line when the .pdb sits next to the .sys). " +
    "verdict: pass | install_failed | load_failed | test_failed | crashed | hang. Everything goes to runDir (result.json, analyze.txt, dbgprint).",
  args: {
    driver: z.string().describe("Host path of the .sys (or .inf). The .pdb next to it is used for symbols."),
    name: z.string().optional().describe("Service name (default: file name)"),
    test: z.string().optional().describe("Host test script (.ps1) or user-mode exe run in the guest after loading"),
    testArgs: z.string().optional().describe("Test arguments"),
    verifier: z.boolean().optional().describe("Enable Driver Verifier on the driver (adds one reboot)"),
    verifierFlags: z.string().optional(),
    noRevert: z.boolean().optional().describe("Do not restore 'clean' (keeps the current state)"),
    noUnload: z.boolean().optional().describe("Do not unload the driver at the end"),
    timeout: z.number().optional().describe("Test timeout in s (default 300) -> beyond that: hang + NMI"),
  },
  async execute(a, ctx) {
    return runLab(
      argv(["cycle", a.driver], {
        Name: a.name, Test: a.test, TestArgs: a.testArgs, Verifier: a.verifier, VerifierFlags: a.verifierFlags,
        NoRevert: a.noRevert, NoUnload: a.noUnload, Timeout: a.timeout,
      }),
      ctx.abort,
    )
  },
})

export const crash = tool({
  description:
    "Post-mortem analysis. check = was there a bugcheck? (Hyper-V + guest events, dumps present). dumps = list. " +
    "analyze = pulls the latest dump (or analyzes a host .dmp) and runs kd !analyze -v -> JSON summary + full log. " +
    "events = System + CodeIntegrity events from the guest (blocked drivers, errors).",
  args: {
    action: z.enum(["check", "dumps", "analyze", "events"]),
    dump: z.string().optional().describe("analyze: host .dmp path (otherwise pulled from the guest)"),
    minutes: z.number().optional().describe("Time window for check/events (default 30)"),
    mini: z.boolean().optional().describe("analyze: use the minidump (faster, less info)"),
    keep: z.boolean().optional().describe("analyze: keep the dump in the guest"),
    symPath: z.string().optional().describe("Extra symbol folder (your driver's .pdb)"),
  },
  async execute(a, ctx) {
    const cmd = { check: "crash-check", dumps: "dumps", analyze: "analyze", events: "events" }[a.action]
    return runLab(argv([cmd, a.dump], { Minutes: a.minutes, Mini: a.mini, Keep: a.keep, SymPath: a.symPath }), ctx.abort)
  },
})

export const kd = tool({
  description:
    "Live kernel debugger (KDNET) through a broker. start (once; connects on the next guest boot), status, " +
    "break (break into the target), cmd (any kd command: !analyze -v, k, lm, dt, !process 0 0, bp...; the target must be broken in or autobreak=true), " +
    "go (resume - REQUIRED after a break, otherwise the guest stays frozen), log (DbgPrint/kd output), stop.",
  args: {
    action: z.enum(["start", "status", "break", "cmd", "go", "log", "stop"]),
    command: z.string().optional().describe("kd command (action=cmd)"),
    autobreak: z.boolean().optional().describe("cmd: break in automatically if the target is running"),
    timeout: z.number().optional().describe("Seconds (cmd default 120)"),
    tail: z.number().optional().describe("log: number of lines (default 200)"),
  },
  async execute(a, ctx) {
    return runLab(argv([`kd-${a.action}`, a.command], { AutoBreak: a.autobreak, Timeout: a.timeout, Tail: a.tail }), ctx.abort)
  },
})

export const screenshot = tool({
  description: "Capture the guest screen (BSOD, dialog, UI app). Returns the PNG as an image attachment.",
  args: {},
  async execute(_a, ctx) {
    const raw = await runLab(["screenshot"], ctx.abort)
    try {
      const j = JSON.parse(raw)
      if (!j.ok) return raw
      const png = readFileSync(j.data.path).toString("base64")
      return {
        title: "KLab screenshot",
        output: raw,
        attachments: [{ type: "file", mime: "image/png", url: `data:image/png;base64,${png}`, filename: path.basename(j.data.path) }],
      }
    } catch {
      return raw
    }
  },
})


