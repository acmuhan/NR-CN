#!/usr/bin/env python3
"""Generate OptiScaler/menu/menu_i18n_data.cpp from menu/locale/*.json.

Every non-ASCII byte is emitted as its own "\\xNN" literal. MSVC reads source files in
the system ANSI codepage unless /utf-8 is passed, and this project builds on plain
msbuild defaults, so byte escapes are the only form that cannot be mangled.
"""
import json
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOCALE = ROOT / "OptiScaler" / "menu" / "locale" / "zh_CN.json"
OUT = ROOT / "OptiScaler" / "menu" / "menu_i18n_data.cpp"

HEADER = """// Generated from menu/locale/zh_CN.json by tools/i18n_gen.py. Do not edit by hand.

#include "pch.h"
#include "menu_i18n.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <unordered_map>

namespace MI18N
{
namespace
{
struct Entry
{
    const char* en;
    const char* zh;
};

// clang-format off
const Entry kEntries[] = {
"""

FOOTER = """};
// clang-format on

const std::unordered_map<std::string_view, const char*>& Index()
{
    static const std::unordered_map<std::string_view, const char*> index = []
    {
        std::unordered_map<std::string_view, const char*> map;
        map.reserve((sizeof(kEntries) / sizeof(kEntries[0])) * 2);
        for (const auto& entry : kEntries)
            map.emplace(std::string_view { entry.en }, entry.zh);
        return map;
    }();
    return index;
}
} // namespace

std::size_t EntryCount()
{
    return sizeof(kEntries) / sizeof(kEntries[0]);
}

const char* Tr(const char* en)
{
    if (en == nullptr || *en == '\\0')
        return en;

    if (const char* translated = FromOverride(en, std::char_traits<char>::length(en)); translated != nullptr)
        return translated;

    const auto& index = Index();
    const auto it = index.find(std::string_view { en });
    return it != index.end() ? it->second : en;
}

const char* Tr(const char* en, std::size_t len)
{
    if (en == nullptr || len == 0)
        return en;

    if (const char* translated = FromOverride(en, len); translated != nullptr)
        return translated;

    const auto& index = Index();
    const auto it = index.find(std::string_view { en, len });
    return it != index.end() ? it->second : en;
}
} // namespace MI18N
"""


def literal(text: str) -> str:
    """UTF-8 bytes as concatenated "\\xNN" literals; ASCII stays readable."""
    out = []
    for byte in text.encode("utf-8"):
        if 0x20 <= byte <= 0x7E and byte not in (0x22, 0x5C):
            out.append(chr(byte))
        elif byte == 0x0A:
            out.append("\\n")
        elif byte == 0x09:
            out.append("\\t")
        else:
            out.append(f"\\x{byte:02X}")
    # keep each byte escape in its own literal so a following hex digit cannot extend it
    parts, current = [], ""
    for piece in out:
        if piece.startswith("\\x"):
            if current:
                parts.append(current)
                current = ""
            parts.append(piece)
        else:
            current += piece
    if current:
        parts.append(current)
    return " ".join(f'"{p}"' for p in parts)


def main() -> None:
    table = json.loads(LOCALE.read_text(encoding="utf-8"))
    rows = []
    for en, zh in table.items():
        rows.append(f"    {{ {literal(en)},\n      {literal(zh)} }},")
    OUT.write_text(HEADER + "\n".join(rows) + "\n" + FOOTER, encoding="ascii", newline="\n")

    # The repository runs a clang-format check over OptiScaler/, so keep the generated
    # file in that style. The entry table itself is inside a clang-format off/on block.
    formatter = shutil.which("clang-format")
    if formatter:
        subprocess.run([formatter, "-i", str(OUT)], check=True)
    else:
        print("clang-format not found; the generated file may fail the format check")

    print(f"{OUT.relative_to(ROOT)}: {len(table)} entries")


if __name__ == "__main__":
    main()
