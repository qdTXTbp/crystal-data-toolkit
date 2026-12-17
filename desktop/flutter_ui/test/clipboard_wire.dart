// Called by tests/verify_windows_clipboard.py --codec. No platform clipboard.
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import '../lib/ui/sheet_clipboard.dart';

void main(List<String> args) {
  final input = jsonDecode(File(args[0]).readAsStringSync()) as List;
  final samples = input.map((r) => List<String>.from(r as List)).toList();
  final rows = List.generate(
      100000, (i) => ['${i + 1}', ...samples[i % samples.length]]);
  final encoded = encodeSheetTsv(rows, 0, 0, rows.length - 1, 3);
  final bytes = ByteData(2 * (encoded.length + 1));
  for (var i = 0; i < encoded.length; i++) {
    bytes.setUint16(2 * i, encoded.codeUnitAt(i), Endian.little);
  }
  final output = File(args[1]);
  output.createSync(exclusive: true);
  output.writeAsBytesSync(bytes.buffer.asUint8List());
  final external = File(args[2]).readAsStringSync();
  final decoded = decodeSheetTsv(external, maxRows: rows.length, maxColumns: 4);
  if (decoded.length != rows.length) throw StateError('Wrong row count');
  for (var i = 0; i < rows.length; i++) {
    if (decoded[i].length != 4) throw StateError('Wrong column count');
    for (var j = 0; j < 4; j++) {
      if (rows[i][j] != decoded[i][j]) throw StateError('Cell mismatch at $i, $j');
    }
  }
}
