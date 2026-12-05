#!/usr/bin/env python3
"""Check that every menu label routed through MI18N::Tr() has a zh_CN entry.

Parses the C++ sources, decodes string-literal escapes, joins adjacent literals the way
the compiler would, and reports keys that are missing from menu/locale/zh_CN.json.
Run from the repository root: python tests/i18n_coverage.py
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    "OptiScaler/menu/menu_common.cpp",
    "OptiScaler/menu/menu_common.h",
    "OptiScaler/dlssnr/DlssNr_Menu.cpp",
    "OptiScaler/dlssnr/DlssNr_MenuControls.cpp",
    "OptiScaler/dlssnr/DlssNr_PipelineUi.h",
]
# (name, pattern); both paths end up in MI18N::Tr().
PATHS = [
    ("MI18N::Tr()", re.compile(r"MI18N::Tr\(")),
    # \b keeps ShowHelpMarker / SeparatorWithHelpMarker out.
    ("HelpMarker()", re.compile(r"\bHelpMarker\(")),
]
SKIP = re.compile(r"^%[-0-9.#lh\*]*[diufFxsclvp]$")

# Not prose, so deliberately left untranslated: single symbols, separators, plain numbers,
# and lines that are only a technical identifier plus printf fields (dll names, API names).
NON_PROSE = {
    "R",
    " | ",
    "(%d)",
    "0",
    "1",
    "2",
    "3",
    "4",
    "8",
    "16",
    "nvngx_dlss : %s",
    "nvngx_dlssd : %s",
    "nvngx.dll: %s",
    "nvngx replacement: %s",
    "libxess: %s",
    "D3D11 %s| %s %d.%d.%d%s",
    "D3D12 %s| %s %d.%d.%d",
    "Vulkan %s| %s %d.%d.%d%s",
    "%dx%d -> %dx%d (%.1f) [%dx%d (%.1f)]",
    "%08x, %s->%s, Count: %llu, %s",
}


def decode(literal_body: str) -> str:
    out, i = [], 0
    while i < len(literal_body):
        ch = literal_body[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        nxt = literal_body[i + 1]
        mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "'": "'", "0": "\0"}
        out.append(mapping.get(nxt, nxt))
        i += 2
    return "".join(out)


def literals_at(text: str, start: int):
    """Return (joined text, end index) when a run of string literals starts at @start."""
    i, parts = start, []
    while True:
        while i < len(text) and text[i] in " \t\r\n":
            i += 1
        if i >= len(text) or text[i] != '"':
            break
        i += 1
        begin = i
        while i < len(text):
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == '"':
                break
            i += 1
        parts.append(decode(text[begin:i]))
        i += 1
    return ("".join(parts), i) if parts else (None, start)


def main() -> int:
    table = json.loads((ROOT / "OptiScaler/menu/locale/zh_CN.json").read_text(encoding="utf-8"))
    missing, checked, total = [], {}, 0
    for name, pattern in PATHS:
        count = 0
        for path in FILES:
            text = (ROOT / path).read_text(encoding="utf-8-sig")
            for match in pattern.finditer(text):
                key, _ = literals_at(text, match.end())
                if key is None:
                    continue
                count += 1
                if SKIP.match(key) or key in NON_PROSE or key.strip() == "":
                    continue
                if key not in table:
                    line = text.count("\n", 0, match.start()) + 1
                    missing.append(f"{path}:{line}: {key!r}")
        checked[name] = count
        total += count

    for name, count in checked.items():
        print(f"{name} call sites with literals: {count}")
    print(f"call sites with literals: {total}")
    print(f"table entries: {len(table)}")
    print(f"missing entries: {len(missing)}")
    for entry in missing:
        print("  " + entry)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
