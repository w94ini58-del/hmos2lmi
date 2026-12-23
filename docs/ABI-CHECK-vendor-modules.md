# ABI 交叉比对：参考机 vendor 模块 vs 我们的内核

2026-12-23 离线结论。

## 做法

手上没有 lmi 的 vendor 模块，就把同代同 SoC 的 munch（Redmi K40S，SM8250，也是 4.19.325 / Android 17，
magisk 已 root）的 `/vendor/lib/modules/*.ko` 拉下来当参考样本：

```
adb shell su -c 'cd /vendor/lib/modules && tar -cf /data/local/tmp/mods.tar *.ko'
adb pull /data/local/tmp/mods.tar
python3 tools/vendor_abi_check.py mods.tar out/Module.symvers
```

## 结果（44 个模块，对比我们的 v4 内核 Module.symvers）

```
versioned symbol refs: 3328  crc-match: 1285  crc-mismatch: 1965  not-exported: 78
match rate: 38.61%
```

最糟的几个：`qca_cld3_qca6490.ko`(249 不符)、`qca_cld3_qca6390.ko`(249)、`exfat.ko`(91)、
`audio_q6.ko`(76)、`audio_platform.ko`(76)。

## 结论（重要）

**只把 vermagic 对齐是不够的。** `CONFIG_MODVERSIONS=y` 下每个导入符号还有 CRC，CRC 由符号的类型声明
决定，与编译器的输​​入配置（struct 布局、配置开关）强相关。只要源码树/配置与厂商构建不同，CRC 就会
大面积不同 — 实测只有 38.6% 能对。这意味着：

- 用我们自编的 4.19.325 内核去 **引导 stock Android 17 ROM**，vendor 模块会 insmod 失败，
  显示屏/触摸/音频这些依赖 `lcd.ko` 之类模块的部分起不来。
- 所以「自带内核 + stock ramdisk 启动 Android」这条路只能用来做**验证性启动**，不能作为最终形态。
- 真正要跑的目标（HarmonyOS session / DSU）必须是**自带驱动模块**的，不依赖 Android 侧 vendor .ko。
  这也正是 hmos2tapas 类方案的做法：OHOS 侧自己编内核模块。

## 待做的确认

lmi 上线后，把 **lmi 自己**的 `/vendor/lib/modules` 拉下来跑同一个脚本，拿到权威数字：

- 若也是 30～40% 匹配 → 彻底放弃「Android + 自编内核」，直接走 DSU + OHOS 自带模块。
- 若有 90%+ → 说明 munch 的包本身太偏（Extreme++Gaming 树），lmi 的还能用，可以试着 boot 一下看
  哪几个模块挂了，挑着带。
