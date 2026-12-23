#!/bin/bash
# Build 4.19.325 lmi (Redmi K30 Pro) kernel with KPROBES + EROFS, CI-friendly.
# Recipe proven locally (WSL2, gcc-aarch64 13.3): Image = 53440520 B, rc=0.
#
# IMPORTANT: the localversion must match the stock lmi kernel exactly, otherwise every
# /vendor/lib/modules/*.ko is rejected on vermagic and Android cannot bring up display/touch.
#   stock: 4.19.325-cip135-st19-fuzhi-20260913-g33d88af64048
set -uo pipefail
SRC="${SRC:-$PWD/src}"
OUT="${OUT:-$PWD/out}"
FRAG="${FRAG:-$PWD/kernel/configs/hmos-lmi-419325.fragment}"
ART="${ART:-$PWD/artifacts}"
mkdir -p "$OUT" "$ART"
export ARCH=arm64 SUBARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export HOSTCFLAGS="-fcommon -w"
export KCFLAGS="-Wno-error -Wno-format -Wno-unused-variable -Wno-unused-but-set-variable -Wno-maybe-uninitialized -Wno-array-bounds -Wno-stringop-overflow -Wno-dangling-pointer"
cd "$SRC" || exit 1

# --- 1. force kernel release to the stock string -------------------------------
rm -f localversion-cip137 localversion-st21 localversion-cip localversion-st
echo "-cip135" > localversion-cip135
echo "-st19"   > localversion-st19
echo "localversion files: $(ls localversion-* | tr '\n' ' ')"

JOBS="$(nproc)"
echo "== defconfig"
make O="$OUT" vendor/kona-perf_defconfig || { echo DEFCONFIG_FAIL; exit 1; }
echo "== merge xiaomi configs + hmos fragment"
scripts/kconfig/merge_config.sh -m -O "$OUT" "$OUT/.config" \
  arch/arm64/configs/vendor/xiaomi/sm8250-common.config \
  arch/arm64/configs/vendor/xiaomi/lmi.config "$FRAG"
scripts/config --file "$OUT/.config" -s LOCALVERSION '-fuzhi-20260913-g33d88af64048'
scripts/config --file "$OUT/.config" --disable LOCALVERSION_AUTO
make O="$OUT" olddefconfig || { echo OLDDEFCONFIG_FAIL; exit 1; }
echo "== key configs"
grep -E "^CONFIG_(LOCALVERSION|KPROBES|KPROBE_EVENTS|EROFS_FS|MODVERSIONS|KALLSYMS_ALL|MODULE_SIG)=" "$OUT/.config" || true
echo "== uts release (must be 4.19.325-cip135-st19-fuzhi-20260913-g33d88af64048)"
grep UTS_RELEASE "$OUT/include/generated/utsrelease.h" || true
echo "== make Image -j$JOBS"
make O="$OUT" -j"$JOBS" Image
rc=$?
echo "make Image rc=$rc"
[ $rc -ne 0 ] && exit 1
echo "uts release after build: $(cat "$OUT/include/generated/utsrelease.h")"
cp "$OUT/arch/arm64/boot/Image" "$ART/Image-4.19.325-lmi-kprobes"
cp "$OUT/Module.symvers" "$ART/Module.symvers" 2>/dev/null || true
cp "$OUT/System.map" "$ART/System.map" 2>/dev/null || true
cp "$OUT/.config" "$ART/kernel.config" 2>/dev/null || true
if [ -f "$PWD/../kernel/hmos_compat/hmos_compat.c" ]; then
  echo "== build hmos_compat.ko (out-of-tree)"
  make -C "$SRC" O="$OUT" M="$PWD/../kernel/hmos_compat" ARCH=arm64 \
    CROSS_COMPILE=aarch64-linux-gnu- KCFLAGS="$KCFLAGS" clean modules \
    && cp "$PWD/../kernel/hmos_compat/hmos_compat.ko" "$ART/" \
    && strings "$ART/hmos_compat.ko" | grep -m1 vermagic \
    || echo MODULE_FAIL
fi
ls -l "$ART"
echo BUILD_OK
