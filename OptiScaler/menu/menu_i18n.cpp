// System font fallback for the translated menu.
//
// The bundled Hack font has no CJK glyphs and shipping a CJK face would add megabytes, so
// the menu borrows one from the Windows font directory. Nothing is written to disk; the
// file is only read by the font atlas.
#include "pch.h"
#include "menu_i18n.h"

#include <array>
#include <atomic>
#include <exception>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>

#include <json.hpp>

#include <Util.h>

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
// Entries read from an optional locale file, looked up before the compiled-in table.
// std::unordered_map keeps the std::string values stable, so the const char* Tr() hands
// to ImGui stays valid for the rest of the run.
struct OverrideTable
{
    std::mutex lock;
    std::atomic<bool> loaded { false };
    std::unordered_map<std::string, std::string> entries;
};

OverrideTable& Overrides()
{
    static OverrideTable table;
    return table;
}
} // namespace

const char* FromOverride(const char* en, std::size_t len)
{
    OverrideTable& table = Overrides();
    // (@loaded) is set before rendering starts, so readers take no lock: the map is only
    // rebuilt by LoadOverrideFile() during init, never while a frame is being drawn.
    if (!table.loaded.load(std::memory_order_acquire))
        return nullptr;
    const auto it = table.entries.find(std::string { en, len });
    return it != table.entries.end() ? it->second.c_str() : nullptr;
}

std::size_t LoadOverrideFile(const char* path)
{
    OverrideTable& table = Overrides();
    std::lock_guard<std::mutex> guard(table.lock);

    table.loaded.store(false, std::memory_order_release);
    table.entries.clear();

    // No ini override: use the shipped file next to the DLL when there is one. Still
    // embedded-table only when it is absent, so a bare install keeps working.
    const bool explicitPath = path != nullptr && *path != '\0';
    std::filesystem::path file { explicitPath ? path : "locale/zh_CN.json" };
    if (file.is_relative())
        file = Util::DllPath().parent_path() / file;

    std::ifstream stream(file, std::ios::binary);
    if (!stream)
    {
        if (explicitPath)
            LOG_WARN("Menu localization: locale file not found: {}", file.string());
        else
            LOG_DEBUG("Menu localization: no locale file at {}, using the compiled-in table", file.string());
        return 0;
    }

    try
    {
        nlohmann::json document;
        stream >> document;
        if (!document.is_object())
        {
            LOG_WARN("Menu localization: {} is not a JSON object", file.string());
            return 0;
        }

        for (const auto& [key, value] : document.items())
        {
            if (key.empty() || !value.is_string())
                continue;
            table.entries.insert_or_assign(key, value.get<std::string>());
        }
    }
    catch (const std::exception& error)
    {
        table.entries.clear();
        LOG_WARN("Menu localization: failed to read {}: {}", file.string(), error.what());
        return 0;
    }

    table.loaded.store(true, std::memory_order_release);
    LOG_INFO("Menu localization: {} overrides {} entries from {}", table.entries.size(), EntryCount(), file.string());
    return table.entries.size();
}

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
