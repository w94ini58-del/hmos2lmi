"""Force CN region/country identity across CCCS/GRS, Huawei ID, and system params."""

import os
import struct
import sys

TEXT_VA_BIAS = 0x1000  # RX PT_LOAD vaddr - file offset for all four OHOS .z.so libraries


def _enc_branch(from_va, to_va, link=False):
    imm = (to_va - from_va) >> 2
    if not -(1 << 25) <= imm < (1 << 25):
        raise RuntimeError(f"branch out of range: {hex(from_va)} -> {hex(to_va)}")
    return (0x94000000 if link else 0x14000000) | (imm & 0x03FFFFFF)


def _grs_set_option_words(va):
    return [
        0x52886088,  # mov w8, #0x4304 (libc++ SSO len=2 + "CN")
        0x72a009c8,  # movk w8, #0x4e, lsl #16
        0xf90007e8,  # str x8, [sp, #8]
        _enc_branch(va + 12, va + 0x48),
    ]


BINARY_PATCHES = {
    "system/lib64/libcccs_countrycode_capi.z.so": [
        # GetSerCountryCode: populate homeCountryCode & registerCountryCode with "CN" SSO
        (0x2620, [0x6f00e400], [
            0x6f00e400,
            0x910003f9,
            0xf9001bff,
            0xad0083e0,
            0x3d8003e0,
            0x52886088,
            0x72a009c8,
            0xf90007e8,
            0xf90013e8,
        ]),
    ],
    "system/lib64/libhuaweiid_innerkits_ndk.z.so": [
        # GetHuaweiIDCountryCode: assign "CN\0" to both country strings, preserve userId
        (0x2727c, [0xd0ffff01], [
            0x5289c868,  # mov w8, #0x4e43 ("CN\0\0")
            0xb90003e8,  # str w8, [sp]
            0x91002280,  # add x0, x20, #8
            0x910003e1,  # add x1, sp, #0
            _enc_branch(0x2727c + 16, 0x3eaf0, link=True),
            0x91008280,  # add x0, x20, #0x20
            0x910003e1,  # add x1, sp, #0
            _enc_branch(0x2727c + 28, 0x3eaf0, link=True),
            0xb9000293,  # str w19, [x20]
            0x2a1f03f6,  # mov w22, wzr
            _enc_branch(0x2727c + 40, 0x2767c),
        ]),
    ],
    "system/lib64/libcccs_grs.z.so": [
        # CountryCodeUtil::GetIssueCountryCodeInner -> "CN" SSO
        (0x6fe04, [0x52800dc8], [
            0x52886088,
            0x72a009c8,
            0xf9000268,
            0xa900fe7f,
            _enc_branch(0x6fe14, 0x70354),
        ]),
        # CountryCodeUtil::GetIssueCountryCode -> "CN" SSO
        (0x70524, [0x910023e8], [
            0x52886088,
            0x72a009c8,
            0xf9000268,
            _enc_branch(0x70530, 0x70594),
        ]),
        # CountryCodeUtil::GetCountryCodes -> ser=reg=issue="CN"
        (0x709f0, [0x910023f6], [
            0x5289c868,
            0xb90003e8,
            0xaa1403e0,
            0x910003e1,
            _enc_branch(0x709f0 + 16, 0x7ccd0, link=True),
            0xaa1303e0,
            0x910003e1,
            _enc_branch(0x709f0 + 28, 0x7ccd0, link=True),
            0xaa1503e0,
            0x910003e1,
            _enc_branch(0x709f0 + 40, 0x7ccd0, link=True),
            0x2a1f03f5,
            _enc_branch(0x709f0 + 48, 0x70b30),
        ]),
        # GrsClientOptionsImpl::{SetSerCountry, SetRegCountry, SetIssueCountry}
        (0x57308, [0x940095a2], _grs_set_option_words(0x57308)),
        (0x573f4, [0x94009567], _grs_set_option_words(0x573f4)),
        (0x574e0, [0x9400952c], _grs_set_option_words(0x574e0)),
    ],
    }

