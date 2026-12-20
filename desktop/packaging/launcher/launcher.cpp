// This executable is built only for one verified workspace. Never discover a
// target by searching the current directory, PATH or previous build folders.
#include <windows.h>
#include <bcrypt.h>
#include <winver.h>
#include <array>
#include <string>
#include <string_view>
#include <vector>

namespace {
struct Pin {
    const wchar_t* name;
    const char* digest;
};
#include "launch_pins.h"

enum class Failure { path = 10, version, receipt, content, launch };

void require(bool ok, Failure error = Failure::path) {
    if (!ok) throw error;
}

std::wstring moduleDirectory() {
    std::wstring buf(32768, L'\0');
    DWORD size = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
    require(size != 0 && size < buf.size());
    buf.resize(size);
    auto pos = buf.rfind(L'\\');
    require(pos != buf.npos);
    return buf.substr(0, pos);
}

// Hold read handles until CreateProcess returns. Refuse redirects on every
// relative path component and keep the checked files from being replaced.
class Files {
    std::vector<HANDLE> handles;
public:
    Files() = default;
    Files(const Files&) = delete;
    Files& operator=(const Files&) = delete;
    ~Files() {
        for (HANDLE h : handles) CloseHandle(h);
    }

    HANDLE open(const std::wstring& root, const std::wstring& relative) {
        size_t end = 0;
        for (;;) {
            end = relative.find(L'\\', end);
            const bool dir = end != std::wstring::npos;
            const auto path = root + L"\\" + relative.substr(0, end);
            HANDLE file = CreateFileW(path.c_str(), dir ? FILE_READ_ATTRIBUTES : GENERIC_READ,
                FILE_SHARE_READ | (dir ? FILE_SHARE_WRITE : 0), nullptr, OPEN_EXISTING,
                FILE_FLAG_OPEN_REPARSE_POINT | (dir ? FILE_FLAG_BACKUP_SEMANTICS : FILE_FLAG_SEQUENTIAL_SCAN),
                nullptr);
            require(file != INVALID_HANDLE_VALUE);
            handles.push_back(file);
            BY_HANDLE_FILE_INFORMATION info{};
            require(GetFileInformationByHandle(file, &info) != 0 &&
                    !(info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) &&
                    bool(info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) == dir);
            if (!dir) {
                require(info.nNumberOfLinks == 1);
                return file;
            }
            ++end;
        }
    }
};

struct Hash {
    BCRYPT_ALG_HANDLE provider = nullptr;
    BCRYPT_HASH_HANDLE hash = nullptr;
    ~Hash() {
        if (hash) BCryptDestroyHash(hash);
        if (provider) BCryptCloseAlgorithmProvider(provider, 0);
    }

    std::string run(HANDLE file) {
        require(BCryptOpenAlgorithmProvider(&provider, BCRYPT_SHA256_ALGORITHM, nullptr, 0) >= 0 &&
                BCryptCreateHash(provider, &hash, nullptr, 0, nullptr, 0, 0) >= 0);
        std::array<UCHAR, 65536> buffer;
        for (;;) {
            DWORD count = 0;
            require(ReadFile(file, buffer.data(), static_cast<DWORD>(buffer.size()), &count, nullptr) != 0);
            if (!count) break;
            require(BCryptHashData(hash, buffer.data(), count, 0) >= 0);
        }
        std::array<UCHAR, 32> bytes{};
        require(BCryptFinishHash(hash, bytes.data(), static_cast<ULONG>(bytes.size()), 0) >= 0);
        std::string result;
        for (auto b : bytes) {
            constexpr char digits[] = "0123456789abcdef";
            result += digits[b >> 4];
            result += digits[b & 15];
        }
        return result;
    }
};

void checkManifest(HANDLE file) {
    LARGE_INTEGER len{};
    require(GetFileSizeEx(file, &len) && len.QuadPart > 0 && len.QuadPart <= 1024 * 1024, Failure::version);
    require(SetFilePointerEx(file, {}, nullptr, FILE_BEGIN) != 0);
    std::string data(static_cast<size_t>(len.QuadPart), '\0');
    DWORD count = 0;
    require(ReadFile(file, data.data(), static_cast<DWORD>(data.size()), &count, nullptr) && count == data.size());
    require(data.find('\0') == data.npos &&
            MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, data.data(), static_cast<int>(count), nullptr, 0) > 0,
            Failure::version);
    std::string_view text(data);
    if (text.substr(0, 3) == "\xEF\xBB\xBF") text.remove_prefix(3);
    bool found = false;
    while (!text.empty()) {
        const auto end = text.find_first_of("\r\n");
        const auto line = text.substr(0, end);
        if (line.substr(0, 8) == "version:") {
            auto value = line.substr(8);
            const auto start = value.find_first_not_of(" \t");
            require(!found && start != value.npos, Failure::version);
            value = value.substr(start, value.find_last_not_of(" \t") - start + 1);
            require(value == kManifestVersion, Failure::version);
            found = true;
        }
        if (end == text.npos) break;
        text.remove_prefix(end + 1);
    }
    require(found, Failure::version);
}

