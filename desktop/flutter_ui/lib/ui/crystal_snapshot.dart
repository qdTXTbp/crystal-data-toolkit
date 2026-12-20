import 'dart:io';
import 'dart:ui' as ui;
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import '../api.dart';

/// Freeze the actual canvas before showing a native save dialog. The active
/// CIF can change in the workspace without changing this window's image.
Future<String> saveCrystalSnapshot(GlobalKey canvas) async {
  final view = canvas.currentContext?.findRenderObject();
  if (view is! RenderRepaintBoundary || !view.hasSize || view.size.isEmpty) {
    throw const FormatException('请等待三维结构显示完成。');
  }
  final ratio = 2400 / view.size.longestSide;
  final image = await view.toImage(pixelRatio: ratio);
  late final Uint8List bytes;
  try {
    final output = await image.toByteData(format: ui.ImageByteFormat.png);
    if (output == null) throw const FormatException('当前视角无法生成 PNG。');
    bytes =
        output.buffer.asUint8List(output.offsetInBytes, output.lengthInBytes);
  } finally {
    image.dispose();
  }
  final selected = await const MethodChannel('crystal/workspace')
      .invokeMethod<String>('saveView');
  if (selected == null || selected.isEmpty) throw const ExportCancelled();
  final file = File(
      selected.toLowerCase().endsWith('.png') ? selected : '$selected.png');
  // The native picker may return an existing name. Never truncate an original.
  try {
    await file.create(exclusive: true);
  } on FileSystemException {
    throw const FormatException('无法新建文件，请选择可写目录和未使用的名称。');
  }
  try {
    await file.writeAsBytes(bytes, flush: true);
  } catch (_) {
    try {
      await file.delete();
    } on FileSystemException {/* Report original failure. */}
    rethrow;
  }
  return file.path;
}
