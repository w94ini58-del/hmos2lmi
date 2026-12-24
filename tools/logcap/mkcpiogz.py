#!/usr/bin/env python3
"""Pack a directory-less newc cpio ramdisk holding just ./init, gzipped."""

import gzip


def entry(name, data, mode, ino):
    namez = name.encode() + b"\0"
    hdr = b"070701"
    hdr += b"%08x" % ino
    hdr += b"%08x" % mode
    hdr += b"%08x" % 0  # uid
    hdr += b"%08x" % 0  # gid
    hdr += b"%08x" % 1  # nlink
    hdr += b"%08x" % 0  # mtime
    hdr += b"%08x" % len(data)
    hdr += b"%08x" % 0  # devmajor
    hdr += b"%08x" % 0  # devminor
    hdr += b"%08x" % 0  # rdevmajor
    hdr += b"%08x" % 0  # rdevminor
    hdr += b"%08x" % len(namez)
    hdr += b"%08x" % 0  # check
    out = hdr + namez
    out += b"\0" * ((4 - len(out) % 4) % 4)
    out += data
    out += b"\0" * ((4 - len(data) % 4) % 4)
    return out


def main():
    buf = b""
    buf += entry(".", b"", 0o040755, 1)
    buf += entry("dev", b"", 0o040755, 2)
    buf += entry("proc", b"", 0o040755, 3)
    buf += entry("sys", b"", 0o040755, 4)
    buf += entry("mnt", b"", 0o040755, 5)
    buf += entry("init", open("init", "rb").read(), 0o100755, 6)
    tr = b"070701" + b"0" * 8 * 13 + b"TRAILER!!!\0"
    tr += b"\0" * ((4 - len(tr) % 4) % 4)
    buf += tr

    gz = gzip.compress(buf, 9)
    open("ramdisk.cpio", "wb").write(buf)
    open("ramdisk.cpio.gz", "wb").write(gz)
    print("cpio %d bytes, gz %d bytes" % (len(buf), len(gz)))


if __name__ == "__main__":
    main()
