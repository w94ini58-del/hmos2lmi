# lmi (Redmi K30 Pro) 鸿蒙移植 · 4.19.325 内核进度

时间：2026-12-23（离线作业，手机不在线）

## 目标

stock 内核 `CONFIG_KPROBES=n`，而 HarmonyOS session 需要 kprobe 钩子。路线：自带一个
`KPROBES=y + EROFS_FS=y` 的 4.19.325 内核，`fastboot boot` 上去（不写分区），再加载 `hmos_compat.ko`。

## 已完成

| 项 | 值 |
|---|---|
| 源码 | `LineageOS/android_kernel_xiaomi_sm8250` @ `lineage-24.0`，VERSION 4.19.325，`fs/erofs` 为现代实现 |
| 配置 | `vendor/kona-perf_defconfig` + `sm8250-common.config` + `lmi.config` + `kernel/configs/hmos-lmi-419325.fragment` |
| 关键开关 | `KPROBES=y` `KPROBE_EVENTS=y` `EROFS_FS=y(+XATTR/ACL)` `MODVERSIONS=y` `KALLSYMS_ALL=y` `MODULE_SIG=n` |
| 内核产物 | `Image` 53 440 520 B，`make Image rc=0` |
| kernel release | `4.19.325-cip135-st19-fuzhi-20260913-g33d88af64048`（已与设备原厂完全一致）|
| 模块 | `hmos_compat.ko` 85 168 B，预检 PASS |
| boot 镜像 | `boot-lmi-325-v3.img` 54 898 688 B（原厂 ramdisk）；`boot-lmi-325-v3-test.img` 53 927 936 B（测试 initramfs），两者回读自校验 ok |

### 模块预检（build/verify_module.py）

```
[ok] vermagic: 4.19.325-cip135-st19-fuzhi-20260913-g33d88af64048 SMP preempt mod_unload modversions aarch64
[ok] undefined symbols: 83 checked, 0 not exported
[ok] CRC: 84 versioned, 0 mismatched
[ok] kprobe targets: 33 in source, 2 absent (ext4_fileattr_get / vfs_fileattr_get，5.12+ 符号)
PASS (0 blocking, 2 warnings)
```

## 关键发现（今天新增）

1. **vermagic 必须与原厂一致。** 树里带了 `localversion-cip137` / `localversion-st21`（内容 `-cip137` / `-st21`），
   直接编出来是 `4.19.325-cip137-st21-perf`。这不是只能看的小差别：Android 启动时会逐个 insmod
   `/vendor/lib/modules/*.ko`，vermagic 不等就直接 `version magic ... should be ...` 全部拒载，屏幕点不亮。
   修法（已固化进 `build/build_lmi325_ci.sh`）：
   - 删掉 `localversion-cip137` `localversion-st21` `localversion-cip` `localversion-st`
   - 新建 `localversion-cip135` = `-cip135`、`localversion-st19` = `-st19`
   - `CONFIG_LOCALVERSION="-fuzhi-20260913-g33d88af64048"`、`CONFIG_LOCALVERSION_AUTO=n`
   注意 localversion-* 是**叠加拼接**的，旧文件没清干净就会出现 `cip137-cip135-st21-st19` 这种怪物串。

2. **编译参数仍必须压制 -Werror。** qcom 树的 `kernel/sched/walt.h` 等对 gcc 13 有 22 处告警级错误，
   靠 `KCFLAGS="-Wno-error ..."`（Makefile:1011 才追加 KCFLAGS，顺序正确）+ `HOSTCFLAGS="-fcommon -w"` 过。

3. **WSL2 是目前最快的编译环境。** 4 核 / 7 GB，比 vm（2 核 3 GB、会被平台回收）快 3–10 倍；
   但 `wsl.exe` 必须常驻前台，`setsid nohup` 会跟发行版一起被 Terminated。

## 仍待验证（需真机）

- 新内核能不能在 lmi 上走完 init（`fastboot boot` 非破坏性）。
- vendor `.ko` 的 **CRC** 是否对得上：vermagic 已经一致，但 `MODVERSIONS` 下每个导出符号还有 CRC；
  源码同版本、配置不完全相同就可能不一致。只能上机看 dmesg 确认。
- `hmos_compat` 的 31 个可用钩子在新树是否全部 register 成功。

## 产物

- `E:\k30pro\hmos2lmi\out\Image-4.19.325-lmi-kprobes-v3`
- `E:\k30pro\hmos2lmi\out\hmos_compat-v3.ko`
- `E:\k30pro\hmos2lmi\out\boot-lmi-325-v3.img` / `boot-lmi-325-v3-test.img`
- `E:\k30pro\hmos2lmi\out\Module.symvers-v3` / `System.map-v3` / `kconfig-v3`
- 一键脚本：`flash\boot-lmi-325.bat`（识别 22f83896 → boot 测试镜像 → 90 s 后回取 bring-up 日志）
