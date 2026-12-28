import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../api.dart';
import 'mol3d.dart';

typedef CoordinationRequest = Future<Map> Function(Map<String, dynamic> choice);

final _digest = RegExp(r'^[0-9a-f]{64}$');

/// The owner of the active geometry builds the request. A secondary viewer
/// may supply an atom index and angles, never a source or destination path.
Future<Map> requestCoordination(
    Api api, StructGeometry model, String? source, Map choice,
    {required bool english, required bool markImages}) async {
  final view = model.viewId;
  if (source == null || source.isEmpty || view == null || view.isEmpty) {
    throw const FormatException('无法核对结构来源，请重新打开 CIF。');
  }
  final centre = choice['centre'];
  if (centre is! int ||
      centre < 0 ||
      centre >= model.atoms.length ||
      !model.polys.any((p) =>
          p.centre == centre &&
          p.faces.isNotEmpty &&
          p.element == model.atoms[centre].element)) {
    throw const FormatException('配位中心无效，请重新选择。');
  }
  final review = choice['review_sha256'];
  final preview = choice['preview'] == true;
  const angles = ['yaw', 'pitch', 'roll'];
  if (choice.length != 5 ||
      (preview
          ? choice.containsKey('review_sha256')
          : review is! String || !_digest.hasMatch(review)) ||
      angles.any((key) {
        final value = choice[key];
        return value is! num || !value.isFinite || value.abs() > 360;
      })) {
    throw const FormatException('配位对照请求无效，请重新预览。');
  }
  final language = english ? 'en' : 'zh';
  final element = model.atoms[centre].element;
  final request = Uri(path: '/api/structure/panels', queryParameters: {
    'expected_cif': source,
    'view': view,
    'centre': '$centre',
    'element': element,
    'w': '1600',
    'h': '800',
    'cols': '2',
    'context': 'cell',
    'language': language,
    if (model.periodic.isNotEmpty && markImages) 'periodic': language,
    for (final key in angles) key: choice[key].toString(),
    if (preview) 'preview': '1' else 'review_sha256': review as String,
  });
  final result = await api.getJson(request.toString());
  if (result is! Map ||
      result['centre'] != centre ||
      result['element'] != element ||
      result['panels'] != 2 ||
      result['width'] != 1600 ||
      result['height'] != 800 ||
      result['review_sha256'] is! String ||
      !_digest.hasMatch(result['review_sha256']) ||
      (preview
          ? result['png'] is! String || result.containsKey('path')
          : result['review_sha256'] != review ||
              result['path'] is! String ||
              (result['path'] as String).isEmpty)) {
    throw const FormatException('无法核对配位中心或图像，请重新预览。');
  }
  return result;
}

/// Freeze the active orientation on opening the proof. Both panels are
/// orthographic and auto-fitted independently, unlike "Save current view".
Future<String?> reviewCoordination(
    BuildContext context,
    MolPoly target,
    Camera3 camera,
    CoordinationRequest request,
    String Function(String, String) tr,
    {required bool notPicked}) async {
  double degrees(double value) => ((value * 180 / math.pi + 180) % 360) - 180;
  final choice = await showDialog<Map<String, dynamic>>(
    context: context,
    builder: (_) => _CoordinationProof(
        request: request,
        tr: tr,
        target: target,
        notPicked: notPicked,
        orientation: {
          'yaw': degrees(camera.yaw),
          'pitch': degrees(camera.pitch),
          'roll': degrees(camera.roll)
        }),
  );
  if (choice == null || !context.mounted) return null;
  final saved = await request(choice);
  return saved['path'] as String;
}

class _CoordinationProof extends StatefulWidget {
  const _CoordinationProof(
      {required this.request,
      required this.tr,
      required this.target,
      required this.notPicked,
      required this.orientation});
  final CoordinationRequest request;
  final String Function(String, String) tr;
  final MolPoly target;
  final bool notPicked;
  final Map<String, double> orientation;
  @override
  State<_CoordinationProof> createState() => _CoordinationProofState();
}

