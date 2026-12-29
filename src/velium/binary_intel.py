"""Binary intelligence: format/arch detection, PE/ELF/Mach-O/.NET headers,
sections, imports/exports (PE), strings, packer/compiler hints. Stdlib only.
Never executes the inspected file."""
from __future__ import annotations
import re, struct
from pathlib import Path

MACHINES = {0x014c:"x86",0x8664:"x86-64",0x01c0:"ARM",0x01c4:"ARMv7",0xAA64:"ARM64",0x0200:"IA-64",0x0166:"MIPS",0x0169:"MIPS16",0x0184:"Alpha",0x0284:"Alpha64",0x0:"Unknown"}
ELF_MACHINES = {3:"x86",8:"MIPS",20:"PowerPC",21:"PowerPC64",40:"ARM",62:"x86-64",183:"AArch64",243:"RISC-V"}
MACHO_CPUS = {7:"x86",0x01000007:"x86-64",12:"ARM",0x0100000C:"ARM64",18:"PowerPC",0x01000012:"PowerPC64"}
PACKER_HINTS = ["UPX0","UPX1","UPX!",".aspack",".adata","MPRESS","PECompact","Themida","WinLicense","VMProtect",".vmp0",".vmp1",".enigma","ASPack","FSG!",".petite","nsp0",".nsp"]
COMPILER_HINTS = [("Microsoft Visual C++", ["msvcrt","msvcp","KERNEL32.dll",".text"]), ("MinGW/GCC", ["libgcc","mingw","cygwin"]), (".NET", ["mscoree.dll","_CorExeMain","BSJB"])]

def detect_format(data: bytes):
    if len(data)>=2 and data[:2]==b"MZ": return "PE"
    if len(data)>=4 and data[:4]==b"\x7fELF": return "ELF"
    if len(data)>=4 and data[0:4] in (b"\xfe\xed\xfa\xce",b"\xce\xfa\xed\xfe",b"\xfe\xed\xfa\xcf",b"\xcf\xfa\xed\xfe",b"\xca\xfe\xba\xbe",b"\xbe\xba\xfe\xca"): return "Mach-O"
    if len(data)>=4 and data[:4]==b"\xca\xfe\xba\xbe": return "Mach-O (fat)"
    return "Unknown"

def _u16le(d,o): return struct.unpack_from("<H", d, o)[0] if o+2<=len(d) else 0
def _u32le(d,o): return struct.unpack_from("<I", d, o)[0] if o+4<=len(d) else 0
def _u64le(d,o): return struct.unpack_from("<Q", d, o)[0] if o+8<=len(d) else 0

def _cstr(data, off, limit=256):
    end = data.find(b"\x00", off, min(len(data), off+limit))
    if end==-1: end = min(len(data), off+limit)
    return data[off:end].decode("utf-8","replace")

