# VYG-AL00 OTA -> lmi image set: v3 (clean rebuild, 2026-12-24)

## What was built

```
OTA     : update_full_base.zip (VYG-AL00;VYG-AL30, versionCode 20700130), 65 components
work    : /home/user/lmi-hmos/work7          (fresh extract from work/update.bin, 11 GB of *.img)
out     : /home/user/lmi-hmos/out-lmi7
command : python3 hmos2tapas.py --ota work/update.bin --out out-lmi7 --work work7 \
              --patches "defaults,-21,-41,-42,-44,-46,-47,-48,-49" \
              --runtime --kmod mods/hmos_compat.ko
time    : 19 min
```

Artifacts:

| file | size | note |
|---|---|---|
| `hmos-image-VYG-AL00_VYG-AL30_20700130.tar.zst` | 8 525 358 666 B | 7 members, 10 673 131 520 B uncompressed |
| `hmos-runtime-0.1.0-arm64.tar.zst` | 404 714 B | hmos-host + hmos_compat.ko + libhmos_pid1.so |
| `BUILD_INFO.txt` | 2 643 B | patch matrix of this build |

## Verification (both passed)

1. **Compression stream** - `zstd -t`: `hmos-image-...tar.zst: 10673131520 bytes`, no error.
2. **Per-member digests vs manifest.json** - `build/verify_image_set.py`:

```
OK  chip_prod.img        2,353,479,680  4270579661197cdd...
OK  cust.img                 6,361,088  508355050021b288...
OK  hmos.conf                    1,292  0966577a42ca333c...
OK  patch.img                   28,672  217d15f2027d1834...
OK  sys_prod.img         3,197,706,240  84589276bf6fc544...
OK  system.img           4,125,097,984  d087c9405a1ffc68...
OK  vendor.img             990,445,568  d2d6002f7c047507...

7/7 members match, 0 bad: []
```

This is the first image set whose *contents* (not just the zstd stream) were
verified member by member.

## Patches in this build

Enabled (24): `00-core, 10-display, 11-gpu-mesa, 12-display-geometry,
15-no-crash-reboot, 16-rdb-delaynotify, 17-device-name, 20-userauth-no-tee,
22-camera-daemon-idle, 31-audio, 32-wifi, 33-vibrator, 35-bluetooth, 36-thermal,
37-kirin-daemons-off, 38-hdc-tcp, 39-sensors-hal, 50-remove-setup-wizard,
51-locale-en, 52-droitong-cgroup, 53-region-bypass-cn, 54-remove-skytone-beta,
55-celia-keyboard-en, 56-default-wallpaper-fix`

Disabled because no artifact exists yet: `21-huks-software, 41-chipset-vsync-stub,
42-ril, 44-gnss, 46-pin-lock, 47-camera, 48-nfc, 49-fingerprint, 60-debug-tools,
61-android-window`. `13-refresh-90hz` and `40-hevc-4k` stay off for lmi.

## Local fixes that this build depends on

`patches/11-gpu-mesa` ships a **directory** (`files/lib64/chipsetsdk/`: the four
EGL/GLES stubs + `libgallium-26.1.0-devel.so`), which upstream `builder.py`
could not handle. Two fixes, reproducible with
`python3 build/apply-local-fixes.py` (idempotent):

1. `check_built()` - treat a `src` ending in `/` as a directory (`os.path.isdir`)
   instead of always failing `os.path.isfile`.
2. `_apply_patch()` - a directory `src` is now installed file by file, keeping
   the SELinux label of the target file it replaces.

The Mesa `.so` files themselves (17.9 MB total) stay out of git; rebuild them with
`build/build_mesa.sh` (needs LLVM 17 on PATH, `SYSROOT`, `BISON_PKGDATADIR`).

## Known gap: patch 53 skips 11 hunks on this OTA

```
      patched /system/lib64/libcccs_countrycode_capi.z.so    (1 hunk)
      patched /system/lib64/libhuaweiid_innerkits_ndk.z.so   (1 hunk)
      patched /system/lib64/libcccs_grs.z.so                 (6 hunks)
    ! system/lib64/libhuaweiid_svc.z.so 0xc5a00+0: expected 0x00000000, got 0xd65f03c0, hunk skipped
    ! ... (11 hunks, all skipped)
```

A *clean* re-extract still skips them, so the earlier "work/ota was polluted"
explanation was wrong: the hook uses hard-coded offsets and this build of
`libhuaweiid_svc.z.so` differs from the one the offsets were derived on.
`HMOS_STRICT_HOOKS` is unset, so the build continues with the other files
patched. Next step is to re-derive these 11 sites against *this* binary
(pattern scan instead of fixed offsets) rather than trusting stale offsets.

## Device side (for the record)

Nothing from this image set has been pushed to the phone yet. `fastboot boot`
findings from the same session, which matter for the next bring-up attempt:

* `fastboot boot <image>` works: the stock boot image boots Android.
* A *corrupted but signed* stock image is also accepted - the bootloader does
  **not** enforce AVB content on the `boot` path.
* Repeated `fastboot boot` calls start failing with
  `Failed to load/authenticate boot image: Load Error`, **even for the pristine
  stock image**. `fastboot reboot-bootloader` clears it. Always reboot the
  bootloader between attempts, or the failure looks like a broken image.
* Our own `boot-lmi-325-v4.img` returns OKAY but the device falls back to
  fastboot: the kernel does not take over. `CONFIG_PSTORE/CONFIG_PSTORE_RAM/
  CONFIG_PSTORE_CONSOLE` are all on, so ramoops is the debug channel - read
  `/sys/fs/pstore/console-ramoops-0` after the attempt.