class _CoordinationProofState extends State<_CoordinationProof> {
  bool _current = true;
  String? _error;
  Uint8List? _bytes;
  Map<String, dynamic>? _choice;
  final _zoom = TransformationController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _zoom.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final params = <String, dynamic>{
      'centre': widget.target.centre,
      ..._current
          ? widget.orientation
          : const {'yaw': 24, 'pitch': 16, 'roll': 0},
    };
    try {
      final result = await widget.request({...params, 'preview': true});
      if (!mounted) return;
      final bytes = base64Decode(result['png']);
      if (bytes.length < 24 ||
          bytes[0] != 137 ||
          bytes[1] != 80 ||
          bytes[2] != 78 ||
          bytes[3] != 71 ||
          ByteData.sublistView(bytes).getUint32(16) != 1600 ||
          ByteData.sublistView(bytes).getUint32(20) != 800) {
        throw FormatException(
            widget.tr('无法读取图像，请重试。', 'Invalid image. Retry.'));
      }
      setState(() {
        _bytes = bytes;
        _choice = {...params, 'review_sha256': result['review_sha256']};
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  void _reload(bool current) {
    _zoom.value = Matrix4.identity();
    setState(() {
      _current = current;
      _choice = null;
      _bytes = null;
      _error = null;
    });
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final tr = widget.tr;
    final centre = '${widget.target.element} #${widget.target.centre + 1}';
    final ready = _choice != null;
    final loading = !ready && _error == null;
    return Dialog(
      key: const Key('coordination-proof'),
      insetPadding: const EdgeInsets.all(16),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 1120, maxHeight: 760),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Wrap(
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: 8,
                children: [
                  Text(tr('配位对照 · $centre', 'Coordination · $centre'),
                      style: Theme.of(context).textTheme.titleMedium),
                  DropdownButton<bool>(
                    key: const Key('coordination-direction'),
                    value: _current,
                    items: [
                      DropdownMenuItem(
                          value: true,
                          child: Text(tr('当前方向', 'Current orientation'))),
                      DropdownMenuItem(
                          value: false,
                      child: Text(tr('预设斜视', 'Preset oblique view'))),
                    ],
                    onChanged: loading
                        ? null
                        : (v) {
                            if (v != null && v != _current) _reload(v);
                          },
                  )
                ]),
            if (widget.notPicked)
              Text(tr('所选原子不是配位中心，图 A 使用 $centre。',
                  'Selected atoms are not centres. A shows $centre.')),
            Text(tr('A 局部配位 · B 整体结构。正交投影，分别缩放至完整显示。',
                'A Local · B Full. Orthographic, fitted independently.')),
            const SizedBox(height: 10),
            Expanded(
                child: ColoredBox(
                    color: Colors.white,
                    child: loading
                        ? const Center(child: CircularProgressIndicator())
                        : _error != null
                            ? Center(
                                child: SingleChildScrollView(
                                    child: Column(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                    Text(_error!,
                                        textAlign: TextAlign.center,
                                        style: const TextStyle(
                                            color: Color(0xff872e1d))),
                                    TextButton.icon(
                                        onPressed: () => _reload(_current),
                                        icon: const Icon(Icons.refresh),
                                        label: Text(tr('重试', 'Retry')))
                                  ])))
                            : InteractiveViewer(
                                transformationController: _zoom,
                                maxScale: 8,
                                child: Image.memory(_bytes!,
                                    fit: BoxFit.contain,
                                    semanticLabel:
                                        tr('配位对照图预览', 'Coordination preview'),
                                    errorBuilder: (_, e, stack) {
                                  final active = _bytes;
                                  WidgetsBinding.instance
                                      .addPostFrameCallback((_) {
                                    if (mounted &&
                                        active != null &&
                                        identical(active, _bytes)) {
                                      setState(() {
                                        _bytes = null;
                                        _choice = null;
                                        _error = tr('无法显示预览，请重试。',
                                            'Cannot show preview. Retry.');
                                      });
                                    }
                                  });
                                  return const SizedBox.shrink();
                                })))),
            const SizedBox(height: 8),
            Wrap(
                spacing: 8,
                alignment: WrapAlignment.end,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  const Text('PNG · 1600 × 800'),
                  IconButton(
                      tooltip: tr('适应窗口', 'Fit preview'),
                      onPressed:
                          ready ? () => _zoom.value = Matrix4.identity() : null,
                      icon: const Icon(Icons.fit_screen_outlined)),
                  TextButton(
                      key: const Key('coordination-cancel'),
                      onPressed: () => Navigator.of(context).pop(),
                      child: Text(tr('取消', 'Cancel'))),
                  FilledButton.icon(
                      key: const Key('coordination-save'),
                      icon: const Icon(Icons.save_alt),
                      onPressed: !ready
                          ? null
                          : () => Navigator.of(context).pop(_choice),
                      label: Text(tr('选择位置并保存', 'Save as…'))),
                ])
          ]),
        ),
      ),
    );
  }
}