def parse_pe(data):
    out = {"format":"PE","sections":[],"imports":[],"exports":[],"is_dotnet":False,"entry_point_rva":0,"image_base":0}
    if len(data)<64: return out
    pe_off = _u32le(data, 0x3C)
    if pe_off+24>len(data) or data[pe_off:pe_off+4]!=b"PE\x00\x00": return out
    machine = _u16le(data, pe_off+4); nsec = _u16le(data, pe_off+6)
    opt_size = _u16le(data, pe_off+20)
    out["architecture"] = MACHINES.get(machine, f"Unknown (0x{machine:04X})")
    out["machine"] = hex(machine)
    opt = pe_off+24
    magic = _u16le(data, opt)
    is64 = (magic==0x20B)
    out["is_64bit"] = is64
    if is64:
        out["entry_point_rva"]=_u32le(data,opt+16); out["image_base"]=_u64le(data,opt+24)
        dd_base = opt+112
    else:
        out["entry_point_rva"]=_u32le(data,opt+16); out["image_base"]=_u32le(data,opt+28)
        dd_base = opt+96
    def rva2off(rva):
        sec_off = opt+opt_size
        for i in range(nsec):
            so = sec_off+i*40
            if so+40>len(data): break
            vsize=_u32le(data,so+8); vaddr=_u32le(data,so+12); rawsz=_u32le(data,so+16); rawptr=_u32le(data,so+20)
            span = max(vsize, rawsz)
            if vaddr<=rva<vaddr+span: return rawptr+(rva-vaddr)
        return rva if rva<len(data) else None
    # sections
    sec_off = opt+opt_size
    for i in range(nsec):
        so = sec_off+i*40
        if so+40>len(data): break
        name = data[so:so+8].split(b"\x00")[0].decode("utf-8","replace")
        out["sections"].append({"name":name,"virtual_size":_u32le(data,so+8),"virtual_address":hex(_u32le(data,so+12)),"raw_size":_u32le(data,so+16),"entropy_hint":"high" if name.upper() in ("UPX0","UPX1") else "normal"})
    # data directories: 0 export,1 import,14 CLR(.NET)
    dirs = {}
    for idx in range(16):
        rva=_u32le(data,dd_base+idx*8); sz=_u32le(data,dd_base+idx*8+4); dirs[idx]=(rva,sz)
    # imports
    imp_rva,_ = dirs.get(1,(0,0))
    if imp_rva:
        off = rva2off(imp_rva); seen=0
        while off is not None and off+20<=len(data) and seen<64:
            oft=_u32le(data,off); name_rva=_u32le(data,off+12); ft=_u32le(data,off+16)
            if oft==0 and name_rva==0 and ft==0: break
            noff=rva2off(name_rva)
            if noff is not None: out["imports"].append(_cstr(data,noff))
            off+=20; seen+=1
    # exports
    exp_rva,_ = dirs.get(0,(0,0))
    if exp_rva:
        off=rva2off(exp_rva)
        if off is not None and off+40<=len(data):
            nfunc=_u32le(data,off+20); nname=_u32le(data,off+24); names_rva=_u32le(data,off+32); _dllname=_u32le(data,off+12)
            noff=rva2off(names_rva)
            if noff is not None:
                for i in range(min(nname,512)):
                    nrva=_u32le(data,noff+i*4); soff=rva2off(nrva)
                    if soff is not None: out["exports"].append(_cstr(data,soff))
            out["export_count"]=nfunc
    clr_rva,_ = dirs.get(14,(0,0))
    out["is_dotnet"] = bool(clr_rva)
    if out["is_dotnet"]:
        out["architecture"] = out.get("architecture","Unknown") + " (.NET)"
    return out