void checkVersion(const std::wstring& program) {
    DWORD ignored = 0;
    const DWORD size = GetFileVersionInfoSizeW(program.c_str(), &ignored);
    require(size > 0 && size <= 1024 * 1024, Failure::version);
    std::vector<BYTE> bytes(size);
    void* value = nullptr;
    UINT length = 0;
    require(GetFileVersionInfoW(program.c_str(), 0, size, bytes.data()) &&
            VerQueryValueW(bytes.data(), L"\\", &value, &length) &&
            length >= sizeof(VS_FIXEDFILEINFO), Failure::version);
    const auto* info = static_cast<VS_FIXEDFILEINFO*>(value);
    require(info->dwSignature == VS_FFI_SIGNATURE &&
            info->dwFileVersionMS == kHigh && info->dwFileVersionLS == kLow, Failure::version);
}

void printTarget(const std::wstring& program) {
    const HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    if (out == nullptr || out == INVALID_HANDLE_VALUE) return;
    const auto line = program + L"\r\n";
    const int length = static_cast<int>(line.size());
    const int size = WideCharToMultiByte(CP_UTF8, 0, line.data(), length, nullptr, 0, nullptr, nullptr);
    std::string buffer(static_cast<size_t>(size), '\0');
    WideCharToMultiByte(CP_UTF8, 0, line.data(), length, buffer.data(), size, nullptr, nullptr);
    DWORD written = 0;
    WriteFile(out, buffer.data(), static_cast<DWORD>(size), &written, nullptr);
}

void run(bool checkOnly) {
    const auto root = moduleDirectory();
    Files files;
    checkManifest(files.open(root, L"desktop\\flutter_ui\\pubspec.yaml"));
    require(Hash{}.run(files.open(root, kReceipt)) == kReceiptHash, Failure::receipt);
    for (const auto& pin : kFiles) {
        HANDLE file = files.open(root, std::wstring(kFolder) + L"\\" + pin.name);
        require(Hash{}.run(file) == pin.digest, Failure::content);
        if (std::wstring_view(pin.name) == kPackedManifest) checkManifest(file);
    }
    const auto folder = root + L"\\" + kFolder;
    const auto program = folder + L"\\" + kProgram;
    checkVersion(program);
    if (checkOnly) {
        printTarget(program);
        return;
    }
    STARTUPINFOW parent{}, startup{};
    GetStartupInfoW(&parent);
    startup.cb = sizeof(startup);
    startup.lpDesktop = parent.lpDesktop;
    PROCESS_INFORMATION process{};
    std::wstring command = L"\"" + program + L"\"";
    require(CreateProcessW(program.c_str(), command.data(), nullptr, nullptr, FALSE, 0,
                           nullptr, folder.c_str(), &startup, &process) != 0, Failure::launch);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
}

void explain(Failure reason) {
    const bool zh = PRIMARYLANGID(GetUserDefaultUILanguage()) == LANG_CHINESE;
    const wchar_t* detail;
    switch (reason) {
    case Failure::path:
        detail = zh ? L"找不到完整的工作台文件，或文件路径已重定向。" :
                      L"Workspace files are missing, inaccessible or redirected.";
        break;
    case Failure::version:
        detail = zh ? L"源码、启动器和工作台的版本不一致。" :
                      L"The source, launcher and workspace versions do not match.";
        break;
    case Failure::launch:
        detail = zh ? L"Windows 无法打开已核验的工作台。" :
                      L"Windows could not open the verified workspace.";
        break;
    default:
        detail = zh ? L"工作台文件或核验记录发生了变化。" :
                      L"The workspace files or verification record have changed.";
    }
    std::wstring message(detail);
    message += zh ? L"\n\n请保留 Start.exe 所在目录的完整结构，重新核验当前版本。绿色版请解压后直接运行“晶体数据处理工具.exe”。" :
                    L"\n\nKeep Start.exe in the complete workspace and verify this version again. For a portable copy, extract the ZIP and open the application inside.";
    MessageBoxW(nullptr, message.c_str(), zh ? L"晶体数据处理工具" : L"Crystal Data Toolkit",
                MB_ICONERROR | MB_OK);
}
}  // namespace

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR args, int) {
    const std::wstring_view option(args);
    const bool checkOnly = option == L"--check-only" || option == L"-CheckOnly";
    if (!checkOnly && !option.empty()) return 2;
    Failure reason;
    try {
        run(checkOnly);
        return 0;
    } catch (Failure failure) {
        reason = failure;
    } catch (...) {
        reason = Failure::path;
    }
    if (!checkOnly) explain(reason);
    return static_cast<int>(reason);
}
