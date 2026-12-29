# KLab: disposable Windows kernel-testing VM, drivable by an agent (opencode)

A disposable Hyper-V VM for testing drivers and software that interact with the kernel.
It installs without human intervention, and everything is driven via JSON from an AI agent.

## Install (once)

1. **ISO**: put a Windows 11 x64 ISO in `Images\`. Recommended: *Windows 11 Enterprise
   Evaluation* (free, 90 days) from https://www.microsoft.com/evalcenter/evaluate-windows-11-enterprise
   (a retail Windows 10/11 ISO works too; the Pro edition is then selected).
2. **Double-click `setup.cmd`** (it requests elevation by itself):
   - 1st pass: enables Hyper-V → **reboot the PC** → run `setup.cmd` again
   - 2nd pass: isolated switch + NAT, KDNET firewall rule, VM build from the ISO,
     automatic provisioning, then the `clean` checkpoint. Allow 15 to 30 min, unattended.
3. **Log off and back on to Windows** (once): your account is added to the
   *Hyper-V Administrators* group, which lets you drive the VM without an admin terminal.
4. Check: `lab.cmd doctor` → `"ready": true`

> Disk space: you need about 29 GB free on C:. The VM takes 15 to 20 (40 GB max dynamic
> VHDX). Delete the ISO after the build and empty `Artifacts\` from time to time.

## Use with opencode

```
cd <this folder>
opencode
```
opencode loads automatically:
- `AGENTS.md`: the agent manual (rules, test loop, result interpretation)
- `.opencode/tool/lab.ts`: 8 typed tools (`lab_cycle`, `lab_exec`, `lab_kd`, `lab_crash`, ...)
- `.opencode/command/`: `/test-driver <path.sys>`, `/crash-triage`, `/lab-check`

Recommended first test: `/lab-check`. It compiles the sample driver then verifies the 3
possible outcomes (pass, controlled BSOD, null deref with the source line).

## Manual use (CLI)

```
lab.cmd help                                   # (or ./lab in bash)
lab.cmd status
lab.cmd revert                                 # back to the clean state in seconds
lab.cmd sign my_driver.sys
lab.cmd cycle my_driver.sys -Test test.ps1 -TestArgs "ping"
lab.cmd cycle my_driver.sys -Verifier
lab.cmd exec "Get-Service | ? Status -eq Running | select -First 5"
lab.cmd analyze                                # latest dump → !analyze -v as JSON
lab.cmd kd-start ; lab.cmd kd-log -Tail 50     # live debugger + DbgPrint
lab.cmd screenshot
```
Graphical debugger in parallel (human): `lab.cmd info` prints the `windbg -k net:...`
line (only one debugger at a time on KDNET: stop the broker first, `lab.cmd kd-stop`).

## Architecture

| Element | Role |
|---|---|
| Hyper-V Gen2, Secure Boot off, 4 vCPU / 4 GB fixed | *standard* checkpoints (RAM included): revert restores an already-booted VM |
| Internal switch `KLabSwitch` 192.168.250.0/24 + NAT | fixed IPs (host .1, guest .10), required by KDNET |
| PowerShell Direct (VMBus) | execution and file transfer without a network, so it works even if a driver breaks the network stack. WinRM fallback |
| KDNET + `scripts/kdbroker.py` | kd.exe held by a daemon, commands over local HTTP, logs all DbgPrint |
| Kernel dump + `NMICrashDump` | BSOD → `MEMORY.DMP`; guest frozen → `lab nmi` → dump |
| Hyper-V event 18590 | the guest reports the bugcheck to the hypervisor: immediate host-side detection |
| `lab.ps1` | single CLI, stable JSON output `{ok,data,error,hint}` |

Files: `lab.config.json` (settings), `scripts\host-setup.ps1`, `scripts\build-vm.ps1`,
`scripts\guest\*` (unattend + provisioning), `scripts\sign-driver.ps1`,
`..\Resources\Examples\klabsample\`.

## Troubleshooting

- `setup.cmd` fails with "Timeout provisioning": open the VM in the Hyper-V Manager to
  watch the screen. Guest logs are in `C:\Lab\provision.log`. Retry with
  `scripts\build-vm.ps1 -Force`.
- `permission` in the errors: log off and back on to your Windows session, or run
  opencode as admin.
- Another NAT already exists (Docker, WSL...): the guest won't have internet. That does
  not interfere with testing.
- Hyper-V active on the host: VirtualBox/VMware switch to compatibility mode (slower),
  and some anti-cheats refuse to run. To disable: `bcdedit /set hypervisorlaunchtype off`
  + reboot (re-enable with `auto`).
- KDNET won't connect: `lab.cmd exec "bcdedit /dbgsettings"` (hostip must be
  192.168.250.1), check that the "KLab KDNET" firewall rule is present on the host,
  then `lab.cmd restart`.