# libhuaweiid_svc.z.so is patched through its symbol table instead of raw
# addresses: every OTA links this library differently, and a hunk that silently
# misses a shifted offset was the reason an earlier build shipped half-patched.
# "force_return_cn" overwrites a function that returns std::string (sret in x0)
# with a stub that stores a short-string "CN" and returns.
# "assign_cn" rewrites a country-code setter so the member field it owns always
# ends up as "CN": the field offset and the basic_string::operator= it calls are
# read out of the function itself, so no offset is hardcoded.
SYMBOL_PATCHES = {
    "system/lib64/libhuaweiid_svc.z.so": {
        "force_return_cn": [
            # std::string HmsAccount::OSAdapter::SystemInfo::GetIssueCountryCode()
            "_ZN10HmsAccount9OSAdapter10SystemInfo19GetIssueCountryCodeEv",
        ],
        "assign_cn": [
            # void f(this, const std::string &countryCode) -- every setter that
            # feeds the Huawei ID country/iso/home fields.
            "_ZN10HmsAccount12BasicAbility11AccountInfo18SetHomeCountryCodeERKNSt3__h12basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEE",
            "_ZN10HmsAccount12BasicAbility11AccountInfo17SetIsoCountryCodeERKNSt3__h12basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEE",
            "_ZN10HmsAccount12BasicAbility11AccountInfo14SetCountryCodeERKNSt3__h12basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEE",
            "_ZN10HmsAccount12BasicAbility12BaseUserInfo17SetIsoCountryCodeERKNSt3__h12basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEE",
            "_ZN10HmsAccount12BasicAbility12BaseUserInfo18SetHomeCountryCodeERKNSt3__h12basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEE",
        ],
    },
}

CUSTOMIZATION_PARA = (
    "const.cust.region=CN\n"
    "const.cust.home_region=CN\n"
    "const.cust.post_custom_region=CN\n"
    "const.cust.vendor=hw\n"
    "const.cust.vendorcountry=hw/cn\n"
    "const.global.region=CN\n"
)


def _patch_elf(tree, rel, hunks):
    """Apply the hunks; hunks whose original instructions do not match are skipped.

    The addresses below were taken from one HarmonyOS build. Another OTA version
    links the same file with shifted code, so a mismatch must not abort the whole
    build: the remaining hunks still apply and the log says what was left out.
    Set HMOS_STRICT_HOOKS=1 to turn mismatches back into errors.
    """
    if not tree.exists(rel):
        print("    ! missing %s in system image, region patch skipped" % rel)
        return 0
    strict = os.environ.get("HMOS_STRICT_HOOKS") == "1"
    done = skipped = 0
    with open(tree.path(rel), "r+b") as fh:
        data = bytearray(fh.read())
        for va, exp_words, new_words in hunks:
            off = va - TEXT_VA_BIAS
            bad = None
            for idx, exp in enumerate(exp_words):
                if off + (idx + 1) * 4 > len(data):
                    bad = "0x%x+%d: past the end of the file" % (va, idx * 4)
                    break
                got = struct.unpack_from("<I", data, off + idx * 4)[0]
                if got != exp:
                    bad = "0x%x+%d: expected 0x%08x, got 0x%08x" % (va, idx * 4, exp, got)
                    break
            if bad:
                if strict:
                    raise RuntimeError("%s %s" % (rel, bad))
                print("    ! %s %s, hunk skipped" % (rel, bad))
                skipped += 1
                continue
            for idx, word in enumerate(new_words):
                struct.pack_into("<I", data, off + idx * 4, word)
            done += 1
        fh.seek(0)
        fh.write(data)
        fh.truncate()
    return done, skipped


def _load_libsymbols():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(os.path.dirname(here))
    extra = os.path.join(root, "build")
    if extra not in sys.path:
        sys.path.insert(0, extra)
    import libsymbols  # noqa: E402  (build/libsymbols.py in this repo)
    return libsymbols


