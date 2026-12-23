#!/usr/bin/env python3
"""Check whether a device's stock vendor modules can load on OUR kernel.

A vendor .ko requires (a) identical vermagic and (b) for every symbol it imports, the same
CRC the kernel exports under CONFIG_MODVERSIONS. This script answers (b) offline:

    adb shell su -c 'cd /vendor/lib/modules && tar -cf /data/local/tmp/mods.tar *.ko'
    adb pull /data/local/tmp/mods.tar
    python3 tools/vendor_abi_check.py mods.tar out/Module.symvers

Exit code 0 if every module's imported symbols fully match, 1 otherwise.
"""
import struct
import sys
import tarfile
import os


def load_symvers(path):
    sym = {}
    with open(path, errors="ignore") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2:
                try:
                    sym[p[1]] = int(p[0], 16)
                except ValueError:
                    pass
    return sym


def versions_from_elf(blob):
    if blob[:4] != b"\x7fELF":
        return {}
    e_shoff = struct.unpack_from("<Q", blob, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", blob, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", blob, 0x3C)[0]
    e_shstrndx = struct.unpack_from("<H", blob, 0x3E)[0]

    def sh(i):
        o = e_shoff + i * e_shentsize
        name, _typ, _flags, _addr, off, size = struct.unpack_from("<IIQQQQ", blob, o)
        return name, off, size

    _, stroff, strsize = sh(e_shstrndx)
    names = blob[stroff:stroff + strsize]
    for i in range(e_shnum):
        nm, off, size = sh(i)
        s = names[nm:names.find(b"\0", nm)].decode(errors="ignore")
        if s == "__versions":
            out = {}
            for j in range(0, size - 63, 64):
                crc, name = struct.unpack_from("<Q56s", blob, off + j)
                n = name.split(b"\0")[0].decode(errors="ignore")
                if n:
                    out[n] = crc
            return out
    return {}


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    tar_path, symv = sys.argv[1], sys.argv[2]
    sym = load_symvers(symv)

    if os.path.isdir(tar_path):
        members = []
        for n in sorted(os.listdir(tar_path)):
            if n.endswith(".ko"):
                members.append((n, open(os.path.join(tar_path, n), "rb").read()))
    else:
        tf = tarfile.open(tar_path)
        members = [(m.name, tf.extractfile(m).read())
                   for m in tf.getmembers() if m.name.endswith(".ko")]

    tot = match = miss = notexp = 0
    per_mod = []
    bad_examples = {}
    for name, blob in members:
        v = versions_from_elf(blob)
        mm = mn = me = 0
        for s, crc in v.items():
            tot += 1
            if s not in sym:
                notexp += 1
                me += 1
                bad_examples.setdefault(s, "not exported")
            elif sym[s] == crc:
                match += 1
                mm += 1
            else:
                miss += 1
                mn += 1
                bad_examples.setdefault(s, "crc %08x != %08x" % (crc, sym[s]))
        per_mod.append((mn, me, len(v), os.path.basename(name)))

    print("modules: %d" % len(members))
    print("versioned symbol refs: %d  crc-match: %d  crc-mismatch: %d  not-exported: %d"
          % (tot, match, miss, notexp))
    print("match rate: %.2f%%" % (100.0 * match / max(tot, 1)))
    per_mod.sort(reverse=True)
    print("\nworst modules (mismatch, not_exported, refs, name):")
    for w in per_mod[:12]:
        print("  %5d %5d %5d  %s" % w)
    if bad_examples:
        print("\nsample broken symbols:")
        for k, v in list(bad_examples.items())[:10]:
            print("  %-28s %s" % (k, v))
    sys.exit(0 if miss == 0 and notexp == 0 else 1)


if __name__ == "__main__":
    main()
