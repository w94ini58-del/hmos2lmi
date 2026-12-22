#!/bin/bash
# CI entry point: build Linux 4.19.325 (LineageOS android_kernel_xiaomi_sm8250,
# branch lineage-24.0) for lmi with CONFIG_KPROBES=y + CONFIG_EROFS_FS=y, so the
# resulting Image can both mount the device's EROFS Android 17 userland and host
# the kprobe-based hmos_compat.ko.
set -euo pipefail

# Mirror everything into build.log so a failing job can publish the tail to the
# public workflow summary.
exec > >(tee -a "${GITHUB_WORKSPACE:-/tmp}/build.log") 2>&1

SRC=${SRC:-${RUNNER_TEMP:-/tmp}/kernel}
OUT=${OUT:-$SRC/out}
FRAG=${FRAG:-$GITHUB_WORKSPACE/kernel/configs/hmos-lmi-419325.fragment}

export ARCH=arm64 SUBARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export HOSTCFLAGS="-fcommon -w"
# The CAF tree promotes warnings to errors (KBUILD_CFLAGS += -Werror, Makefile:724);
# gcc emits format/pid_t and unused-variable diagnostics that clang does not.
export KCFLAGS="-Wno-error -Wno-format -Wno-unused-variable -Wno-unused-but-set-variable -Wno-maybe-uninitialized"

cd "$SRC"
echo "== source: $(head -4 Makefile | tr '\n' ' ')"
echo "== defconfig"
make O="$OUT" vendor/kona-perf_defconfig
echo "== merge fragments"
scripts/kconfig/merge_config.sh -m -O "$OUT" "$OUT/.config" \
  arch/arm64/configs/vendor/xiaomi/sm8250-common.config \
  arch/arm64/configs/vendor/xiaomi/lmi.config \
  "$FRAG"
make O="$OUT" olddefconfig
echo "== applied config"
grep -E "^CONFIG_(KPROBES|KPROBE_EVENTS|EROFS_FS|MODVERSIONS|KALLSYMS_ALL)=" "$OUT/.config"

echo "== Image (-j$(nproc))"
make O="$OUT" -j"$(nproc)" Image

mkdir -p "$GITHUB_WORKSPACE/artifacts"
cp "$OUT/arch/arm64/boot/Image" "$GITHUB_WORKSPACE/artifacts/Image-4.19.325-lmi-kprobes"
cp "$OUT/Module.symvers" "$GITHUB_WORKSPACE/artifacts/Module.symvers-4.19.325" 2>/dev/null || true
cp "$OUT/System.map" "$GITHUB_WORKSPACE/artifacts/System.map-4.19.325" 2>/dev/null || true
cp "$OUT/.config" "$GITHUB_WORKSPACE/artifacts/config-applied-4.19.325" 2>/dev/null || true
ls -l "$GITHUB_WORKSPACE/artifacts"