def _patch_elf_symbols(path, rel, spec):
    """Apply symbol addressed hunks to one library in place."""
    if not os.path.exists(path):
        print("    ! missing %s in system image, region patch skipped" % rel)
        return 0, 0
    libsym = _load_libsymbols()
    symbols = libsym.load_symbols(path)
    if not symbols:
        print("    ! %s has no .gnu_debugdata, symbol hunks skipped" % rel)
        return 0, len(spec.get("force_return_cn", [])) + len(spec.get("assign_cn", []))
    with open(path, "r+b") as fh:
        data = bytearray(fh.read())
    text_off, text_size, text_va = libsym.text_range(path)

    def patch_words(va, words):
        off = va - (text_va - text_off)
        struct.pack_into("<%dI" % len(words), data, off, *words)

    def read_word(va):
        return struct.unpack_from("<I", data, va - (text_va - text_off))[0]

    done = skipped = 0
    # force_return_cn: mov w9,#0x4304 ; movk w9,#0x4e,lsl#16 ; str x9,[x0] ; ret
    stub = [0x52886089, 0x72A009C9, 0xF9000009, 0xD65F03C0]
    for name in spec.get("force_return_cn", []):
        va = symbols.get(name)
        if va is None:
            print("    ! %s: symbol not found, hunk skipped" % name)
            skipped += 1
            continue
        # Only clobber code that starts a real function (pacibsp prologue);
        # anything else means the symbol table does not match the file.
        first = read_word(va)
        if first != 0xD503237F:
            print("    ! %s: entry is not pacibsp (%#010x), hunk skipped" % (name, first))
            skipped += 1
            continue
        patch_words(va, stub)
        done += 1
    # assign_cn: rewrite the setter body so it assigns a short "CN" into its
    # own member field through the library's own basic_string::operator=,
    # instead of the value the caller passed in.
    for name in spec.get("assign_cn", []):
        va = symbols.get(name)
        if va is None:
            print("    ! %s: symbol not found, hunk skipped" % name)
            skipped += 1
            continue
        nxt = _next_symbol(symbols, va)
        if nxt is None or nxt - va < 72:
            print("    ! %s: not enough room inside the function, hunk skipped" % name)
            skipped += 1
            continue
        if read_word(va) != 0xD503237F:
            print("    ! %s: entry is not pacibsp, hunk skipped" % name)
            skipped += 1
            continue
        words = [read_word(va + i * 4) for i in range((nxt - va) // 4)]

        field = _field_offset(words)
        assign_va = _assign_plt(words, va, text_va + text_size)
        if field is None or assign_va is None:
            print("    ! %s: member field / operator= not recognised, hunk skipped" % name)
            skipped += 1
            continue
        stub = [
            0xD503237F,                                  # pacibsp
            0xA9BC7BFD,                                  # stp x29, x30, [sp, #-0x40]!
            0xF9000BF3,                                  # str x19, [sp, #0x10]
            0x910003FD,                                  # mov x29, sp
            0xAA0003F3,                                  # mov x19, x0
            0x52886088,                                  # mov w8, #0x4304   ("CN" SSO)
            0x72A009C8,                                  # movk w8, #0x4e, lsl #16
            0xF90013E8,                                  # str x8, [sp, #0x20]
            0xF90017FF,                                  # str xzr, [sp, #0x28]
            0xF9001BFF,                                  # str xzr, [sp, #0x30]
            0xF9001FFF,                                  # str xzr, [sp, #0x38]
            0x910083E1,                                  # add x1, sp, #0x20
            0x91000000 | ((field & 0xFFF) << 10) | (19 << 5),  # add x0, x19, #field
            libsym.enc_branch(va + 13 * 4, assign_va, link=True),  # bl operator=
            0xF9400BF3,                                  # ldr x19, [sp, #0x10]
            0xA8C47BFD,                                  # ldp x29, x30, [sp], #0x40
            0xD50323FF,                                  # autibsp
            0xD65F03C0,                                  # ret
        ]
        patch_words(va, stub)
        done += 1
    with open(path, "r+b") as fh:
        fh.seek(0)
        fh.write(data)
        fh.truncate()
    return done, skipped


def _next_symbol(symbols, va):
    """Address of the symbol that follows `va`, i.e. the end of that function."""
    higher = [a for a in symbols.values() if a > va]
    return min(higher) if higher else None


def _field_offset(words):
    """Member offset used by a generated std::string setter.

    Two shapes show up in this library:
      * AccountInfo:  add x0, x20, #field        (assign through a temporary)
      * BaseUserInfo: ldrb wN, [x21, #field]!    (x21 becomes &field)
    """
    for word in words:
        # add x0, x20, #imm12  (imm occupies bits 10..21, so the mask has to
        # clear the whole immediate field, not just its top half)
        if word & 0xFFC0001F == 0x91000000 and (word >> 5) & 0x1F == 20:
            return (word >> 10) & 0xFFF
    for word in words:
        if word & 0xFFE00C00 == 0x38400C00 and (word >> 5) & 0x1F == 21:
            return (word >> 12) & 0x1FF  # ldrb wN, [x21, #imm9]!
    return None


def _assign_plt(words, va, text_end):
    """Address of the basic_string::operator= PLT stub this function tail-calls."""
    found = None
    for idx, word in enumerate(words):
        if word & 0xFC000000 not in (0x94000000, 0x14000000):
            continue
        imm = word & 0x03FFFFFF
        if imm & 0x02000000:
            imm -= 0x04000000
        target = va + idx * 4 + imm * 4
        if text_end <= target < text_end + 0x4000:
            found = target  # the last out-of-text branch is the operator= tail call
    return found


def apply(ctx):
    sys_tree = ctx.system()
    for rel, hunks in BINARY_PATCHES.items():
        _patch_elf(sys_tree, rel, hunks)
        ctx.info(f"  patched /{rel} ({len(hunks)} hunk(s))")

    for rel, spec in SYMBOL_PATCHES.items():
        done, skipped = _patch_elf_symbols(sys_tree.path(rel), rel, spec)
        ctx.info(f"  patched /{rel} (symbol hunks: {done} applied, {skipped} skipped)")

    sys_tree.add_file(
        None,
        "system/etc/param/customization.para",
        "0644",
        label_from="system/etc/param/i18n.para",
        data=CUSTOMIZATION_PARA.encode("utf-8"),
    )
    ctx.info("  wrote /system/etc/param/customization.para (const.cust.region=CN)")
