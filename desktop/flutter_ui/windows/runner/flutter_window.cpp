#include "flutter_window.h"
#include "rruff_browser.h"
#include "utils.h"

#include <algorithm>
#include <commdlg.h>
#include <shellapi.h>
#include <string>
#include <optional>
#include <flutter/method_channel.h>
#include <flutter/method_result_functions.h>
#include <flutter/standard_method_codec.h>

namespace {
constexpr UINT kWorkspaceFlushed = WM_APP + 0x51;
void KeepVisible(HWND hwnd) {
  if (IsIconic(hwnd)) return;
  RECT rect{};
  GetWindowRect(hwnd, &rect);
  MONITORINFO monitor{};
  monitor.cbSize = sizeof(monitor);
  if (!GetMonitorInfoW(MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), &monitor)) return;
  const RECT& work = monitor.rcWork;
  const int width = (std::min)(rect.right - rect.left, work.right - work.left);
  const int height = (std::min)(rect.bottom - rect.top, work.bottom - work.top);
  const int x = (std::max)(work.left, (std::min)(rect.left, work.right - width));
  const int y = (std::max)(work.top, (std::min)(rect.top, work.bottom - height));
  if (!IsZoomed(hwnd) && (x != rect.left || y != rect.top ||
      width != rect.right - rect.left || height != rect.bottom - rect.top)) {
    SetWindowPos(hwnd, nullptr, x, y, width, height, SWP_NOACTIVATE | SWP_NOZORDER);
  }
}
}  // namespace

#include "flutter/generated_plugin_registrant.h"

FlutterWindow::FlutterWindow(const flutter::DartProject& project, bool workspace)
    : project_(project), workspace_(workspace) {}

FlutterWindow::~FlutterWindow() {}

bool FlutterWindow::OnCreate() {
  if (!Win32Window::OnCreate()) {
    return false;
  }

  RECT frame = GetClientArea();

  // The size here must match the window dimensions to avoid unnecessary surface
  // creation / destruction in the startup path.
  flutter_controller_ = std::make_unique<flutter::FlutterViewController>(
      frame.right - frame.left, frame.bottom - frame.top, project_);
  // Ensure that basic setup of the controller was successful.
  if (!flutter_controller_->engine() || !flutter_controller_->view()) {
    return false;
  }
  RegisterPlugins(flutter_controller_->engine());
  SetChildContent(flutter_controller_->view()->GetNativeWindow());
  if (workspace_) {
    rruff_ = RegisterRruffBrowser(flutter_controller_->engine()->messenger(),
                                 flutter_controller_->view()->GetNativeWindow());
    reference_access_ = RegisterRruffBrowser(flutter_controller_->engine()->messenger(),
                                            flutter_controller_->view()->GetNativeWindow(),true);
  }
  if (workspace_) DragAcceptFiles(GetHandle(), TRUE);
  using Value = flutter::EncodableValue;
  flutter::MethodChannel<Value> workspace(
      flutter_controller_->engine()->messenger(), "crystal/workspace",
      &flutter::StandardMethodCodec::GetInstance());
  workspace.SetMethodCallHandler([this](const flutter::MethodCall<Value>& call,
      std::unique_ptr<flutter::MethodResult<Value>> result) {
    HWND hwnd = GetHandle();
    if (call.method_name() == "focus") {
      if (IsIconic(hwnd)) ShowWindow(hwnd, SW_RESTORE);
      KeepVisible(hwnd);
      if (!SetForegroundWindow(hwnd)) FlashWindow(hwnd, TRUE);
    } else if (call.method_name() == "saveView") {
      wchar_t name[32768] = L"\u6676\u4F53_\u5F53\u524D\u89C6\u89D2.png";
      OPENFILENAMEW picker{};
      picker.lStructSize = sizeof(picker);
      picker.hwndOwner = hwnd;
      picker.lpstrFile = name;
      picker.nMaxFile = static_cast<DWORD>(std::size(name));
      picker.lpstrFilter = L"PNG (*.png)\0*.png\0\0";
      picker.lpstrDefExt = L"png";
      picker.Flags = OFN_NOCHANGEDIR | OFN_PATHMUSTEXIST | OFN_EXPLORER | OFN_NOREADONLYRETURN;
      if (GetSaveFileNameW(&picker)) {
        result->Success(Value(Utf8FromUtf16(name)));
      } else if (CommDlgExtendedError()) {
        result->Error("dialog", "Could not choose a PNG destination.");
      } else {
        result->Success();
      }
      return;
    } else if (call.method_name() == "title" && call.arguments()) {
      if (const auto* text = std::get_if<std::string>(call.arguments())) {
        const int n = MultiByteToWideChar(CP_UTF8, 0, text->c_str(), -1, nullptr, 0);
        if (n > 0) {
          std::wstring title(n, L'\0');
          MultiByteToWideChar(CP_UTF8, 0, text->c_str(), -1, &title[0], n);
          SetWindowTextW(hwnd, title.c_str());
        }
      }
    } else {
      result->NotImplemented();
      return;
    }
    result->Success();
  });

  flutter_controller_->engine()->SetNextFrameCallback([&]() {
    KeepVisible(GetHandle());
    this->Show();
  });

  // Flutter can complete the first frame before the "show window" callback is
  // registered. The following call ensures a frame is pending to ensure the
  // window is shown. It is a no-op if the first frame hasn't completed yet.
  flutter_controller_->ForceRedraw();

  return true;
}

