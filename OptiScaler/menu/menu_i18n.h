// Menu localization layer (NR-CN).
//
// Menu text is hard-coded English. Every label that reaches ImGui goes through MI18N::Tr()
// (see tools/i18n_wrap.py), which looks the English string up in a compiled-in table and
// returns Simplified Chinese when an entry exists. Unknown strings come back unchanged, so
// a missing entry degrades to English instead of an empty label.
//
// Keeping the strings at the call sites means an upstream merge only has to re-run the wrap
// script, and adding another language is one more table beside locale/zh_CN.json. That JSON
// is also read at runtime ([Menu] LocaleFile, default locale\zh_CN.json next to the DLL), so
// wording can be changed without rebuilding.
//
// Strings are UTF-8 in, UTF-8 out.
#pragma once

#include <cstddef>

namespace MI18N
{
// Translation for a NUL terminated English string; returns @en itself when unknown.
const char* Tr(const char* en);

// Same, for a counted string (std::string::c_str() plus size is also fine).
const char* Tr(const char* en, std::size_t len);

// Translation for a NUL separated item list as ImGui::Combo expects it (double NUL
// terminated). Each item is looked up on its own; the returned buffer is reused by the next
// call, so pass it straight to ImGui.
const char* TrList(const char* items);

// Same for an ImGui item array, e.g. ImGui::Combo(label, &i, arr, IM_ARRAYSIZE(arr)).
const char* TrList(const char* const* items, int count);

// Number of compiled-in entries; the key coverage check reports against this.
std::size_t EntryCount();

// Internal: lookup in the table LoadOverrideFile() filled; nullptr when the key is absent.
const char* FromOverride(const char* en, std::size_t len);

// Loads a UTF-8 JSON object {"English": "translation"} that overrides the compiled-in
// table. Keys not in the file keep their compiled-in translation. Missing or malformed
// files are logged and ignored, so the menu always keeps working. Relative paths are
// resolved against the OptiScaler DLL. Returns the number of entries now in effect.
std::size_t LoadOverrideFile(const char* path);

// Path of the system CJK font that will be merged into the menu atlas, or nullptr.
const char* CjkFontPath();
} // namespace MI18N
