#!/usr/bin/env python3
"""Apply the two local builder.py fixes that directory-valued vendor_files need.

Background: patches/11-gpu-mesa ships `files/lib64/chipsetsdk/` as a *directory*
(4 GLES/EGL stubs + libgallium). Upstream builder.py only knew about single
files, so:
  1. check_built() used os.path.isfile() on the source and always reported the
     patch as "not built yet";
  2. _apply_patch() passed the directory straight to add_file() -> IsADirectoryError.

This script edits lib/builder.py in place. It is idempotent: running it twice is
a no-op. It refuses to guess - if the expected anchors are missing it exits 1
and prints what it looked for.

usage: python3 build/apply-local-fixes.py [repo-root]
"""
import os
import sys

CHECK_OLD = """                if not os.path.isfile(p.file(f["src"])):
                    missing.append("%s: %s" % (p.id, f["src"]))
"""
CHECK_NEW = """                src = p.file(f["src"])
                present = os.path.isdir(src) if f["src"].endswith("/") else os.path.isfile(src)
                if not present:
                    missing.append("%s: %s" % (p.id, f["src"]))
"""

INSTALL_OLD = """            v.add_file(p.file(f["src"]), f["dst"], f.get("mode", "0644"), label_from=f.get("label_from"),
                       uid=f.get("uid", 0), gid=f.get("gid", 2000))
"""
INSTALL_NEW = '''            if f["src"].endswith("/"):
                # a whole directory (e.g. Mesa's lib64/chipsetsdk): install every file in it
                root = p.file(f["src"]).rstrip("/")
                for dirpath, _, names in os.walk(root):
                    for name in sorted(names):
                        full = os.path.join(dirpath, name)
                        rel = os.path.relpath(full, root).replace(os.sep, "/")
                        v.add_file(full, f["dst"].rstrip("/") + "/" + rel, f.get("mode", "0644"),
                                   label_from=(f["dst"].rstrip("/") + "/" + rel)
                                   if os.path.exists(v.path(f["dst"].rstrip("/") + "/" + rel)) else None,
                                   uid=f.get("uid", 0), gid=f.get("gid", 2000))
                info("  installed /vendor/%s (%d file(s))" % (f["dst"].rstrip("/"),
                     sum(len(n) for _, _, n in os.walk(root))))
                continue
            v.add_file(p.file(f["src"]), f["dst"], f.get("mode", "0644"), label_from=f.get("label_from"),
                       uid=f.get("uid", 0), gid=f.get("gid", 2000))
'''


def apply(path, old, new, tag):
    src = open(path, encoding="utf-8").read()
    if new in src:
        print("  [skip] %s already applied" % tag)
        return False
    if old not in src:
        print("  [FAIL] %s anchor not found in %s" % (tag, path))
        raise SystemExit(1)
    src = src.replace(old, new, 1)
    open(path, "w", encoding="utf-8").write(src)
    print("  [ok]   %s applied" % tag)
    return True


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "lib", "builder.py")
    print("patching %s" % path)
    changed = apply(path, CHECK_OLD, CHECK_NEW, "check_built(directory)")
    changed |= apply(path, INSTALL_OLD, INSTALL_NEW, "_apply_patch(directory)")
    print("done%s" % ("" if changed else " (nothing to do)"))


if __name__ == "__main__":
    main()
