#!/usr/bin/env python3
"""Verify an hmos image set tar.zst: hash every member, compare with manifest.json.
usage: verify_image_set.py <file.tar.zst>
exit code 0 = all members match
"""
import hashlib, json, os, subprocess, sys, tarfile

ZSTD = os.environ.get("ZSTD", "/home/user/hmos2lmi/tools/bin/zstd")


def main(path):
    p = subprocess.Popen([ZSTD, "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 20)
    tf = tarfile.open(fileobj=p.stdout, mode="r|")
    hashes, manifest_raw = [], None
    for m in tf:
        if not m.isfile():
            continue
        h = hashlib.sha256()
        n = 0
        keep = []
        f = tf.extractfile(m)
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            n += len(b)
            if m.name.endswith("manifest.json"):
                keep.append(b)
        if m.name.endswith("manifest.json"):
            manifest_raw = b"".join(keep)
        hashes.append((m.name, n, h.hexdigest()))
    p.wait()

    man = json.loads(manifest_raw.decode()) if manifest_raw else {}
    expected = {}
    if isinstance(man, dict):
        for k, v in man.items():
            if isinstance(v, dict) and "sha256" in v:
                expected[k if k.endswith(".img") else f"{k}.img"] = v["sha256"]
            elif isinstance(v, str) and len(v) == 64:
                expected[k] = v
    for key in ("images", "files", "members"):
        if isinstance(man.get(key), list):
            for it in man[key]:
                nm = it.get("path") or it.get("name") or it.get("file")
                h = it.get("sha256") or it.get("hash")
                if nm and h:
                    expected.setdefault(nm, h)

    ok = 0
    bad = []
    for name, n, d in hashes:
        base = name.split("/")[-1]
        exp = expected.get(name) or expected.get(base)
        if exp is None:
            print(f"  --  {base:20s} {n:>13,d}  {d}  (no manifest entry)")
            continue
        if exp == d:
            ok += 1
            print(f"  OK  {base:20s} {n:>13,d}  {d}")
        else:
            bad.append(base)
            print(f"  BAD {base:20s} {n:>13,d}  got {d}\n      expected {exp}")
    print(f"\n{ok}/{len(expected)} members match, {len(bad)} bad: {bad}")
    return 0 if (not bad and ok == len(expected) and expected) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
