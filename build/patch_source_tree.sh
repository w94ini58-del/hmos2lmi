#!/bin/bash
# One-time source-tree patches for the lineage-24.0 sm8250 tree when built with gcc 13 / booted in QEMU.
# All are idempotent and only touch code paths that are dead on real lmi hardware.
set -uo pipefail
SRC="${1:-.}"
cd "$SRC" || exit 1

python3 - <<'PY'
# 1) amba-pl011 uses timer_delete_sync(), which this 4.19 tree does not export.
p = "drivers/tty/serial/amba-pl011.c"
s = open(p).read()
if "timer_delete_sync" in s:
    open(p, "w").write(s.replace("timer_delete_sync", "del_timer_sync"))
    print("patched", p)

# 2) init_random_pool() calls into qcom SCM; on QEMU virt that is an undefined instruction at
#    boot. Guard it so the image can be smoke-booted in QEMU for CI validation.
p = "drivers/soc/qcom/early_random.c"
s = open(p).read()
if "dummy-virt" not in s:
    s = s.replace("#include <asm/cacheflush.h>",
                  "#include <asm/cacheflush.h>\n#include <linux/of.h>")
    s = s.replace("void __init init_random_pool(void)\n{\n",
                  "void __init init_random_pool(void)\n{\n"
                  "\tif (of_machine_is_compatible(\"linux,dummy-virt\"))\n"
                  "\t\treturn; /* QEMU has no qcom SCM */\n\n", 1)
    open(p, "w").write(s)
    print("patched", p)
PY
echo "tree patches applied"
