#pragma once
#include <windows.h>
#include <flutter/binary_messenger.h>
#include <memory>

class RruffBrowser;
std::shared_ptr<RruffBrowser> RegisterRruffBrowser(
    flutter::BinaryMessenger* messenger, HWND parent, bool public_api=false);
