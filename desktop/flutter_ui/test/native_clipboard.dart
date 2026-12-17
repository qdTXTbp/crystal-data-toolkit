// Windows Release integration driver only. Never write to an interactive station.
import 'dart:convert';
import 'dart:ffi';
import 'dart:io';

import 'package:crystal_ui/ui/sheet_clipboard.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

bool isolated(String expected) {
  if (!Platform.isWindows ||
      !RegExp(r'^CDTClip-[0-9a-f]{32}$').hasMatch(expected)) {
    return false;
  }
  final user = DynamicLibrary.open('user32.dll');
  final kernel = DynamicLibrary.open('kernel32.dll');
  final station =
      user.lookupFunction<Pointer<Void> Function(), Pointer<Void> Function()>(
          'GetProcessWindowStation')();
  final info = user.lookupFunction<
      Int32 Function(
          Pointer<Void>, Int32, Pointer<Void>, Uint32, Pointer<Uint32>),
      int Function(Pointer<Void>, int, Pointer<Void>, int,
          Pointer<Uint32>)>('GetUserObjectInformationW');
  final alloc = kernel.lookupFunction<Pointer<Void> Function(Uint32, IntPtr),
      Pointer<Void> Function(int, int)>('LocalAlloc');
  final free = kernel.lookupFunction<Pointer<Void> Function(Pointer<Void>),
      Pointer<Void> Function(Pointer<Void>)>('LocalFree');
  final memory = alloc(0x40, 516);
  if (memory == nullptr) return false;
  try {
    final used = memory.cast<Uint32>() + 128;
    // UOI_FLAGS, USEROBJECTFLAGS.dwFlags, WSF_VISIBLE
    if (station == nullptr ||
        info(station, 1, memory, 12, used) == 0 ||
        used.value != 12 ||
        memory.cast<Uint32>()[2] & 1 != 0) {
      return false;
    }
    if (info(station, 2, memory, 512, used) == 0 ||
        used.value != 2 * (expected.length + 1)) {
      return false;
    }
    return String.fromCharCodes(
            memory.cast<Uint16>().asTypedList(expected.length)) ==
        expected;
  } finally {
    free(memory);
  }
}

Future<void> main() async {
  final env = Platform.environment;
  final name = env['CDT_CLIP_STATION'] ?? '';
  if (!isolated(name)) exit(40);
  WidgetsFlutterBinding.ensureInitialized();
  final source =
      jsonDecode(File(env['CDT_CLIP_ROWS']!).readAsStringSync()) as List;
  final sample = source.map((row) => List<String>.from(row as List)).toList();
  final rows = List.generate(100000, (i) => ['${i + 1}', ...sample[i % 8]]);
  final block = encodeSheetTsv(rows, 0, 0, rows.length - 1, 3);
  if (!isolated(name)) exit(41);
  try {
    await Clipboard.setData(ClipboardData(text: block));
    final reply = (await Clipboard.getData(Clipboard.kTextPlain))?.text;
    if (reply != block) exit(42);
    final decoded = decodeSheetTsv(reply!, maxRows: rows.length, maxColumns: 4);
    if (decoded.length != rows.length) exit(43);
    for (var i = 0; i < rows.length; i++) {
      if (decoded[i].length != 4) exit(44);
      for (var j = 0; j < 4; j++) {
        if (decoded[i][j] != rows[i][j]) exit(45);
      }
    }
  } catch (_) {
    exit(46);
  }
  exit(0);
}
