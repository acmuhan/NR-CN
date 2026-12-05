#!/usr/bin/env python3
"""Check that every menu string reaching ImGui has a zh_CN entry.

Scans the C++ sources for the call sites whose text ends up on screen:
  MI18N::Tr()                 already routed explicitly
  ShowHelpMarker()            tip -> ShowTooltip -> ImGui::TextUnformatted(MI18N::Tr(tip))
  SeparatorWithHelpMarker()   both the label and the tip
  HelpMarker()                the DlssNr variant
  ImGui::Text*/TextColored    display-text arguments that were never routed (a bug, reported
                              separately); this covers a plain literal as well as an expression
                              such as a ternary or concatenation that carries prose literals, so a
                              `? "a" : "b"` cannot slip through as "not a literal'

String literals are decoded, adjacent literals are joined the way the compiler joins them,
and every key is looked up in menu/locale/zh_CN.json. Comments are stripped first so
documented-out code is not counted, and a TextColored colour argument is skipped instead of
being mistaken for the label.

Run from the repository root: python tests/i18n_coverage.py
Exit code 0 only when nothing is missing and no ImGui text literal bypasses MI18N.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    "OptiScaler/menu/menu_common.cpp",
    "OptiScaler/menu/menu_common.h",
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
# (label, call regex, index of the display-text argument)
ROUTES = [
    ("MI18N::Tr()", re.compile(r"\bMI18N::Tr\("), 0),
    ("ShowHelpMarker()", re.compile(r"\bShowHelpMarker\("), 0),
    ("SeparatorWithHelpMarker() label", re.compile(r"\bSeparatorWithHelpMarker\("), 0),
    ("SeparatorWithHelpMarker() tip", re.compile(r"\bSeparatorWithHelpMarker\("), 1),
    ("HelpMarker()", re.compile(r"\bHelpMarker\("), 0),
]
# ImGui text calls: a literal here was never routed, so it is an error even if translated.
IMGUI_TEXT = re.compile(r"\bImGui::(TextColored|TextDisabled|TextWrapped|TextUnformatted|Text)\s*\(")
IMGUI_TEXT_ARG = {"TextColored": 1}
# ImGui ids ("##2"), numbers, and pure printf layouts ("%-12s %4.1fms") are not prose.
SKIP = re.compile(r"^(?:%[-0-9.#lh\*]*[diufFxsclvp]|-+[0-9.]+|#+[A-Za-z_0-9]*)$")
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


def strip_comments(text: str) -> str:
    """Blank out // and /* */ while keeping offsets and line numbers, without touching strings."""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'":
            quote = ch
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            out[i] = out[i + 1] = " "
            i += 2
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            if i < n:
                out[i] = out[i + 1] = " "
                i += 2
            continue
        i += 1
    return "".join(out)


def split_args(text: str, start: int):
    """Top-level argument spans of a call whose '(' ends at @start."""
    depth, i, spans = 1, start, []
    arg_start = i
    while i < len(text):
        ch = text[i]
        if ch in "\"'":
            quote = ch
            i += 1
            while i < len(text):
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    break
                i += 1
            i += 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                spans.append((arg_start, i))
                return spans
        elif ch == "," and depth == 1:
            spans.append((arg_start, i))
            arg_start = i + 1
        i += 1
    return spans


