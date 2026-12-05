#!/usr/bin/env python3
"""Wrap menu label literals in MI18N::Tr() so the menu can be localized.

Only first-argument string literals of ImGui calls are touched, and only when the
literal is a plain compile-time string (a single literal or literals joined by
whitespace). Runtime values, format specifiers and accumulations stay as they are.
Re-running the script is a no-op because wrapped arguments no longer start with a
quote.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    "OptiScaler/menu/menu_common.cpp",
    "OptiScaler/menu/menu_dx11.cpp",
    "OptiScaler/menu/menu_dx12.cpp",
    "OptiScaler/menu/menu_dx_base.cpp",
    "OptiScaler/menu/menu_overlay_base.cpp",
    "OptiScaler/menu/menu_overlay_dx.cpp",
    "OptiScaler/menu/menu_overlay_vk.cpp",
    "OptiScaler/dlssnr/DlssNr_Menu.cpp",
    "OptiScaler/dlssnr/DlssNr_MenuControls.cpp",
    "OptiScaler/dlssnr/DlssNr_PipelineUi.h",
]
# First parameter is a label shown to the user.
NAMES = [
    "TextUnformatted", "TextWrapped", "TextDisabled", "TextColored", "Text", "LabelText", "BulletText",
    "Button", "SmallButton", "Checkbox", "RadioButton", "BeginCombo", "Selectable", "MenuItem",
    "BeginTabItem", "CollapsingHeader", "SeparatorText", "SetTooltip", "TreeNodeEx", "TreeNode",
    "InputTextWithHint", "ProgressBar", "Combo", "SeparatorWithHelpMarker", "ShowHelpMarker", "HelpMarker",
]
CALL = re.compile(r"\bImGui::(" + "|".join(sorted(NAMES, key=len, reverse=True)) + r")\s*\(")
SKIP = re.compile(r"^(?:%[-0-9.#lh\*]*[diufFxsclvp]|-+[0-9.]+|#+[A-Za-z_0-9]*)$")


def parse_args(text, index):
    """Return (arguments, index after closing paren). @index is just after '('."""
    depth, start = 1, index
    in_str = escape = False
    while index < len(text):
        ch = text[index]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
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
                    return text[start:index], index + 1
        index += 1
    raise ValueError("unbalanced call")


def first_arg(arguments):
    depth, in_str, escape = 0, False, False
    for i, ch in enumerate(arguments):
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            return arguments[:i]
    return arguments


def literals_only(expr):
    """True when expr is one or more string literals and nothing else."""
    i, n, found = 0, len(expr), False
    while i < n:
        while i < n and expr[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if expr[i] != '"':
            return False
        i += 1
        while i < n:
            if expr[i] == "\\":
                i += 2
                continue
            if expr[i] == '"':
                i += 1
                break
            i += 1
        else:
            return False
        found = True
    return found


def skip(text):
    """Tokens we never wrap: ImGui ids, pure format strings, numbers."""
    return bool(SKIP.match(text))


def one_line(text, start, index):
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", start)
    return text[line_start:line_end]


def process(root, path, apply):
    full = root / path
    raw = full.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    edits, out, cursor = [], [], 0
    for match in CALL.finditer(text):
        name = match.group(1)
        try:
            arguments, end = parse_args(text, match.end())
        except ValueError:
            continue
        head = first_arg(arguments)
        span = head.strip()
        if not literals_only(head):
            continue
        raw = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', head))
        if not raw or skip(raw):
            continue
        line = one_line(text, match.start(), match.end())
        if "LOG_" in line:
            continue
        # absolute offsets of the first argument inside `arguments`
        arg_start = match.end() + arguments.index(head)
        leading = len(head) - len(head.lstrip())
        if head.strip().startswith('"') is False:
            continue
        begin = arg_start + leading
        finish = begin + len(head.strip())
        out.append(text[cursor:begin])
        out.append("MI18N::Tr(")
        out.append(text[begin:finish])
        out.append(")")
        cursor = finish
        edits.append((text.count("\n", 0, match.start()) + 1, name, raw))
    if not edits:
        return 0
    if apply:
        out.append(text[cursor:])
        data = "".join(out).encode("utf-8")
        full.write_bytes((b"\xef\xbb\xbf" + data) if bom else data)
    return len(edits)


def main():
    apply = "--write" in sys.argv
    total = 0
    for path in FILES:
        count = process(ROOT, path, apply)
        print(f"{path}: {count} label(s){'' if apply else ' [dry-run]'}")
        total += count
    print(f"total {total}")


if __name__ == "__main__":
    main()
