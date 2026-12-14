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
  final _controller = WebviewController();
  var _ready = false;
  String _error = '';

  @override
  void initState() {
    super.initState();
    _boot();
  }

  Future<void> _boot() async {
    try {
      final ver = await WebviewController.getWebViewVersion();
      if (ver == null) {
        setState(() => _error = '这台机器没有 WebView2 运行时。\n'
            '装一次 Edge WebView2 Runtime 就能用内嵌三维。');
        return;
      }
      await _controller.initialize();
      await _controller.setBackgroundColor(const Color(0xFF11161D));
      final url = CrystalWalkView.entryUrl(widget.exeDir);
      if (!File.fromUri(Uri.parse(url)).existsSync()) {
        setState(() => _error = '找不到 CrystalWalk 资源：\n' + url);
        return;
      }
      await _controller.loadUrl(url);
      if (mounted) setState(() => _ready = true);
    } catch (e) {
      if (mounted) setState(() => _error = '三维视图启动失败：$e');
    }
  }

  @override
  void dispose() {
    _controller.dispose();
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
    return Webview(_controller);
  }
}