def parse_elf(data):
    out={"format":"ELF","sections":[],"imports":[],"exports":[],"is_dotnet":False}
    if len(data)<20: return out
    ei_class=data[4]; ei_data=data[5]
    le = (ei_data!=2)
    def u16(o): return struct.unpack_from("<H" if le else ">H", data, o)[0] if o+2<=len(data) else 0
    def u32(o): return struct.unpack_from("<I" if le else ">I", data, o)[0] if o+4<=len(data) else 0
    def u64(o): return struct.unpack_from("<Q" if le else ">Q", data, o)[0] if o+8<=len(data) else 0
    machine=u16(18); out["architecture"]=ELF_MACHINES.get(machine, f"Unknown ({machine})"); out["machine"]=machine
    out["is_64bit"]=(ei_class==2); out["type"]={1:"REL",2:"EXEC",3:"DYN (shared)",4:"CORE"}.get(u16(16),str(u16(16)))
    if ei_class==2:
        shoff=u64(40); ehsize=u16(52); shentsize=u16(58); shnum=u16(60); shstrndx=u16(62)
        out["entry_point"]=hex(u64(24))
        # section headers (64-bit: name4,type4,flags8,addr8,off8,size8,...)
        secs=[]
        for i in range(min(shnum,256)):
            so=shoff+i*shentsize
            if so+64>len(data): break
            secs.append({"name_off":u32(so),"type":u32(so+4),"offset":u64(so+24),"size":u64(so+32)})
        strtab=None
        if 0<=shstrndx<len(secs): strtab=data[secs[shstrndx]["offset"]:secs[shstrndx]["offset"]+secs[shstrndx]["size"]]
        for s in secs:
            nm=_cstr(strtab,s["name_off"]) if strtab else "?"
            out["sections"].append({"name":nm,"type":s["type"],"size":s["size"]})
            if nm in (".dynsym",".symtab") and s["size"]>0:
                # 64-bit symbol = 24 bytes: name4,info1,other1,shndx2,value8,size8
                ent=24; count=min(s["size"]//ent,4096)
                # linked strtab is next section roughly; use shstrtab fallback + .dynstr search
                for j in range(count):
                    so=s["offset"]+j*ent
                    if so+24>len(data): break
                    noff=u32(so)
                    if noff and strtab and noff<len(strtab):
                        nm2=_cstr(strtab,noff)
                        if nm2 and nm2 not in out["imports"]: out["imports"].append(nm2)
    else:
        out["entry_point"]=hex(u32(24))
    return out

def parse_macho(data):
    out={"format":"Mach-O","sections":[],"imports":[],"exports":[],"is_dotnet":False}
    magic=data[:4]
    if magic==b"\xca\xfe\xba\xbe": out["fat"]=True; return out
    is64 = magic in (b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe")
    le = magic in (b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe")
    def u32(o): return struct.unpack_from("<I" if le else ">I", data, o)[0] if o+4<=len(data) else 0
    def u64(o): return struct.unpack_from("<Q" if le else ">Q", data, o)[0] if o+8<=len(data) else 0
    cpu=u32(4); out["architecture"]=MACHO_CPUS.get(cpu, f"Unknown ({cpu})"); out["cpu_type"]=cpu; out["is_64bit"]=is64
    if is64:
        out["entry_point"]=hex(u64(24)); ncmds=u32(16); off=32
    else:
        ncmds=u32(16); off=28
    for _ in range(min(ncmds,256)):
        if off+8>len(data): break
        cmd=u32(off); cmdsize=u32(off+4)
        if cmdsize==0: break
        if cmd==0x19: # LC_SEGMENT_64
            segname=data[off+8:off+24].split(b"\x00")[0].decode("utf-8","replace")
            nsects=u32(off+64) if off+68<=len(data) else 0
            for i in range(min(nsects,128)):
                so=off+72+i*80
                if so+80>len(data): break
                nm=data[so:so+16].split(b"\x00")[0].decode("utf-8","replace")
                out["sections"].append({"name":f"{segname},{nm}","size":u64(so+40)})
        elif cmd==0x1: # LC_SEGMENT 32
            segname=data[off+8:off+24].split(b"\x00")[0].decode("utf-8","replace")
            nsects=u32(off+48) if off+52<=len(data) else 0
            for i in range(min(nsects,128)):
                so=off+56+i*68
                if so+68>len(data): break
                nm=data[so:so+16].split(b"\x00")[0].decode("utf-8","replace")
                out["sections"].append({"name":f"{segname},{nm}","size":u32(so+36)})
        off+=cmdsize
    return out

def extract_strings(data: bytes, min_len=4, limit=500):
    res=[]
    for m in re.finditer(rb"[\x20-\x7e]{%d,}"%min_len, data):
        try: s=m.group().decode("ascii")
        except: continue
        res.append({"offset":m.start(),"value":s[:512]})
        if len(res)>=limit: break
    return res

def extract_utf16_strings(data: bytes, min_len=4, limit=200):
    res=[]; pat=rb"(?:[\x20-\x7e]\x00){%d,}"%min_len
    for m in re.finditer(pat, data):
        try: s=m.group().decode("utf-16le")
        except: continue
        res.append({"offset":m.start(),"value":s[:512]})
        if len(res)>=limit: break
    return res

def packer_compiler_hints(data: bytes, parsed):
    text = data[:2_000_000]
    secnames = " ".join(s.get("name","") for s in parsed.get("sections",[]))
    hints=[]
    for p in PACKER_HINTS:
        if p.encode() in text or p in secnames: hints.append(f"possible packer section/signature: {p}")
    for label, markers in COMPILER_HINTS:
        for mk in markers:
            if mk.encode() in text: hints.append(f"possible {label} marker: {mk}"); break
    return hints

def analyze_bytes(data: bytes, name=""):
    fmt = detect_format(data)
    if fmt=="PE": parsed=parse_pe(data)
    elif fmt=="ELF": parsed=parse_elf(data)
    elif fmt.startswith("Mach-O"): parsed=parse_macho(data)
    else: parsed={"format":fmt,"sections":[],"imports":[],"exports":[],"is_dotnet":False}
    parsed["file_name"]=name
    parsed["strings"]=extract_strings(data)
    parsed["strings_utf16"]=extract_utf16_strings(data)
    parsed["hints"]=packer_compiler_hints(data, parsed)
    # dependencies = imports (PE) as best-effort
    parsed["dependencies"]=parsed.get("imports",[])[:100]
    return parsed

def analyze_file(path):
    p=Path(path); data=p.read_bytes()
    from .hashing import hash_bytes
    result=analyze_bytes(data, name=p.name)
    result["hashes"]=hash_bytes(data); result["path"]=str(p)
    return result
