import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:webview_windows/webview_windows.dart';

/// 内嵌 CrystalWalk（WebGL 三维）——不跳浏览器。
///
/// 用的是 webview_windows（Edge WebView2）。资源随应用分发在
/// `<exe 目录>/assets/crystalwalk/index.html`，所以离线可用。
///
/// 取不到 WebView2 运行时的机器上会给出明确提示，而不是白屏。
class CrystalWalkView extends StatefulWidget {
  const CrystalWalkView({super.key, required this.exeDir});

  final String exeDir;

  /// 资源入口；单独抽出来便于测试路径拼接。
  static String entryUrl(String exeDir) {
    final p = '$exeDir/assets/crystalwalk/index.html';
    return Uri.file(p).toString();
  }

  @override
  State<CrystalWalkView> createState() => _CrystalWalkViewState();
}

class _CrystalWalkViewState extends State<CrystalWalkView> {
  WebviewController? _controller;
  StreamSubscription<WebErrorStatus>? _errors;
  var _ready = false;
  String _error = '';

  @override
  void initState() {
    super.initState();
    _boot();
  }

  bool hasOfflineHeader(File page) {
    if (!page.existsSync()) return false;
    final file = page.openSync();
    try {
      // Reject an old installation mixed with pre-offline assets.
      final head = String.fromCharCodes(file.readSync(1024));
      return head.contains('http-equiv="Content-Security-Policy"') &&
          head.contains("default-src 'none'") &&
          head.contains("connect-src 'self'") &&
          head.contains("form-action 'none'");
    } finally {
      file.closeSync();
    }
  }

  Future<void> _boot() async {
    try {
      final ver = await WebviewController.getWebViewVersion();
      if (!mounted) return;
      if (ver == null || ver.trim().isEmpty) {
        setState(
            () => _error = '本机缺少 WebView2 Runtime。\n可先用样品中的「晶胞视角」离线查看 CIF。');
        return;
      }
      final url = CrystalWalkView.entryUrl(widget.exeDir);
      final page = File.fromUri(Uri.parse(url));
      if (!hasOfflineHeader(page)) {
        setState(() => _error = 'CrystalWalk 离线资源缺失或版本不一致，请检查程序目录。');
        return;
      }
      // The plugin cannot be disposed before initialize() has succeeded.
      final controller = WebviewController();
      await controller.initialize();
      if (!mounted) {
        await controller.dispose();
        return;
      }
      _controller = controller;
      _errors = controller.onLoadError.listen((_) {
        if (mounted) setState(() => _error = '无法加载 CrystalWalk 离线页面，请检查程序目录。');
      });
      await controller.setPopupWindowPolicy(WebviewPopupWindowPolicy.deny);
      if (!mounted) return;
      await controller.setBackgroundColor(const Color(0xFF11161D));
      if (!mounted) return;
      await controller.loadUrl(url);
      if (mounted) setState(() => _ready = true);
    } catch (e) {
      if (mounted) setState(() => _error = '三维视图启动失败：$e');
    }
  }

  @override
  void dispose() {
    _errors?.cancel();
    _controller?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_error.isNotEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: SelectableText(
            _error,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 12.5, height: 1.8),
          ),
        ),
      );
    }
    if (!_ready) {
      return const Center(child: CircularProgressIndicator(strokeWidth: 2));
    }
    return Webview(_controller!,
        permissionRequested: (_, __, ___) => WebviewPermissionDecision.deny);
  }
}
