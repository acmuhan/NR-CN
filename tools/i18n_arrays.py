#!/usr/bin/env python3
"""Wrap array-element labels of ImGui calls in MI18N::Tr(), e.g. Selectable(models[n]).

Only the first argument is considered and only when it is exactly `name[index]`, so the
same expression used for logging or comparisons elsewhere stays untouched.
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
NAMES = ["Selectable", "Text", "TextUnformatted", "TextDisabled", "TextWrapped", "SetTooltip",
         "Button", "SmallButton", "Checkbox", "RadioButton", "TreeNode", "CollapsingHeader",
         "SeparatorText", "BulletText", "MenuItem", "BeginTabItem"]
CALL = re.compile(r"\bImGui::(" + "|".join(sorted(NAMES, key=len, reverse=True)) + r")\s*\(")
SUB = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*\s*\[\s*[A-Za-z_0-9]+\s*\]$")


def args_of(text, index):
    depth, start, spans = 1, index, []
    while index < len(text):
        ch = text[index]
        if ch == '"':
            index += 1
            while index < len(text) and text[index] != '"':
                index += 2 if text[index] == "\\" else 1
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                spans.append((start, index))
                return spans, index + 1
        elif ch == "," and depth == 1:
            spans.append((start, index))
            start = index + 1
        index += 1
    raise ValueError


for path in [p for p in sys.argv[1:] if p.endswith(('.cpp', '.h'))] or FILES:
    full = ROOT / path
    raw = full.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    edits, out, cursor, count = [], [], 0, 0
    for match in CALL.finditer(text):
        try:
            spans, _ = args_of(text, match.end())
        except ValueError:
            continue
        begin, stop = spans[0]
        arg = text[begin:stop].strip()
        if not SUB.match(arg) or text[max(0, begin - 20):begin].rstrip().endswith("MI18N::Tr("):
            continue
        lead = len(text[begin:stop]) - len(text[begin:stop].lstrip())
        offset = begin + lead
        if "MI18N::Tr(" in text[max(0, offset - 12):offset]:
            continue
        out.append(text[cursor:offset])
        out.append("MI18N::Tr(" + arg + ")")
        cursor = offset + len(arg)
        count += 1
    if edits or count:
        pass
    if count:
        out.append(text[cursor:])
        data = "".join(out).encode("utf-8")
        full.write_bytes((b"\xef\xbb\xbf" + data) if bom else data)
    print(f"{path}: {count} array label(s)")
