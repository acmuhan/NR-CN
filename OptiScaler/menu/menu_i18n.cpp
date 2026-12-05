// System font fallback for the translated menu.
//
// The bundled Hack font has no CJK glyphs and shipping a CJK face would add megabytes, so
// the menu borrows one from the Windows font directory. Nothing is written to disk; the
// file is only read by the font atlas.
#include "pch.h"
#include "menu_i18n.h"

#include <array>
#include <string>

#include <Windows.h>

namespace MI18N
{
namespace
{
// Ordered by preference: Microsoft YaHei ships with every Windows 10/11 install.
constexpr const wchar_t* kCandidates[] = {
    L"msyh.ttc",   // Microsoft YaHei
    L"msyhbd.ttc", // Microsoft YaHei Bold
    L"Deng.ttf",   // DengXian
    L"simhei.ttf", // SimHei
    L"simsun.ttc", // SimSun
};

const std::wstring& ResolveFont()
{
    static const std::wstring resolved = []
    {
        wchar_t windowsDir[MAX_PATH] {};
        const UINT length = GetWindowsDirectoryW(windowsDir, MAX_PATH);
        if (length == 0 || length >= MAX_PATH)
            return std::wstring {};

        const std::wstring directory { windowsDir, length };
        for (const wchar_t* candidate : kCandidates)
        {
            const std::wstring path = directory + L"\\Fonts\\" + candidate;
            const DWORD attributes = GetFileAttributesW(path.c_str());
            if (attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY) == 0)
                return path;
        }
        return std::wstring {};
    }();
    return resolved;
}

// The atlas keeps the pointer, so hand it a buffer with static storage duration.
const std::array<char, MAX_PATH>& Narrow()
{
    static const std::array<char, MAX_PATH> narrow = []
    {
        std::array<char, MAX_PATH> buffer {};
        const std::wstring& path = ResolveFont();
        if (!path.empty())
            WideCharToMultiByte(CP_UTF8, 0, path.c_str(), -1, buffer.data(), (int) buffer.size(), nullptr, nullptr);
        return buffer;
    }();
    return narrow;
}
} // namespace

const char* TrList(const char* items)
{
    if (items == nullptr)
        return items;

    static thread_local std::string buffer;
    buffer.clear();

    const char* cursor = items;
    while (*cursor != '\0')
    {
        const char* end = cursor;
        while (*end != '\0')
            ++end;
        buffer.append(Tr(cursor, (std::size_t) (end - cursor)));
        buffer.push_back('\0');
        cursor = end + 1;
    }
    buffer.push_back('\0');
    return buffer.c_str();
}

const char* TrList(const char* const* items, int count)
{
    if (items == nullptr || count <= 0)
        return "";

    static thread_local std::string buffer;
    buffer.clear();
    for (int i = 0; i < count; ++i)
    {
        if (items[i] != nullptr)
            buffer.append(Tr(items[i]));
        buffer.push_back('\0');
    }
    buffer.push_back('\0');
    return buffer.c_str();
}

const char* CjkFontPath()
{
    const auto& narrow = Narrow();
    return narrow[0] != '\0' ? narrow.data() : nullptr;
}
} // namespace MI18N
