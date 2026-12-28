import 'dart:ffi';
import 'dart:io';
import 'dart:isolate';
import 'dart:math' as math;
import 'dart:ui' as ui;
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import '../api.dart';
import 'mol3d.dart';

/// The recovery control is UI, not part of a scientific image.
class NoAtomsInView implements Exception {
  const NoAtomsInView();

  String message(bool english) => english
      ? 'Reset or pan until atoms are visible, then save the view.'
      : '请先复位或平移，使原子回到画面内。';
}

/// Freeze the actual canvas before showing a native save dialog. The active
/// CIF can change in the workspace without changing this window's image.
Future<String> saveCrystalSnapshot(GlobalKey canvas, {
  ({StructGeometry model, Camera3 camera, StructStyle style})? scene,
}) async {
  final view = canvas.currentContext?.findRenderObject();
  if (view is! RenderRepaintBoundary || !view.hasSize || view.size.isEmpty) {
    throw const FormatException('请等待三维结构显示完成。');
  }
  if (scene != null) {
    final frame = Projection3(
        scene.model, scene.camera, view.size.width, view.size.height,
        radiusScale: scene.style.radiusScale);
    final atoms = frame.atoms(scene.model, scene.style.radiusScale,
        images: scene.style == StructStyle.polyhedra);
    if (!atoms.any((atom) => atom.intersects(view.size))) {
      throw const NoAtomsInView();
    }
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
  return chooseCrystalSnapshotDestination(bytes);
}

/// Keep the system picker in every path, including the native race tests.
/// Test probes run in the writer isolate while the new file is locked.
@visibleForTesting
Future<String> chooseCrystalSnapshotDestination(Uint8List bytes,
    {void Function(String)? afterFirstWrite}) async {
  final selected = await const MethodChannel('crystal/workspace')
      .invokeMethod<String>('saveView');
  if (selected == null || selected.isEmpty) throw const ExportCancelled();
  final path =
      selected.toLowerCase().endsWith('.png') ? selected : '$selected.png';
  final payload = TransferableTypedData.fromList([bytes]);
  await Isolate.run(() => _writeSnapshot(
      path, payload.materialize().asUint8List(), afterFirstWrite));
  return path;
}

// Write and flush only through the handle returned by CREATE_NEW. No check
// followed by a path-based reopen or delete, even when writing fails.
// https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-createfilew
// https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle
void _writeSnapshot(
    String path, Uint8List bytes, void Function(String)? afterFirstWrite) {
  const cannotCreate = FormatException('无法新建文件，请选择可写目录和未使用的名称。');
  const cannotWrite = FormatException('未能写入完整图片，请检查可用空间和目录权限后重试。');
  if (!Platform.isWindows) throw UnsupportedError('此导出功能仅适用于 Windows。');
  if (path.contains('\x00') || bytes.isEmpty) throw cannotCreate;
  var name = File(path).absolute.path.replaceAll('/', '\\');
  // Save a regular PNG, never an alternate stream or a DOS device.
  if (name.startsWith('\\\\.\\') ||
      name.startsWith('\\\\?\\') ||
      name.contains(':', 2) ||
      RegExp(r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *\.', caseSensitive: false)
          .hasMatch(name.split('\\').last)) {
    throw cannotCreate;
  }
  if (name.length >= 260) {
    name = name.startsWith('\\\\')
        ? '\\\\?\\UNC\\' + name.substring(2)
        : '\\\\?\\' + name;
  }
  const capacity = 64 * 1024;
  if ((name.length + 1) * 2 > capacity) throw cannotCreate;

  final kernel = DynamicLibrary.open('kernel32.dll');
  final alloc = kernel.lookupFunction<Pointer<Uint8> Function(Uint32, UintPtr),
      Pointer<Uint8> Function(int, int)>('LocalAlloc');
  final free = kernel.lookupFunction<Pointer<Uint8> Function(Pointer<Uint8>),
      Pointer<Uint8> Function(Pointer<Uint8>)>('LocalFree');
  final create = kernel.lookupFunction<
      IntPtr Function(Pointer<Uint16>, Uint32, Uint32, Pointer<Void>, Uint32,
          Uint32, IntPtr),
      int Function(Pointer<Uint16>, int, int, Pointer<Void>, int, int,
          int)>('CreateFileW');
  final write = kernel.lookupFunction<
      Int32 Function(
          IntPtr, Pointer<Uint8>, Uint32, Pointer<Uint32>, Pointer<Void>),
      int Function(int, Pointer<Uint8>, int, Pointer<Uint32>,
          Pointer<Void>)>('WriteFile');
  final flush =
      kernel.lookupFunction<Int32 Function(IntPtr), int Function(int)>(
          'FlushFileBuffers');
  final setInfo = kernel.lookupFunction<
      Int32 Function(IntPtr, Int32, Pointer<Uint8>, Uint32),
      int Function(
          int, int, Pointer<Uint8>, int)>('SetFileInformationByHandle');
  final close = kernel
      .lookupFunction<Int32 Function(IntPtr), int Function(int)>('CloseHandle');

  // The path and synchronous write buffer can share the same allocation.
  final memory = alloc(0, capacity + sizeOf<Uint32>());
  if (memory == nullptr) throw cannotCreate;
  try {
    final wide = memory.cast<Uint16>();
    wide.asTypedList(name.length).setAll(0, name.codeUnits);
    wide[name.length] = 0;
    const genericWrite = 0x40000000, deleteAccess = 0x10000;
    const createNew = 1, normal = 0x80, noSharing = 0;
    final handle = create(wide, genericWrite | deleteAccess, noSharing, nullptr,
        createNew, normal, 0);
    if (handle == -1) throw cannotCreate;
    try {
      final block = memory.asTypedList(capacity);
      final count = (memory + capacity).cast<Uint32>();
      for (var offset = 0; offset < bytes.length;) {
        final length = math.min(capacity, bytes.length - offset);
        block.setRange(0, length, bytes, offset);
        if (write(handle, memory, length, count, nullptr) == 0 ||
            count.value != length) {
          throw cannotWrite;
        }
        if (offset == 0) afterFirstWrite?.call(path);
        offset += length;
      }
      if (flush(handle) == 0) throw cannotWrite;
    } catch (_) {
      // FILE_DISPOSITION_INFO consists of a single BOOLEAN. Mark only
      // this handle's new file for deletion when the handle is closed.
      const fileDispositionInfo = 4;
      memory.value = 1;
      if (setInfo(handle, fileDispositionInfo, memory, 1) == 0) {
        throw const FormatException('写入失败，未能清除不完整的图片。请检查保存位置。');
      }
      rethrow;
    } finally {
      if (close(handle) == 0) throw cannotWrite;
    }
  } finally {
    free(memory);
  }
}