void FlutterWindow::OnDestroy() {
  rruff_.reset();
  reference_access_.reset();
  if (flutter_controller_) {
    flutter_controller_ = nullptr;
  }

  Win32Window::OnDestroy();
}

LRESULT
FlutterWindow::MessageHandler(HWND hwnd, UINT const message,
                              WPARAM const wparam,
                              LPARAM const lparam) noexcept {
  // Some Windows hosts destroy the top-level HWND without delivering
  // AppLifecycleListener.onExitRequested. Drain the workspace first. Never
  // destroy an engine from inside its own reply callback.
  if (message == WM_DISPLAYCHANGE) KeepVisible(hwnd);
  if (message == WM_DROPFILES) {
    const auto drop = reinterpret_cast<HDROP>(wparam);
    if (workspace_ && flutter_controller_ && !closing_ && !close_ready_) {
      // Do not read any content or open dropped files in the Windows runner.
      // The Flutter intake dialog confirms technique, units and destination.
      const UINT count = DragQueryFileW(drop, 0xFFFFFFFF, nullptr, 0);
      flutter::EncodableList paths;
      if (count <= 500) {
        paths.reserve(count);
        for (UINT i = 0; i < count; ++i) {
          const UINT n = DragQueryFileW(drop, i, nullptr, 0);
          if (n == 0 || n > 32766) break;
          std::wstring path(static_cast<size_t>(n) + 1, L'\0');
          if (DragQueryFileW(drop, i, path.data(), n + 1) != n) break;
          const auto value = Utf8FromUtf16(path.c_str());
          if (value.empty()) break;
          paths.emplace_back(value);
        }
      }
      using Value = flutter::EncodableValue;
      flutter::MethodChannel<Value> channel(
          flutter_controller_->engine()->messenger(), "crystal/workspace",
          &flutter::StandardMethodCodec::GetInstance());
      flutter::EncodableMap packet;
      packet[Value("count")] = Value(static_cast<int64_t>(count));
      packet[Value("paths")] = Value(std::move(paths));
      channel.InvokeMethod("dropFiles", std::make_unique<Value>(std::move(packet)));
    }
    DragFinish(drop);
    return 0;
  }
  if (workspace_ && flutter_controller_ && !close_ready_) {
    if (closing_ && message == kWorkspaceFlushed) {
      closing_ = false;
      close_ready_ = wparam != 0;
      if (close_ready_) PostMessageW(hwnd, WM_CLOSE, 0, 0);
      return 0;
    }
    if (message == WM_CLOSE) {
      if (closing_) return 0;
      closing_ = true;
      using Value = flutter::EncodableValue;
      flutter::MethodChannel<Value> channel(
          flutter_controller_->engine()->messenger(), "crystal/workspace",
          &flutter::StandardMethodCodec::GetInstance());
      // No timer while a researcher is choosing whether to keep a draft.
      const auto resume = [hwnd](bool allow) {
        PostMessageW(hwnd, kWorkspaceFlushed, allow ? 1 : 0, 0);
      };
      channel.InvokeMethod("prepareClose", nullptr,
          std::make_unique<flutter::MethodResultFunctions<Value>>(
              [resume](const Value* value) {
                const auto* ok = value ? std::get_if<bool>(value) : nullptr;
                resume(ok && *ok);
              },
              [resume](const std::string&, const std::string&, const Value*) { resume(false); },
              [resume]() { resume(true); }));
      return 0;
    }
  }
  // Give Flutter, including plugins, an opportunity to handle window messages.
  if (flutter_controller_) {
    std::optional<LRESULT> result =
        flutter_controller_->HandleTopLevelWindowProc(hwnd, message, wparam,
                                                      lparam);
    if (result) {
      return *result;
    }
  }

  switch (message) {
    case WM_FONTCHANGE:
      flutter_controller_->engine()->ReloadSystemFonts();
      break;
  }

  return Win32Window::MessageHandler(hwnd, message, wparam, lparam);
}
