# Region bypass: from hardcoded offsets to symbol resolution

Status: implemented, verified offline on the VYG-AL00 20700130 OTA (2026-12-24).

## The problem

`patches/53-region-bypass-cn` forces CN region identity. Three of the four
libraries it touches matched their expected instruction words, but
`system/lib64/libhuaweiid_svc.z.so` missed 11 of 12 hunks on this OTA:

```
! 0xc5a00+0: expected 0x00000000, got 0xd65f03c0   (padding cave is real code now)
! 0xea520+0: expected 0x9407d6a4, got 0x17ffffd4
! 0x247ed0+0: expected 0x97fa63b6, got 0xf94007e0
... 11 hunks skipped
```

The old hook wrote absolute addresses taken from a different HarmonyOS build.
The builder treats a mismatch as "skip and continue" (`HMOS_STRICT_HOOKS`
unset), so every build since shipped a half-patched Huawei ID library while
reporting success. Re-extracting the OTA changed nothing, which ruled out a
polluted source and confirmed the hook itself was stale.

## What the library gives us

OHOS `.z.so` files are stripped, but most keep a `.gnu_debugdata` section: an
xz-compressed minimal ELF holding only a symbol table. This one exposes 5 548
symbols, including exactly the functions the patch wanted:

```
0x143f08  HmsAccount::OSAdapter::SystemInfo::GetIssueCountryCode()
0x1a826c  HmsAccount::BasicAbility::AccountInfo::SetHomeCountryCode(std::string const&)
0x1a8398  HmsAccount::BasicAbility::AccountInfo::SetIsoCountryCode(std::string const&)
0x1adf38  HmsAccount::BasicAbility::AccountInfo::SetCountryCode(std::string const&)
0x1c5d90  HmsAccount::BasicAbility::BaseUserInfo::SetIsoCountryCode(std::string const&)
0x1c5e60  HmsAccount::BasicAbility::BaseUserInfo::SetHomeCountryCode(std::string const&)
```

`build/libsymbols.py` parses that section with plain Python (no binutils): ELF
section walk, xz inflate, then `.symtab` from the inner ELF.

## Two patch shapes

`force_return_cn` — for a function that returns `std::string`. Aarch64 passes
the destination through `x0` here (confirmed by disassembling a caller:
`mov x0, sp; bl GetIssueCountryCode`). The body is replaced by four words:

```
mov  w9, #0x4304        ; libc++ short string, size 2, "CN"
movk w9, #0x4e, lsl #16
str  x9, [x0]
ret
```

No `free` is needed: byte 0 is `0x04`, so the destructor sees a short string.

`assign_cn` — for a generated setter `void f(this, std::string const&)`. The
compiler emitted "compare, return if equal, else assign", ending in either
`add x0, x20, #field` + tail `b basic_string::operator=` (AccountInfo) or
`mov x0, x21` + `bl` (BaseUserInfo). Rather than guessing register semantics,
the patch reads both facts out of the function itself:

* the member offset comes from the `add x0, x20, #imm12` (mask `0xFFC0001F`)
  or from the write-back `ldrb wN, [x21, #imm9]!` of the BaseUserInfo shape;
* the `operator=` PLT stub is the last branch in the function whose target
  lands just past `.text`.

The stub then builds a "CN" short string on the stack and calls that same
`operator=`:

```
pacibsp / stp x29,x30,[sp,#-0x40]! / str x19,[sp,#0x10] / mov x29,sp
mov x19,x0 ; str "CN" + 3 zero words at sp+0x20
add x1,sp,#0x20 ; add x0,x19,#field ; bl operator=@plt
ldr x19,[sp,#0x10] / ldp x29,x30,[sp],#0x40 / autibsp / ret
```

Going through the real assignment operator keeps the old heap buffer freed and
the string invariants intact; writing the field directly would leak on the
long-string path.

## Verification (offline, on the pristine library)

```
$ python3 -c "..."   # apply SYMBOL_PATCHES to a copy of the extracted .so
applied 6 skipped 0
```

Disassembly of the patched copy:

```
143f08: mov  w9, #0x4304 ; movk w9, #0x4e, lsl #16 ; str x9, [x0] ; ret

1a826c: pacibsp ; stp x29,x30,[sp,#-0x40]! ; ...
1a829c: add  x0, x19, #0x668          <- AccountInfo::home country field
1a82a0: bl   0x2eef60 <basic_string::operator=@plt>

1c5d90: ... 1c5dc0: add x0, x19, #0x48  <- BaseUserInfo::iso country field
1c5dc4: bl   0x2eef60 <basic_string::operator=@plt>
```

Each stub is 72 bytes and stays inside its own function, so no code cave is
needed any more (the old hook rented 40 bytes of padding at `0xc5a00`, which
this OTA had already filled with real code).

## Notes for the next OTA

* Symbol lookup failing now prints `symbol not found` instead of silently
  skipping; `assign_cn` also refuses when the field offset or the operator=
  target cannot be recognised, so a changed code shape shows up in the log.
* The patch no longer depends on absolute addresses at all, so the same file
  should apply to the next VYG build without edits.
* `GetHuaweiIdCountryCodeImpl::execute` still returns whatever the account
  service reports. Its result is serialised into a JSON-like object whose
  layout is not established yet, so it is deliberately left unpatched.
