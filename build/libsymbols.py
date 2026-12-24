"""Locate functions in stripped OpenHarmony shared libraries by symbol name.

OHOS `.z.so` libraries are stripped, but most carry a `.gnu_debugdata` section:
an xz-compressed minimal ELF that only holds a symbol table.  Reading that table
lets a patch say "this hunk lives at FUNCTION+0x20" instead of "at 0x247ed0",
so the same patch keeps working when a new OTA links the file differently.

Everything here is plain Python: no binutils, no third party modules, so it runs
inside the image builder on any host.
"""

import lzma
import struct

SHT_SYMTAB = 2
PT_LOAD = 1


def _sections(data):
    """Return [(name, type, addr, offset, size)] for an ELF64 little endian file."""
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError("not an ELF64 little endian file")
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 0x3A)
    raw = []
    for i in range(e_shnum):
        base = e_shoff + i * e_shentsize
        name, typ = struct.unpack_from("<II", data, base)
        addr, offset, size = struct.unpack_from("<QQQ", data, base + 16)
        raw.append((name, typ, addr, offset, size))
    if not raw:
        return []
    strtab = raw[e_shstrndx][3] if e_shstrndx < len(raw) else 0
    out = []
    for name, typ, addr, offset, size in raw:
        end = data.find(b"\0", strtab + name)
        out.append((data[strtab + name:end].decode("latin-1"), typ, addr, offset, size))
    return out


def _symtab(data):
    """name -> address map from an ELF that still has .symtab."""
    sym = None
    for name, typ, _addr, off, size in _sections(data):
        if typ == SHT_SYMTAB or name == ".symtab":
            sym = (off, size)
            break
    if sym is None:
        raise ValueError("no .symtab in the mini debug ELF")
    out = {}
    off, size = sym
    # link -> strtab index
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", data, 0x3C)[0]
    link = 0
    for i in range(e_shnum):
        base = e_shoff + i * e_shentsize
        typ = struct.unpack_from("<I", data, base + 4)[0]
        if typ == SHT_SYMTAB:
            link = struct.unpack_from("<I", data, base + 40)[0]
            break
    strtab_off = struct.unpack_from("<Q", data, e_shoff + link * e_shentsize + 24)[0]
    for i in range(size // 24):
        base = off + i * 24
        name_off, info, _other, shndx = struct.unpack_from("<IBBH", data, base)
        value = struct.unpack_from("<Q", data, base + 8)[0]
        if shndx == 0 and value == 0:
            continue
        end = data.find(b"\0", strtab_off + name_off)
        name = data[strtab_off + name_off:end].decode("latin-1")
        if name and name not in out:
            out[name] = value
    return out


def load_symbols(path):
    """{symbol: address} for a library, or {} when there is no usable debug data."""
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        secs = _sections(data)
    except ValueError:
        return {}
    for name, _typ, _addr, off, size in secs:
        if name == ".gnu_debugdata":
            blob = data[off:off + size]
            try:
                mini = lzma.decompress(blob)
            except lzma.LZMAError:
                continue
            try:
                return _symtab(mini)
            except ValueError:
                return {}
    return {}


def text_range(path):
    """(file offset, size, address) of the .text section."""
    with open(path, "rb") as fh:
        data = fh.read()
    for name, _typ, addr, off, size in _sections(data):
        if name == ".text":
            return off, size, addr
    return None


# ---- instruction encoders --------------------------------------------------

def enc_adrp(rd, target, pc):
    delta = target - (pc & ~0xFFF)
    if not -(1 << 32) <= delta < (1 << 32):
        raise RuntimeError("adrp out of range")
    imm = delta >> 12
    immlo = imm & 0x3
    immhi = (imm >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | rd


def enc_add_imm(rd, rn, imm12):
    return 0x91000000 | ((imm12 & 0xFFF) << 10) | (rn << 5) | rd


def enc_branch(from_va, to_va, link=False):
    imm = (to_va - from_va) >> 2
    if not -(1 << 25) <= imm < (1 << 25):
        raise RuntimeError("branch out of range: %#x -> %#x" % (from_va, to_va))
    return (0x94000000 if link else 0x14000000) | (imm & 0x03FFFFFF)


CN_SSO = struct.pack("<Q", 0x004E4304) + b"\0" * 16  # libc++ short string "CN"
