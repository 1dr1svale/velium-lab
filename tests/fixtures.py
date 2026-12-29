"""Synthetic non-malicious fixtures built in code (no real malware samples)."""
import struct

def _buf(size):
    return bytearray(size)

def make_pe64():
    blob = _buf(0x700)
    blob[0:2]=b"MZ"; struct.pack_into("<I", blob, 0x3C, 128)
    struct.pack_into("<4sHHIIIHH", blob, 128, b"PE\x00\x00", 0x8664, 2, 0, 0, 0, 240, 0x0022)
    opt=128+24
    struct.pack_into("<H", blob, opt, 0x20B)
    struct.pack_into("<I", blob, opt+16, 0x1000)
    struct.pack_into("<Q", blob, opt+24, 0x140000000)
    def dd(idx, rva, sz): struct.pack_into("<II", blob, opt+112+idx*8, rva, sz)
    dd(0, 0x2200, 0x28); dd(1, 0x2000, 0x28); dd(14, 0, 0)
    sec=opt+240
    blob[sec:sec+5]=b".text"; struct.pack_into("<IIII", blob, sec+8, 0x100, 0x1000, 0x200, 0x200)
    sec2=sec+40; blob[sec2:sec2+6]=b".rdata"; struct.pack_into("<IIII", blob, sec2+8, 0x2000, 0x2000, 0x600, 0x400)
    blob[0x200:0x210]=b"\x90"*16; blob[0x210:0x210+18]=b"HelloVeliumString\x00"
    # import descriptor RVA 0x2000 -> file 0x400
    struct.pack_into("<IIIII", blob, 0x400, 0x2040, 0, 0, 0x2060, 0x2050)
    struct.pack_into("<Q", blob, 0x440, 0x2070)  # ILT[0]
    struct.pack_into("<Q", blob, 0x450, 0x2070)  # IAT[0]
    blob[0x460:0x460+13]=b"KERNEL32.dll\x00"
    struct.pack_into("<H", blob, 0x470, 0)
    blob[0x472:0x472+12]=b"CreateFileA\x00"
    # export dir RVA 0x2200 -> file 0x600 (.rdata VA2000 raw400)
    struct.pack_into("<IIHHIIIIIII", blob, 0x600, 0,0,0,0, 0x2260, 1, 1, 1, 0x2250, 0x2258, 0x2268)
    struct.pack_into("<I", blob, 0x650, 0x2210)
    struct.pack_into("<I", blob, 0x658, 0x2270)
    blob[0x660:0x660+10]=b"VeliumDll\x00"
    struct.pack_into("<H", blob, 0x668, 0)
    blob[0x670:0x670+16]=b"MyExportedFunc\x00"
    return bytes(blob)

def make_elf64():
    blob=_buf(512)
    blob[0:4]=b"\x7fELF"; blob[4]=2; blob[5]=1; blob[6]=1
    struct.pack_into("<HHI", blob, 16, 2, 62, 1)
    struct.pack_into("<Q", blob, 24, 0x401000)
    struct.pack_into("<H", blob, 52, 64); struct.pack_into("<H", blob, 58, 64)
    struct.pack_into("<H", blob, 60, 3); struct.pack_into("<H", blob, 62, 2)
    blob[64:72]=b"\x90"*8
    shstr=b"\x00.text\x00.shstrtab\x00"; blob[72:72+len(shstr)]=shstr
    shoff=128; struct.pack_into("<Q", blob, 40, shoff)
    def sh(base, nameoff, typ, off, size):
        struct.pack_into("<II", blob, base, nameoff, typ); struct.pack_into("<Q", blob, base+24, off); struct.pack_into("<Q", blob, base+32, size)
    sh(shoff,0,0,0,0); sh(shoff+64,1,1,64,8); sh(shoff+128,7,3,72,len(shstr))
    return bytes(blob)

def make_macho64():
    seg=bytearray(72+80); struct.pack_into("<II", seg, 0, 0x19, 72+80)
    seg[8:14]=b"__TEXT"; struct.pack_into("<Q", seg, 32, 0x1000); struct.pack_into("<Q", seg, 40, 0x1000)
    struct.pack_into("<I", seg, 64, 1)
    sect=bytearray(80); sect[0:6]=b"__text"; sect[16:22]=b"__TEXT"; struct.pack_into("<Q", sect, 40, 16)
    seg[72:72+80]=sect
    hdr=struct.pack("<IIIIIIII", 0xFEEDFACF, 0x01000007, 3, 2, 1, 72+80, 0, 0)
    return hdr+bytes(seg)+b"\x90"*16+b"MachOVelium\x00"

def make_dotnet_hint_pe():
    data=bytearray(make_pe64())
    struct.pack_into("<II", data, 128+24+112+14*8, 0x2000, 72)
    return bytes(data)
