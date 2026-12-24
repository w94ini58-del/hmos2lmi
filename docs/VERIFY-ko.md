# hmos_compat.ko 离线预检报告（K30 Pro / lmi）

检查对象：`hmos_compat-v4.ko`（85 168 B，`build/verify_module.py`）
对照内核：`Image-4.19.325-lmi-v4` 的 `Module.symvers` / `System.map` / `kconfig-v4`
时间：2026-12-24

## 结果：PASS（0 阻断，2 条仅告警且为误报）

```
[ok] vermagic: 4.19.325-cip135-st19-fuzhi-20260913-g33d88af64048 SMP preempt mod_unload modversions aarch64
[ok] undefined symbols: 83 checked, 0 not exported
[ok] CRC: 84 versioned, 0 mismatched
[ok] kprobe targets: 33 in source, 2 absent from this kernel
       warn: ext4_fileattr_get (hook would stay off)
       warn: vfs_fileattr_get (hook would stay off)
```

## 两条告警是误报

`ext4_fileattr_get` / `vfs_fileattr_get` 只在 `LINUX_VERSION_CODE >= 5.12` 的分支里出现，
而 4.19 走的是 `#else` 分支的 `ext4_ioctl(FS_IOC_GETFLAGS)` 路径。直接查 ko 的字符串确认：

| 符号 | 在 ko 里出现次数 | 在内核 System.map |
| --- | --- | --- |
| ext4_fileattr_get | 0 | 无 |
| vfs_fileattr_get | 0 | 无 |
| ext4_ioctl | 3 | 有 |

即：这两个 kprobe 从来没编进模块，内核里缺不缺都无所谓。

## 结论

模块侧已经满足 `insmod` 的全部条件：vermagic 逐字相等、83 个外部符号全部由内核导出、
84 个 CRC 全部一致（`CONFIG_MODVERSIONS=y` 下这是最容易炸的一环，现在是零差异）。
剩下唯一的未知项在真机：`module_layout` 这类结构性 CRC 只有在真正 `insmod` 时才会被校验一次。

## 复现命令

```bash
mkdir -p /tmp/kchk/include/config
cp Module.symvers /tmp/kchk/; cp System.map /tmp/kchk/
cp kconfig-v4 /tmp/kchk/.config
echo 4.19.325-cip135-st19-fuzhi-20260913-g33d88af64048 > /tmp/kchk/include/config/kernel.release
python3 build/verify_module.py --ko hmos_compat.ko --tree /tmp/kchk \
    --source kernel/hmos_compat/hmos_compat.c
```

另外 image set 包（8 574 651 111 B）已逐成员校验：7 个文件 sha256 全对，未压缩合计 10 661 209 356 B。