def literals_only(expr: str):
    """(joined text) when expr is one or more string literals and nothing else, else None."""
    i, n, parts = 0, len(expr), []
    while i < n:
        while i < n and expr[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if expr[i] != '"':
            return None
        i += 1
        begin = i
        while i < n:
            if expr[i] == "\\":
                i += 2
                continue
            if expr[i] == '"':
                break
            i += 1
        parts.append(decode(expr[begin:i]))
        i += 1
    return "".join(parts) if parts else None


def mask_routed(expr: str) -> str:
    """Blank out MI18N::Tr(...)/TrList(...) spans so already-translated text is not reported."""
    out = list(expr)
    for match in re.finditer(r"\bMI18N::(?:Tr|TrList)\s*\(", expr):
        for begin, end in split_args(expr, match.end()):
            for i in range(match.start(), end):
                out[i] = " "
    return "".join(out)


def prose_literals(expr: str):
    """Decoded string literals in expr that look like prose (any position, not only the first)."""
    found, i, n = [], 0, len(expr)
    while i < n:
        if expr[i] == '"':
            i += 1
            begin = i
            while i < n:
                if expr[i] == "\\":
                    i += 2
                    continue
                if expr[i] == '"':
                    break
                i += 1
            text = decode(expr[begin:i])
            if is_prose(text):
                found.append(text)
            i += 1
            continue
        i += 1
    return found


def decode(body: str) -> str:
    out, i = [], 0
    mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "'": "'", "0": "\0"}
    while i < len(body):
        ch = body[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        nxt = body[i + 1] if i + 1 < len(body) else ""
        out.append(mapping.get(nxt, nxt))
        i += 2
    return "".join(out)


def format_only(text: str) -> bool:
    # std::format placeholders ("{}", "{:>4}") are layout, not prose.
    text = re.sub(r"\{[^{}]*\}", "", text)
    stripped = re.sub(r"%[-0-9.#lh\*]*[diufFxsclvp]", "", text)
    tokens = re.sub(r"\b(?:ms|fps|FPS|s|x|X|MB|GB|%)\b", "", stripped)
    return text.strip() != "" and tokens.strip(" \t:,-/()[]|") == ""


def is_prose(key: str) -> bool:
    return key.strip() != "" and not SKIP.match(key) and key not in NON_PROSE and not format_only(key)


def main() -> int:
    table = json.loads((ROOT / "OptiScaler/menu/locale/zh_CN.json").read_text(encoding="utf-8"))
    missing, unwrapped, counts = [], [], {}

    for label, pattern, index in ROUTES:
        count = 0
        for path in FILES:
            text = strip_comments((ROOT / path).read_text(encoding="utf-8-sig"))
            for match in pattern.finditer(text):
                spans = split_args(text, match.end())
                if len(spans) <= index:
                    continue
                key = literals_only(text[spans[index][0] : spans[index][1]])
                if key is None:
                    continue
                count += 1
                if not is_prose(key):
                    continue
                if key not in table:
                    line = text.count("\n", 0, match.start()) + 1
                    missing.append(f"{path}:{line}: {key!r}")
        counts[label] = count

    routed = re.compile(r"\bMI18N::(?:Tr|TrList)\s*\(")
    for path in FILES:
        text = strip_comments((ROOT / path).read_text(encoding="utf-8-sig"))
        for match in IMGUI_TEXT.finditer(text):
            spans = split_args(text, match.end())
            index = IMGUI_TEXT_ARG.get(match.group(1), 0)
            if len(spans) <= index:
                continue
            arg = text[spans[index][0] : spans[index][1]]
            if routed.search(arg) and not mask_routed(arg).strip():
                continue  # the whole argument is one Tr()/TrList() call: already routed
            line = text.count("\n", 0, match.start()) + 1
            key = literals_only(arg)
            if key is not None:
                if is_prose(key):
                    unwrapped.append(f"{path}:{line}: {match.group(1)}({key!r})")
                continue
            # Not a plain literal: still an error when the expression carries English prose,
            # as in `TextWrapped(flag ? "..." : "...")`. Text already inside Tr() is masked.
            for prose in prose_literals(arg if not routed.search(arg) else mask_routed(arg)):
                unwrapped.append(f"{path}:{line}: {match.group(1)}() arg {index} carries {prose!r}")

    total = sum(counts.values())
    for label, count in counts.items():
        print(f"{label} call sites with literals: {count}")
    print(f"routed call sites with literals: {total}")
    print(f"table entries: {len(table)}")
    print(f"missing entries: {len(missing)}")
    for entry in missing:
        print("  missing " + entry)
    print(f"ImGui text literals not routed through MI18N::Tr(): {len(unwrapped)}")
    for entry in unwrapped:
        print("  unwrapped " + entry)
    return 1 if missing or unwrapped else 0


if __name__ == "__main__":
    sys.exit(main())
