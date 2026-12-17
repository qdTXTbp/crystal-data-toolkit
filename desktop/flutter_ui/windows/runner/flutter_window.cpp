#include "flutter_window.h"

#include <optional>
#include <flutter/method_channel.h>
#include <flutter/method_result_functions.h>
#include <flutter/standard_method_codec.h>

namespace {
constexpr UINT kWorkspaceFlushed = WM_APP + 0x51;
constexpr UINT_PTR kCloseTimer = 0x4354;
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

  flutter_controller_->engine()->SetNextFrameCallback([&]() {
    this->Show();
  });

  // Flutter can complete the first frame before the "show window" callback is
  // registered. The following call ensures a frame is pending to ensure the
  // window is shown. It is a no-op if the first frame hasn't completed yet.
  flutter_controller_->ForceRedraw();

  return true;
}

void FlutterWindow::OnDestroy() {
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
  if (workspace_ && flutter_controller_ && !close_ready_) {
    if (closing_ && (message == kWorkspaceFlushed ||
                     (message == WM_TIMER && wparam == kCloseTimer))) {
      KillTimer(hwnd, kCloseTimer);
      close_ready_ = true;
      PostMessageW(hwnd, WM_CLOSE, 0, 0);
      return 0;
    }
    if (message == WM_CLOSE) {
      if (closing_) return 0;
      closing_ = true;
      // A stalled engine must not block exit or be marked clean by native code.
      if (SetTimer(hwnd, kCloseTimer, 5000, nullptr)) {
        using Value = flutter::EncodableValue;
        flutter::MethodChannel<Value> channel(
            flutter_controller_->engine()->messenger(), "crystal/workspace",
            &flutter::StandardMethodCodec::GetInstance());
        const auto resume = [hwnd]() { PostMessageW(hwnd, kWorkspaceFlushed, 0, 0); };
        channel.InvokeMethod("prepareClose", nullptr,
            std::make_unique<flutter::MethodResultFunctions<Value>>(
                [resume](const Value*) { resume(); },
                [resume](const std::string&, const std::string&, const Value*) { resume(); },
                resume));
        return 0;
      }
      close_ready_ = true;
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
