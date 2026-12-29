"""Reporting: Markdown / JSON / HTML from an analysis result dict."""
from __future__ import annotations
import html, json, time
from pathlib import Path

def _meta(result):
    h=result.get("hashes") or {}
    return {"file": result.get("file_name") or result.get("path",""), "sha256": h.get("sha256",""), "md5": h.get("md5",""), "size": h.get("size",0), "format": result.get("format","Unknown"), "architecture": result.get("architecture","unknown"), "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

def to_markdown(result, tools=None, findings=None, ai_summaries=None):
    m=_meta(result); lines=[f"# Velium Analysis Report", "", f"- **File:** `{m['file']}`", f"- **SHA-256:** `{m['sha256']}`", f"- **Format:** {m['format']}  |  **Architecture:** {m['architecture']}  |  **Size:** {m['size']} bytes", f"- **Generated:** {m['timestamp']}", ""]
    if result.get("is_dotnet"): lines.append("**.NET assembly detected.**")
    if tools: lines += ["## Tools", ""]+[f"- {t['name']}: {'found '+str(t.get('executable'))+' v'+str(t.get('version')) if t.get('found') else 'not found — '+str(t.get('error',''))}" for t in tools]+[""]
    secs=result.get("sections",[])
    if secs: lines+=["## Sections",""]+[f"- `{s.get('name')}` size={s.get('size', s.get('raw_size','?'))}" for s in secs]+[""]
    imps=result.get("imports",[])
    if imps: lines+=["## Imports / Dependencies",""]+[f"- `{i}`" for i in imps[:100]]+[""]
    exps=result.get("exports",[])
    if exps: lines+=["## Exports",""]+[f"- `{e}`" for e in exps[:100]]+[""]
    if findings: lines+=["## Findings",""]+[f"- {f}" for f in findings]+[""]
    if result.get("hints"): lines+=["## Hints",""]+[f"- {h}" for h in result["hints"]]+[""]
    strs=result.get("strings",[])
    if strs: lines+=["## Strings (first 50)",""]+[f"- `0x{s['offset']:X}` {s['value']}" for s in strs[:50]]+[""]
    if ai_summaries: lines+=["## AI Summaries",""]+[f"### {k}\n{v}\n" for k,v in ai_summaries.items()]
    return "\n".join(lines)+"\n"

def to_json(result, tools=None, findings=None, ai_summaries=None):
    payload={"meta":_meta(result),"format":result.get("format"),"architecture":result.get("architecture"),"is_dotnet":result.get("is_dotnet",False),"sections":result.get("sections",[]),"imports":result.get("imports",[]),"exports":result.get("exports",[]),"dependencies":result.get("dependencies",[]),"hints":result.get("hints",[]),"strings":result.get("strings",[])[:500],"strings_utf16":result.get("strings_utf16",[])[:200],"tools":tools or [],"findings":findings or [],"ai_summaries":ai_summaries or {}}
    return json.dumps(payload, indent=2)

def to_html(result, tools=None, findings=None, ai_summaries=None):
    md=to_markdown(result, tools, findings, ai_summaries)
    return "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Velium Report</title></head><body><pre>"+html.escape(md)+"</pre></body></html>\n"

def write_report(result, out_dir, formats=("md","json","html"), stem=None, tools=None, findings=None, ai_summaries=None):
    out=Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    stem=stem or (Path(result.get("file_name") or "analysis").stem+"_velium_report")
    written={}
    if "md" in formats: p=out/f"{stem}.md"; p.write_text(to_markdown(result,tools,findings,ai_summaries),encoding="utf-8"); written["md"]=str(p)
    if "json" in formats: p=out/f"{stem}.json"; p.write_text(to_json(result,tools,findings,ai_summaries),encoding="utf-8"); written["json"]=str(p)
    if "html" in formats: p=out/f"{stem}.html"; p.write_text(to_html(result,tools,findings,ai_summaries),encoding="utf-8"); written["html"]=str(p)
    return written
