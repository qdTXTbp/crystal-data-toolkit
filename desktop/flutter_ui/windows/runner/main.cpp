#include <flutter/dart_project.h>
#include <flutter/flutter_view_controller.h>
#include <windows.h>

#include "flutter_window.h"
#include "utils.h"

int APIENTRY wWinMain(_In_ HINSTANCE instance, _In_opt_ HINSTANCE prev,
                      _In_ wchar_t *command_line, _In_ int show_command) {
  auto command_line_arguments = GetCommandLineArguments();
  const bool panel = !command_line_arguments.empty() &&
                     command_line_arguments.front() == "--crystal-panel-v1";
  const bool editor = !command_line_arguments.empty() &&
                      command_line_arguments.front() == "--research-window-v1";
  std::wstring title = panel ? L"\u7ED3\u6784\u5BF9\u7167" :
      L"\u6676\u4F53\u6570\u636E\u5904\u7406\u5DE5\u5177";
  if (panel && command_line_arguments.size() == 2 &&
      command_line_arguments[1].size() == 1 &&
      command_line_arguments[1][0] >= '1' && command_line_arguments[1][0] <= '6') {
    title += L" ";
    title += static_cast<wchar_t>(command_line_arguments[1][0]);
  }
  // Panel viewers use inherited anonymous pipes. Attaching to a console
  // would replace the private stdin/stdout handles on Windows.
  if (!panel && !editor && !::AttachConsole(ATTACH_PARENT_PROCESS) && ::IsDebuggerPresent()) {
    CreateAndAttachConsole();
  }
  ::CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
  flutter::DartProject project(L"data");

  project.set_dart_entrypoint_arguments(std::move(command_line_arguments));

  FlutterWindow window(project, !panel);
  Win32Window::Point origin(10, 10);
  Win32Window::Size size(panel ? 760 : editor ? 1120 : 1280, panel ? 680 : editor ? 700 : 760);
  if (!window.Create(title, origin, size)) {
    return EXIT_FAILURE;
  }
  window.SetQuitOnClose(true);

  ::MSG msg;
  while (::GetMessage(&msg, nullptr, 0, 0)) {
    ::TranslateMessage(&msg);
    ::DispatchMessage(&msg);
  }

  ::CoUninitialize();
  return EXIT_SUCCESS;
}
