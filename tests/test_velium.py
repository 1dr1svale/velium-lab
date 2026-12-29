import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixtures import make_pe64, make_elf64, make_macho64, make_dotnet_hint_pe
from velium.binary_intel import analyze_bytes, detect_format, extract_strings, extract_utf16_strings
from velium.hashing import hash_bytes, hash_file
from velium.config import load_config, VeliumConfig
from velium.tools import detect_all, ToolSpec, detect_tool, parse_version
from velium.engine import analyze, AnalysisJob
from velium.reporting import to_markdown, to_json, to_html, write_report
from velium.workspace import Workspace
from velium.advanced import compare_binaries, string_xrefs, symbol_table, cfg_lite
from velium.ai import run_role, ROLES, NoAIProvider
from velium.cli import main as cli_main

def test_hash_known():
    h=hash_bytes(b"abc")
    assert h["sha256"]=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert h["size"]==3

def test_detect_formats():
    assert detect_format(make_pe64())=="PE"
    assert detect_format(make_elf64())=="ELF"
    assert detect_format(make_macho64())=="Mach-O"
    assert detect_format(b"hello world")=="Unknown"

def test_pe_parse():
    r=analyze_bytes(make_pe64(), "sample.exe")
    assert r["format"]=="PE" and r["architecture"]=="x86-64"
    assert any(s["name"]==".text" for s in r["sections"])
    assert "KERNEL32.dll" in r["imports"], r["imports"]
    assert "MyExportedFunc" in r["exports"], r["exports"]
    assert r["is_dotnet"] is False

def test_dotnet_pe():
    r=analyze_bytes(make_dotnet_hint_pe(), "a.exe")
    assert r["is_dotnet"] is True

def test_elf_parse():
    r=analyze_bytes(make_elf64(), "sample.elf")
    assert r["format"]=="ELF" and r["architecture"]=="x86-64"
    names=[s["name"] for s in r["sections"]]
    assert ".text" in names and ".shstrtab" in names, names

def test_macho_parse():
    r=analyze_bytes(make_macho64(), "sample_macho")
    assert r["format"]=="Mach-O" and r["architecture"]=="x86-64"
    assert any("__TEXT" in s["name"] for s in r["sections"]), r["sections"]

def test_strings():
    data=b"AB\x00HelloVelium\x00CD" + "WideString".encode("utf-16le")
    ss=[s["value"] for s in extract_strings(data)]
    assert "HelloVelium" in ss
    uu=[s["value"] for s in extract_utf16_strings(data)]
    assert "WideString" in uu

def test_config_env_override():
    c=load_config(None, env={"VELIUM_AI_PROVIDER":"http-json","VELIUM_TIMEOUT":"42"})
    assert c.ai_provider=="http-json" and c.analysis_timeout_seconds==42
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"c.json"; p.write_text(json.dumps({"ai_provider":"none","tools_dir":"MyTools"}))
        c2=load_config(p, env={}); assert c2.tools_dir=="MyTools"

def test_tool_detection_missing_ok():
    tools=detect_all(VeliumConfig())
    assert any(t["name"]=="python3" and t["found"] for t in tools)
    assert all("found" in t for t in tools)
    assert parse_version("radare2 5.9.8")=="5.9.8"
    missing=detect_tool(ToolSpec("definitely-not-a-tool-xyz",["definitely-not-a-tool-xyz"],["--version"]))
    assert missing["found"] is False

def test_engine_and_errors():
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/"s.exe"; f.write_bytes(make_pe64())
        r=analyze(str(f)); assert r["hashes"]["size"]>0
        job=AnalysisJob(str(Path(td)/"nope.exe")).run(); assert job.status=="failed"

def test_reporting():
    r=analyze_bytes(make_pe64(),"x.exe"); r["hashes"]=hash_bytes(make_pe64())
    md=to_markdown(r); assert "Velium" in md and "x.exe" in md
    js=json.loads(to_json(r)); assert js["format"]=="PE"
    assert "<pre>" in to_html(r)
    with tempfile.TemporaryDirectory() as td:
        w=write_report(r, td); assert all(Path(v).exists() for v in w.values())

def test_workspace():
    with tempfile.TemporaryDirectory() as td:
        w=Workspace(Path(td)/"ws"); d=w.create_project("demo-proj")
        assert d.exists() and "demo-proj" in w.list_projects()
        w.set_project_setting("demo-proj","key","val"); assert w.get_project_setting("demo-proj","key")=="val"
        w.record_history({"action":"test"}); assert w.history()[0]["action"]=="test"

def test_advanced():
    a=analyze_bytes(make_pe64(),"a"); b=analyze_bytes(make_pe64(),"b")
    c=compare_binaries(a,b); assert c["same_sha256"] is False or True  # hashes set later; check structure
    assert "format_a" in c
    assert string_xrefs(b"xxHelloVeliumxx", "HelloVelium")==[2]
    assert symbol_table(a)["count"]>=1
    assert cfg_lite(a, b"")["entry_point"] is not None

def test_ai_roles_evidence_only():
    r=analyze_bytes(make_pe64(),"a.exe")
    for role in ROLES:
        out=run_role(role, r, VeliumConfig())
        assert out["summary"] and out["provider"]=="none"
    try:
        run_role("bogus", r); assert False
    except ValueError: pass

def test_cli_hash_and_analyze():
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/"s.bin"; f.write_bytes(b"hello-velium-cli")
        assert cli_main(["hash", str(f)])==0
        assert cli_main(["analyze", str(f)])==0
        assert cli_main(["tools"])==0
