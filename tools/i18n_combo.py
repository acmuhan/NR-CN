#!/usr/bin/env python3
"""Route ImGui::Combo item lists through MI18N::TrList().

The label (first argument) is handled by i18n_wrap.py; this covers the second argument,
which is the NUL separated item list. Only a bare identifier is rewritten, so inline
"a\\0b\\0" literals are left for a human to decide on.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    "OptiScaler/menu/menu_common.cpp",
    "OptiScaler/dlssnr/DlssNr_Menu.cpp",
    "OptiScaler/dlssnr/DlssNr_MenuControls.cpp",
]
CALL = re.compile(r"\bImGui::Combo\s*\(")
IDENT = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")


def split_args(text, index):
    depth, start, args, in_str, esc = 1, index, [], False, False
    chunk_start = index
    while index < len(text):
        ch = text[index]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    args.append((chunk_start, index))
                    return args, index + 1
            elif ch == "," and depth == 1:
                args.append((chunk_start, index))
                chunk_start = index + 1
        index += 1
    raise ValueError


def main():
    apply = "--write" in sys.argv
    total = 0
    for path in FILES:
        full = ROOT / path
        raw = full.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        out, cursor, count = [], 0, 0
        for match in CALL.finditer(text):
            try:
                spans, end = split_args(text, match.end())
            except ValueError:
                continue
            if len(spans) < 4:
                continue
            start, stop = spans[2]
            arg = text[start:stop]
            stripped = arg.strip()
            if not IDENT.match(stripped) or stripped.startswith("MI18N::TrList("):
                continue
            if "MI18N::TrList(" in text[max(0, start - 20):start]:
                continue
            out.append(text[cursor:start])
            out.append(" MI18N::TrList(" + stripped + ") ")
            cursor = stop
            count += 1
        print(f"{path}: {count} item list(s){'' if apply else ' [dry-run]'}")
        total += count
        if apply and count:
            out.append(text[cursor:])
            data = "".join(out).encode("utf-8")
            full.write_bytes((b"\xef\xbb\xbf" + data) if bom else data)
    print(f"total {total}")


if __name__ == "__main__":
    main()
