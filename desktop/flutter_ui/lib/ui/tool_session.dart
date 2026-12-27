import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'mol3d.dart';

const toolArgument = '--research-window-v1';
const _prefix = 'RESEARCH1 ';
const toolNames = {
  'crystal': '三维测量',
  'fit': '分峰拟合',
  'micro': '显微测量',
  'xrd': '多相 XRD',
  'quant': '光谱定量',
  'pls': 'PLS1 定量',
  'publication': '出版排版',
  'panels': '多子图排版',
};
List<int> toolFrame(Map message) =>
    utf8.encode('$_prefix' + jsonEncode(message) + '\n');
Stream<Map<String, dynamic>> toolPackets(Stream<List<int>> input) async* {
  await for (final line in input
      .cast<List<int>>()
      .transform(const Utf8Decoder(allowMalformed: true))
      .transform(const LineSplitter())) {
    if (!line.startsWith(_prefix)) continue;
    final data = jsonDecode(line.substring(_prefix.length));
    if (data is! Map<String, dynamic> || data['type'] is! String)
      throw const FormatException('无效的工具消息');
    yield data;
  }
}

@immutable
class ToolWindowKey {
  const ToolWindowKey(this.tool, this.project, this.asset, this.version);
  final String tool, project, asset, version;
  String get identity => jsonEncode([tool, project, asset, version]);
  @override
  bool operator ==(Object other) =>
      other is ToolWindowKey && identity == other.identity;
  @override
  int get hashCode => identity.hashCode;

  // Index only. The full tuple inside the file is always checked before use.
  String get filename {
    int a = 0x811c9dc5, b = 5381;
    for (final byte in utf8.encode(identity)) {
      a = ((a ^ byte) * 16777619) & 0xffffffff;
      b = ((b * 33) ^ byte) & 0xffffffff;
    }
    return 'draft-' + a.toRadixString(16) + '-' + b.toRadixString(16) + '.json';
  }
}

/// One owner and one monotone revision per document. Never replace a damaged,
/// conflicting or externally edited draft. No images or API credentials.
class ToolDraftFile {
  ToolDraftFile(Directory folder, this.key)
      : file = File.fromUri(folder.uri.resolve(key.filename));
  final ToolWindowKey key;
  final File file;
  int _revision = 0;
  int get revision => _revision;
  Map<String, dynamic>? _read() {
    if (!file.existsSync()) return null;
    final d = jsonDecode(file.readAsStringSync());
    if (d is! Map<String, dynamic> ||
        d['identity'] != key.identity ||
        d['revision'] is! int ||
        d['state'] is! Map<String, dynamic>) {
      throw const FormatException('草稿来源或格式不符，请保留原文件并检查。');
    }
    return d;
  }

  Map<String, dynamic> open() {
    final d = _read();
    _revision = d?['revision'] ?? 0;
    return d?['state'] ?? <String, dynamic>{};
  }

  void update(Map<String, dynamic>? state) {
    if (state == null && _revision == 0 && !file.existsSync()) return;
    file.parent.createSync(recursive: true);
    final lock = File(file.path + '.lock').openSync(mode: FileMode.append);
    try {
      lock.lockSync(FileLock.exclusive, 0, 1);
      final before = _read();
      if ((before?['revision'] ?? 0) != _revision)
        throw const FormatException('草稿版本已改变，请重新核对。');
      if (state == null) {
        if (before != null) file.deleteSync();
        _revision = 0;
        return;
      }
      final next =
          math.max(_revision + 1, DateTime.now().microsecondsSinceEpoch);
      final tmp = File(file.path + '.$pid.tmp');
      try {
        tmp.writeAsStringSync(
            jsonEncode(
                {'identity': key.identity, 'revision': next, 'state': state}),
            flush: true);
        tmp.renameSync(file.path);
        _revision = next;
      } finally {
        if (tmp.existsSync()) tmp.deleteSync();
      }
    } finally {
      lock.closeSync();
    }
  }
}

// Mirrors structurelib.dihedral and routes_struct_edit.measure. Geometry is
// Cartesian in Å, translated by a common centre. Never use the global CIF.
Map<String, dynamic> measureSnapshot(StructGeometry model, String query) {
  final params = Uri.parse(query).queryParameters;
  final indices = [
    for (final k in ['i', 'j', 'k', 'l'])
      if (params[k] != null) int.parse(params[k]!)
  ];
  if (indices.length < 2 ||
      indices.toSet().length != indices.length ||
      indices.any((i) => i < 0 || i >= model.pointCount ||
          (model.isImage(i) && (params['images'] != '1' || model.viewId == null ||
              params['view'] != model.viewId))))
    throw const FormatException('请重选原子');
  final points = [
    for (final i in indices)
      [model.pointAt(i).x, model.pointAt(i).y, model.pointAt(i).z]
  ];
  List<double> sub(List<double> a, List<double> b) =>
      [for (var i = 0; i < 3; i++) a[i] - b[i]];
  List<double> cross(List<double> a, List<double> b) => [
        for (var i = 0; i < 3; i++)
          a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3]
      ];
  double dot(List<double> a, List<double> b) =>
      a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  double norm(List<double> a) => math.sqrt(dot(a, a));
  final answer = <String, dynamic>{};
  for (int i = 0; i < points.length; i++) {
    for (int j = i + 1; j < points.length; j++) {
      answer['d' + (i + 1).toString() + (j + 1).toString()] =
          norm(sub(points[j], points[i]));
    }
  }
  if (points.length >= 3) {
    final a = sub(points[1], points[0]), b = sub(points[2], points[1]);
    if (norm(a) > 1e-9 && norm(b) > 1e-9) {
      answer['angle'] =
          math.acos((-dot(a, b) / (norm(a) * norm(b))).clamp(-1, 1)) *
              180 /
              math.pi;
      if (points.length == 4) {
        final n = cross(a, b), m = cross(b, sub(points[3], points[2]));
        if (norm(n) > 1e-9 && norm(m) > 1e-9)
          answer['torsion'] =
              math.atan2(dot(cross(n, b), m) / norm(b), dot(n, m)) *
                  180 /
                  math.pi;
      }
    }
  }
  return answer;
}
