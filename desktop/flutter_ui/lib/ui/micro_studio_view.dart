part of 'micro_studio_session.dart';

const _microIcons = <String, IconData>{
  'image': Icons.image_outlined,
  'scale': Icons.straighten,
  'length': scienceDistance,
  'angle': scienceAngle,
  'area': Icons.polyline_outlined,
  'labels': Icons.label_outline,
  'markers': Icons.location_on_outlined,
};

class MicroStudioView extends StatelessWidget {
  const MicroStudioView(
      {super.key,
      required this.doc,
      required this.english,
      required this.run,
      required this.inspect,
      required this.compare,
      required this.activateOther,
      required this.archive,
      required this.discard});
  final MicroDocument doc;
  final bool english;
  final Future<void> Function(String) run;
  final VoidCallback inspect, compare, activateOther, archive, discard;
  String t(String zh, String en) => english ? en : zh;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
      listenable: doc, builder: (context, _) => _content(context));

  Widget _content(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final d = doc;
    if (!d.loaded) {
      if (d.error == null)
        return const Center(child: CircularProgressIndicator());
      return Center(
          child: SingleChildScrollView(
              padding: const EdgeInsets.all(14),
              child: StudioNotice(d.error!,
                  error: true,
                  action:
                      StudioAction(t('重试', 'Retry'), Icons.refresh, d.open))));
    }
    if (!d.hasPhoto)
      return ListView(padding: const EdgeInsets.all(20), children: [
        StudioHeading(t('宝石观察', 'Gem observation'),
            icon: Icons.diamond_outlined),
        StudioNotice(t('此记录未附照片。可另外导入一张照片，原记录不变。',
            'This observation has no photo. Import a photo as a separate observation.')),
        const SizedBox(height: 8),
        Wrap(spacing: 5, runSpacing: 5, children: [
          StudioAction(
              t('导入显微照片', 'Import micrograph'),
              commandIcon('sample.importPhoto'),
              () => run('sample.importPhoto'),
              primary: true),
          StudioAction(t('新观察', 'New observation'), commandIcon('observe'),
              () => run('observe')),
          _evidenceAction(english, run),
        ]),
        const Divider(),
        _ObservationFields(d, english),
      ]);

    final other = d.companion;
    return LayoutBuilder(builder: (context, limits) {
      final small = limits.maxWidth < 610;
      final paneA = _MicroImagePane(
          key: ObjectKey(d),
          doc: d,
          english: english,
          owner: d,
          reference: false,
          secondary: other != null);
      final paneB = other == null
          ? null
          : ListenableBuilder(
              listenable: other,
              builder: (context, _) => _MicroImagePane(
                  key: ObjectKey(other),
                  doc: other,
                  english: english,
                  owner: d,
                  reference: true,
                  secondary: true,
                  activate: activateOther));
      final canDraw = d.editable && !d.inProgress;
      final add = d.tool == 'scale'
          ? t('设为标尺', 'Set scale')
          : d.editing == null
              ? t('添加测量', 'Add measurement')
              : t('更新测量', 'Update measurement');
      return Material(
          color: c.surface,
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            _Actions([
              if (d.frozen)
                StudioAction(t('出版排版', 'Publication'),
                    commandIcon('publication'), () => run('publication'),
                    key: const Key('micro-publication'), primary: true),
              StudioAction(
                  t('导入照片', 'Import photo'),
                  commandIcon('sample.importPhoto'),
                  d.saving ? null : () => run('sample.importPhoto'),
                  iconOnly: small),
              StudioAction(
                  other == null
                      ? t('双图对照', 'Compare photos')
                      : t('关闭对照', 'Close comparison'),
                  other == null ? Icons.compare : Icons.close,
                  other == null ? compare : () => d.setComparison(null),
                  tip: other == null
                      ? t('选择同一样品的另一张照片并排查看，各图使用各自的标尺。',
                          'Compare two photos from the same sample, each with its own scale.')
                      : null),
              if (other != null)
                StudioAction(
                    t('联动缩放', 'Link zoom'),
                    d.linked ? Icons.link : Icons.link_off,
                    () => d.link(!d.linked),
                    selected: d.linked),
              if (!d.frozen)
                for (final kind in _kinds)
                  StudioAction(_microLabel(kind, english), _microIcons[kind]!,
                      canDraw ? () => d.selectTool(kind) : null,
                      key: ValueKey('micro-tool-$kind'),
                      tip: d.saving
                          ? t('正在归档，请稍候。', 'Saving measurements. Please wait.')
                          : d.inProgress
                              ? t('请先完成或取消当前绘制，再切换工具。',
                                  'Finish or cancel the drawing before switching tools.')
                              : null,
                      selected: d.tool == kind),
              if (d.frozen)
                StudioAction(t('新建修订草稿', 'Start revision'),
                    Icons.note_alt_outlined, d.revise),
              StudioAction(t('独立测量窗口', 'Separate measurement window'),
                  commandIcon('micro'), () => run('micro'),
                  iconOnly: true,
                  tip: t('从归档版本打开独立测量。不同窗口分别保存草稿。',
                      'Open the archived record with a separate draft.')),
              _evidenceAction(english, run),
            ]),
            if (!d.frozen)
              _Actions([
                StudioAction(t('标尺参数', 'Scale settings'),
                    commandIcon('doc.info'), inspect,
                    iconOnly: small,
                    tip: t('在检查器中核对标尺和拍摄条件。',
                        'Review the scale and imaging conditions in the inspector.'),
                    key: const Key('micro-inspect')),
                StudioAction(t('撤销测量编辑', 'Undo measurement edit'), Icons.backspace_outlined,
                    d.canUndoGeometry ? () => d.geometryHistory(false) : null,
                    iconOnly: true,
                    tip: !d.canUndoGeometry
                        ? t('当前没有可撤销的编辑。', 'No edits to undo.')
                        : 'Ctrl+Z'),
                StudioAction(t('取消绘制', 'Cancel drawing'), Icons.deselect,
                    d.editable && d.inProgress ? d.cancelPoints : null,
                    iconOnly: true,
                    tip: !d.inProgress
                        ? t('当前没有未完成的绘制。', 'No drawing in progress.')
                        : null),
                StudioAction(
                    add,
                    d.tool == 'scale'
                        ? Icons.check_circle_outline
                        : d.editing == null
                            ? Icons.add_circle_outline
                            : Icons.published_with_changes,
                    d.canApply ? d.applyPoints : null,
                    tip: d.canApply
                        ? null
                        : d.saving
                            ? t('正在归档，请稍候。',
                                'Saving measurements. Please wait.')
                            : d.tool != 'scale' &&
                                    d.editing == null &&
                                    d.items.length >= 64
                                ? t('已有 64 项测量。请先结束绘制，再移除一项。',
                                    'Limit of 64 reached. End drawing before removing a measurement.')
                                : t('请在照片上至少选取 ${_minPoints(d.tool)} 个点。',
                                    'Select at least ${_minPoints(d.tool)} points on the photo.'),
                    primary: d.canApply,
                    key: const Key('micro-add')),
                ..._measurementActions(d, english, archive, discard,
                    toolbar: true, compact: small),
              ]),
            if ((d.error ?? d.persistenceError) case final String issue)
              Container(
                  color: c.errorContainer,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                  child: Tooltip(
                      message: issue,
                      child: Text(issue,
                          style: TextStyle(color: c.onErrorContainer),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis))),
            SizedBox(
                height: 2,
                child: d.calculating || d.saving
                    ? const LinearProgressIndicator(minHeight: 2)
                    : null),
            Expanded(
                child: ColoredBox(
                    color: c.surfaceContainerHighest,
                    child: paneB == null
                        ? paneA
                        : Flex(
                            direction: small && limits.maxHeight > 475
                                ? Axis.vertical
                                : Axis.horizontal,
                            children: [
                                Expanded(child: paneA),
                                const SizedBox(width: 3, height: 3),
                                Expanded(child: paneB)
                              ]))),
            _RegionTable(d, english, limits.maxHeight),
          ]));
    });
  }
}

StudioAction _evidenceAction(bool english, Future<void> Function(String) run) =>
    StudioAction(english ? 'Compare evidence' : '联合对照', commandIcon('compare'),
        () => run('compare'),
        tip: english
            ? 'Compare observations or spectra from the same sample.'
            : '对照同一样品的宝石观察记录或光谱。');

List<Widget> _measurementActions(
    MicroDocument d, bool english, VoidCallback archive, VoidCallback discard,
    {bool toolbar = false, bool compact = false}) {
  String t(String zh, String en) => english ? en : zh;

  String? why() {
    if (d.saving) return t('正在归档，请稍候。', 'Saving measurements. Please wait.');
    if (d.calculating) return t('正在计算，请稍候。', 'Calculating. Please wait.');
    if (d.inProgress)
      return t('请先完成或取消当前绘制。', 'Finish or cancel the current drawing.');
    if (!d.validBar)
      return t(
          '请选择标尺两端，再点击“设为标尺”。', 'Pick both endpoints and choose Set scale.');
    if (!d.validCalibration)
      return t('请核对真实长度、标尺来源、倍率和拍摄方向。',
          'Check the scale length, source, magnification and orientation.');
    if (!d.confirmed || d.recordedAt == null)
      return t('请先确认共面、像素等距且图像未变形。',
          'Confirm the same plane, square pixels and no distortion.');
    if (d.items.isEmpty) return t('请先添加一项测量。', 'Add a measurement first.');
    return null;
  }

  final reason = why();
  return [
    StudioAction(t('计算并复核', 'Calculate'), Icons.calculate_outlined,
        d.canPreview ? d.calculate : null,
        tip: reason,
        primary: d.canPreview && d.preview == null,
        key: toolbar ? const Key('micro-calculate') : null),
    StudioAction(t('归档测量', 'Archive'), Icons.inventory_2_outlined,
        d.canArchive ? archive : null,
        tip: reason ??
            (d.preview == null
                ? t('请先计算并复核测量结果。',
                    'Calculate and review the measurements first.')
                : t('保存所有测量对象，包括隐藏图层中的对象。',
                    'Save all measurements, including those on hidden layers.')),
        primary: d.canArchive,
        key: toolbar ? const Key('micro-archive') : null),
    if (d.dirty)
      StudioAction(t('放弃草稿', 'Discard draft'), Icons.delete_outline,
          d.saving ? null : discard,
          iconOnly: compact,
          tip: d.saving
              ? reason
              : t('清除当前照片的未归档更改，保留原件和历史版本。',
                  'Remove unsaved edits to this photo. Sources and archived versions are kept.')),
  ];
}

class _Actions extends StatelessWidget {
  const _Actions(this.children);
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 3),
      child: Row(children: children));
}

String _instruction(MicroDocument d, bool english) {
  String t(String zh, String en) => english ? en : zh;
  if (d.frozen)
    return t('已归档 ${d.version} · 点表格行定位轮廓，修改需创建新版本。',
        'Archived ${d.version} · Select a row to locate the object. Start a revision to edit.');
  if (d.stale)
    return t('标尺或对象已变更，旧读数失效。核对标尺并重新计算。',
        'Previous readings are stale. Check calibration and recalculate.');
  if (d.preview != null)
    return t('已计算，待归档 · 点击表格行可回到测量位置。',
        'Calculated, pending archive. Select a row to locate the measurement.');
  if (d.tool == 'scale')
    return t('按顺序点标尺两端，再选「设为标尺」。滚轮缩放，拖动平移。',
        'Pick both scale endpoints, then Set scale. Scroll to zoom and drag to pan.');
  if (!d.confirmed && !d.inProgress)
    return t('打开「标尺参数」填写真实长度、倍率和方向，核对共面与像素比例。',
        'Open Scale settings, enter the scale, magnification and direction, then check the imaging conditions.');
  return switch (d.tool) {
    'angle' => t('依次选端点、顶点和另一端点。第二点是角的顶点。',
        'Pick an endpoint, vertex and second endpoint in that order.'),
    'area' => t('沿 ROI 依次选 3–128 个点，自动闭合，无需重复首点。',
        'Pick 3–128 ROI vertices. The last edge closes automatically.'),
    _ => t('在照片上选取线段两端，点「添加测量」后计算。',
        'Pick both endpoints. Add the measurement before calculating.'),
  };
}

class _MicroImagePane extends StatefulWidget {
  const _MicroImagePane(
      {super.key,
      required this.doc,
      required this.owner,
      required this.english,
      required this.reference,
      required this.secondary,
      this.activate});
  final MicroDocument doc, owner;
  final bool english, reference, secondary;
  final VoidCallback? activate;
  @override
  State<_MicroImagePane> createState() => _MicroImagePaneState();
}

class _MicroImagePaneState extends State<_MicroImagePane> {
  MicroDocument get d => widget.doc;
  String t(String zh, String en) => widget.english ? en : zh;
  Offset _anchor = Offset.zero;
  double _initial = 1;
  final _gesture = DragGuard();
  Offset _initialCenter = Offset.zero;
  Offset? _down;
  _MicroMove? _moving;

  void _rollback() {
    if (!mounted) return;
    if (_moving == null) {
      _view(_initial, _initialCenter);
    } else {
      setState(() => _moving = null);
    }
  }

  @override
  void didUpdateWidget(_MicroImagePane oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.doc != d || oldWidget.reference != widget.reference ||
        (_moving != null && (_moving!.version != d.revision || !d.editable))) {
      _gesture.end();
      _moving = null;
      _down = null;
    }
  }

  @override
  void dispose() {
    _gesture.end();
    super.dispose();
  }
  void _view(num zoom, Offset center) {
    d.camera.update(zoom, center);
    if (widget.owner.linked) {
      final other = widget.reference ? widget.owner : widget.owner.companion;
      other?.camera.update(d.camera.zoom, d.camera.center);
      other?._notify();
    }
    d._notify();
  }

  Offset _delta(Offset local, Size box, double z) {
    final scaled = d.native *
        (math.min(box.width / d.native.width, box.height / d.native.height) *
            z);
    return Offset((local.dx - box.width / 2) / scaled.width,
        (local.dy - box.height / 2) / scaled.height);
  }

  void _zoom(Offset local, Size box, num factor) {
    final next = (d.camera.zoom * factor).clamp(1, 48).toDouble();
    final anchor = d.camera.center + _delta(local, box, d.camera.zoom);
    _view(next, anchor - _delta(local, box, next));
  }

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    if (!d.loaded || !d.hasPhoto) {
      if (d.loading || !d.loaded && d.error == null)
        return const Center(child: CircularProgressIndicator());
      return Center(
          child: SingleChildScrollView(
              child: Text(d.error ??
                  t('这份观察没有照片，请更换对照。',
                      'No photo in this observation. Choose another comparison.'))));
    }
    final caption = [
      if (widget.secondary) (widget.reference ? 'B' : 'A'),
      d.photoName,
      if (d.fields['显微条件'] != null) '${d.fields['显微条件']}',
      if (d.fields['测点'] != null) '${d.fields['测点']}',
    ].join(' · ');
    return LayoutBuilder(builder: (context, bounds) {
      final small = bounds.maxWidth < 350;
      final textSize = MediaQuery.textScalerOf(context).scale(13);
      final header = math.max(34.0, (textSize * 1.35 + 14).ceilToDouble());
      final factor = d.camera.zoom.toStringAsFixed(2);
      final fit = t('适配 ×$factor', 'Fit ×$factor');
      final scale = (math.min(bounds.maxWidth / d.native.width,
                  math.max(0.0, bounds.maxHeight - header) / d.native.height) *
              d.camera.zoom)
          .toStringAsFixed(3);
      return Column(children: [
        Container(
            color: c.surfaceContainerLow,
            height: header,
            padding: const EdgeInsets.only(left: 8),
            child: Row(children: [
              Expanded(
                  child: Tooltip(
                      message: caption,
                      child: Text(caption,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                              fontSize: 12.5, fontWeight: FontWeight.w600)))),
              if (widget.reference)
                StudioAction(t('切换到对照原件', 'Open comparison source'),
                    Icons.swap_horiz, widget.activate,
                    iconOnly: true),
              if (!small)
                StudioAction(t('缩小', 'Zoom out'), Icons.zoom_out,
                    () => _view(d.camera.zoom / 1.5, d.camera.center),
                    iconOnly: true),
              StudioAction(fit, Icons.fit_screen_outlined,
                  () => _view(1, const Offset(.5, .5)),
                  tip: t('点击恢复适配。当前每个原图像素对应 $scale 个画布逻辑像素。',
                      'Reset to fit. Each source pixel spans $scale logical canvas pixels.'),
                  iconOnly: bounds.maxWidth < 140 + 8 * textSize),
              if (!small)
                StudioAction(t('放大', 'Zoom in'), Icons.zoom_in,
                    () => _view(d.camera.zoom * 1.5, d.camera.center),
                    iconOnly: true),
            ])),
        Expanded(child: LayoutBuilder(builder: (context, b) {
          final box = b.biggest;
          if (box.isEmpty) return const SizedBox.shrink();
          final rect = d.camera.destination(box, d.native);
          return ClipRect(
              child: Listener(
                  onPointerDown: (event) {
                    if (!_gesture.active) _down = event.localPosition;
                  },
                  onPointerCancel: (_) => _gesture.cancel(),
                  onPointerSignal: (e) {
                    if (!_gesture.active && e is PointerScrollEvent && e.scrollDelta.dy != 0) {
                      _zoom(e.localPosition, box,
                          e.scrollDelta.dy < 0 ? 1.2 : 1 / 1.2);
                    }
                  },
                  child: GestureDetector(
                    key: Key(
                        widget.reference ? 'micro-reference' : 'micro-canvas'),
                    behavior: HitTestBehavior.opaque,
                    onTapUp: (e) {
                      if (widget.reference || !d.layers.contains('image')) return;
                      final hit = d._hit(e.localPosition,rect,strokes: false);
                      // First select a different ROI. A tap on the active ROI
                      // can start a second measurement with a shared vertex.
                      if (!d.inProgress && hit != null && hit.region >= 0 &&
                          (hit.region != d.chosen || !d.editable)) {
                        d.focusRegion(hit.region,fit:false);
                        return;
                      }
                      if (!d.editable) return;
                      final p =
                          d.camera.pixelAt(e.localPosition, box, d.native);
                      if (p != null) d.pick(p);
                    },
                    onScaleStart: (e) {
                      _gesture.begin(context,_rollback);
                      final down = _down ?? e.localFocalPoint;
                      final hit = !widget.reference && d.editable && e.pointerCount == 1
                          ? d._hit(down,rect) : null;
                      _moving = hit != null ? _MicroMove(d,hit,rect,down) : null;
                      _initial = d.camera.zoom;
                      _initialCenter = d.camera.center;
                      _anchor = d.camera.center +
                          _delta(e.localFocalPoint, box, _initial);
                    },
                    onScaleUpdate: (e) {
                      if (!_gesture.active) return;
                      final moving = _moving;
                      if (moving != null) {
                        if (!moving.valid(d,rect) || e.pointerCount > 1) {
                          _gesture.cancel();
                          return;
                        }
                        setState(() => moving.update(e.localFocalPoint));
                        return;
                      }
                      final z = (_initial * e.scale).clamp(1, 48).toDouble();
                      _view(z, _anchor - _delta(e.localFocalPoint, box, z));
                    },
                    onScaleEnd: (_) {
                      if (!_gesture.active) return;
                      _gesture.end();
                      final moving = _moving;
                      _down = null;
                      if (moving == null) return;
                      setState(() => _moving=null);
                      if (moving.valid(d,rect)) {
                        d._move(moving.handle.region, moving.moved, moving.version);
                      }
                    },
                    child: Stack(
                        fit: StackFit.expand,
                        clipBehavior: Clip.hardEdge,
                        children: [
                          if (d.layers.contains('image'))
                            Positioned.fromRect(
                                rect: rect,
                                child: Image.memory(d.image!,
                                    fit: BoxFit.fill,
                                    filterQuality: FilterQuality.medium,
                                    semanticLabel: caption)),
                          IgnorePointer(
                              child: CustomPaint(
                                  painter: _RegionPainter(d, rect, _moving))),
                          if (!widget.reference && !d.frozen)
                            Positioned(
                                top: 6,
                                left: 6,
                                right: 6,
                                child: IgnorePointer(
                                    child: Align(
                                        alignment: Alignment.centerLeft,
                                        child: _Badge(
                                            '${_microLabel(d.tool, widget.english)}  ${d.points.length}/${d.tool == "area" ? "128" : _maxPoints(d.tool)}')))),
                          Positioned(
                              bottom: 6,
                              left: 6,
                              right: 6,
                              child: IgnorePointer(
                                  child: Align(
                                      alignment: Alignment.bottomLeft,
                                      child: _Badge(d.confirmed &&
                                              d.scale != null
                                          ? '${_value(d.scale!)} ${d.unit}/px'
                                          : t('原图像素 · 未校准',
                                              'Pixels · uncalibrated'))))),
                        ]),
                  )));
        })),
      ]);
    });
  }
}

class _Badge extends StatelessWidget {
  const _Badge(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => DecoratedBox(
      decoration: BoxDecoration(
          color: const Color(0xd118283e),
          borderRadius: BorderRadius.circular(6)),
      child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
          child: Text(text,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: Colors.white, fontSize: 11.5))));
}

class _RegionPainter extends CustomPainter {
  _RegionPainter(this.d, this.rect, this.moving);
  final _MicroMove? moving;
  final MicroDocument d;
  final Rect rect;
  Offset screen(Offset p) => Offset(
      rect.left + p.dx * rect.width / d.native.width,
      rect.top + p.dy * rect.height / d.native.height);
  @override
  void paint(Canvas canvas, Size size) {
    final annotations = MicroAnnotations(size);
    void draw(String kind, List<Offset> points, String text, Color color,
        {bool active = false, bool unfinished = false}) {
      if (points.isEmpty || !d.layers.contains(kind)) return;
      final vertices = points.map(screen).toList();
      final path = Path()..moveTo(vertices.first.dx, vertices.first.dy);
      for (final p in vertices.skip(1)) {
        path.lineTo(p.dx, p.dy);
      }
      if (kind == 'area' && vertices.length >= 3 && !unfinished) {
        path.close();
        canvas.drawPath(
            path, Paint()..color = color.withValues(alpha: active ? .25 : .11));
      }
      annotations.add(
          path, vertices, d.layers.contains('labels') ? text : '', color,
          kind: kind);
      final pen = Paint()
        ..style = PaintingStyle.stroke
        ..strokeJoin = StrokeJoin.round
        ..strokeCap = StrokeCap.round;
      final width = active ? 2.8 : 1.7;
      canvas.drawPath(
          path,
          pen
            ..color = Colors.black87
            ..strokeWidth = width + 2);
      canvas.drawPath(
          path,
          pen
            ..color = color
            ..strokeWidth = width);
      if (d.layers.contains('markers')) {
        for (final p in vertices) {
          canvas.drawCircle(
              p, active ? 4.5 : 3.6, Paint()..color = Colors.black87);
          canvas.drawCircle(p, active ? 3.3 : 2.6, Paint()..color = color);
        }
      }
    }

    canvas.save();
    canvas.clipRect(Offset.zero & size);
    draw(
        'scale',
        moving?.display(_scaleRegion,d.bar) ?? d.bar,
        moving?.handle.region != _scaleRegion && d.validBar && d.scale != null
            ? '${d.length} ${d.unit}' : 'px',
        Colors.white);
    // A selected segment or angle can share its edges with an area.
    // Draw it after the other outlines so its highlight stays visible.
    final order = [
      for (final i in d.items.asMap().keys)
        if (d.chosen != i) i,
      if (d.chosen case final int i when i >= 0 && i < d.items.length) i,
    ];
    for (final i in order) {
      if (i == d.editing) continue;
      final item = d.items[i];
      final name = item.label.isNotEmpty
          ? item.label
          : (d.rows.length > i ? d.rows[i]['对象'] : '');
      draw(item.kind, moving?.display(i,item.points) ?? item.points, '${i + 1} $name',
          d.chosen == i ? const Color(0xffffdc63) : const Color(0xff73edff),
          active: d.chosen == i);
    }
    draw(d.tool, moving?.display(_pendingRegion,d.points) ?? d.points, '', const Color(0xffffb35a),
        active: true, unfinished: true);
    annotations.paint(canvas);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _RegionPainter old) => true;
}

class _RegionTable extends StatelessWidget {
  const _RegionTable(this.doc, this.english, this.availableHeight);
  final double availableHeight;
  final MicroDocument doc;
  final bool english;
  String t(String zh, String en) => english ? en : zh;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final d = doc;
    return LayoutBuilder(builder: (context, bounds) {
      // Keep the image transform independent of the measurement count. Fit
      // complete rows in the allotted space and scroll any remaining rows.
      final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
      final columns = bounds.maxWidth >= 780 * math.max(1.0, scale) ? 2 : 1;
      final small = bounds.maxWidth / columns < 495 * scale;
      final heading = math.max(30.0, (18 * scale + 9).ceilToDouble());
      final rowHeight = math.max(39.0, (20 * scale + 10).ceilToDouble());
      final visibleRows = ((availableHeight / 3 - heading) / rowHeight)
          .floor()
          .clamp(1, 4 ~/ columns);
      final instruction = _instruction(d, english);
      return SizedBox(
          height: heading + visibleRows * rowHeight,
          child: Column(children: [
            Container(
                height: heading,
                color: c.surfaceContainerLow,
                padding: const EdgeInsets.symmetric(horizontal: 11),
                child: Row(children: [
                  Text(
                      t('测量表 · ${d.items.length} 项',
                          'Measurements · ${d.items.length}'),
                      style: const TextStyle(
                          fontWeight: FontWeight.w600, fontSize: 12)),
                  const VerticalDivider(indent: 7, endIndent: 7, width: 20),
                  Expanded(
                      child: Tooltip(
                          message: instruction,
                          child: Text(instruction,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                  fontSize: 12.5,
                                  color: d.stale
                                      ? c.error
                                      : c.onSurfaceVariant)))),
                ])),
            Expanded(
                child: d.items.isEmpty
                    ? Center(
                        child: Text(
                            t('添加测量后可在此核对读数、定位轮廓。',
                                'Add a measurement to review readings and locate outlines.'),
                            textAlign: TextAlign.center,
                            style: TextStyle(
                                fontSize: 12.5, color: c.onSurfaceVariant)))
                    : GridView.builder(
                        key: PageStorageKey(
                            ('micro-rows', d.asset['id'], d.record?['id'])),
                        primary: false,
                        padding: EdgeInsets.zero,
                        itemCount: d.items.length,
                        gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                            crossAxisCount: columns, mainAxisExtent: rowHeight),
                        itemBuilder: (context, index) {
                          final item = d.items[index];
                          final row = index < d.rows.length
                              ? d.rows[index] as Map
                              : null;
                          final kind = small && item.kind == 'area'
                              ? t('投影面积', 'Area')
                              : _microLabel(item.kind, english);
                          final label = item.label.isEmpty || item.label == kind
                              ? kind
                              : small
                                  ? '${item.label} · $kind'
                                  : item.label;
                          final value = row?['数值'];
                          final reading = value is num
                              ? '${_value(value)} ${row!['单位']}'
                              : (d.stale
                                  ? t('需重算', 'Stale')
                                  : t('待计算', 'Pending'));
                          final allow = d.editable && !d.inProgress;
                          return Material(
                              color: d.chosen == index
                                  ? c.primaryContainer
                                  : c.surface,
                              child: InkWell(
                                  key: ValueKey('micro-row-$index'),
                                  onTap: () => d.focusRegion(index),
                                  child: Padding(
                                      padding: const EdgeInsets.symmetric(
                                          horizontal: 8),
                                      child: Row(children: [
                                        SizedBox(
                                            width: 27,
                                            child: Text('${index + 1}',
                                                style: TextStyle(
                                                    color: c.primary))),
                                        Expanded(
                                            flex: 4,
                                            child: Tooltip(
                                                message: label,
                                                child: Text(label,
                                                    overflow: TextOverflow
                                                        .ellipsis))),
                                        if (!small)
                                          Expanded(
                                              flex: 3,
                                              child: Text(kind,
                                                  overflow:
                                                      TextOverflow.ellipsis)),
                                        Expanded(
                                            flex: 5,
                                            child: Tooltip(
                                                message: row == null
                                                    ? reading
                                                    : '$value ${row['单位']}${row['像素读数'] == null ? '' : ' · ${row['像素读数']} ${row['像素单位']}'}',
                                                child: Text(reading,
                                                    textAlign: TextAlign.end,
                                                    overflow:
                                                        TextOverflow.ellipsis,
                                                    style: TextStyle(
                                                        fontWeight:
                                                            FontWeight.w600,
                                                        color: d.stale
                                                            ? c.error
                                                            : c.onSurface,
                                                        fontFeatures: const [
                                                          FontFeature
                                                              .tabularFigures()
                                                        ])))),
                                        if (!d.frozen) ...[
                                          StudioAction(
                                              t('编辑对象', 'Edit'),
                                              Icons.edit_outlined,
                                              allow
                                                  ? () => d.editRegion(index)
                                                  : null,
                                              iconOnly: true),
                                          StudioAction(
                                              t('移除测量', 'Remove'),
                                              Icons.remove_circle_outline,
                                              allow
                                                  ? () => d.removeRegion(index)
                                                  : null,
                                              iconOnly: true),
                                        ],
                                      ]))));
                        })),
          ]));
    });
  }
}

class _ObservationFields extends StatelessWidget {
  const _ObservationFields(this.doc, this.english);
  final MicroDocument doc;
  final bool english;
  @override
  Widget build(BuildContext context) =>
      Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        for (final entry in doc.fields.entries)
          if (entry.value != null && '${entry.value}'.trim().isNotEmpty)
            StudioValue(gemLabel(entry.key.toString(), english), entry.value),
      ]);
}

class _MicroInput extends StatefulWidget {
  const _MicroInput(this.doc, this.id, this.caption, this.value,
      {this.limit = 80});
  final MicroDocument doc;
  final String id, caption, value;
  final int limit;
  @override
  State<_MicroInput> createState() => _MicroInputState();
}

class _MicroInputState extends State<_MicroInput> {
  late final text = TextEditingController(text: widget.value);
  @override
  void didUpdateWidget(_MicroInput old) {
    super.didUpdateWidget(old);
    if (text.text != widget.value)
      text.value = TextEditingValue(
          text: widget.value,
          selection: TextSelection.collapsed(offset: widget.value.length));
  }

  @override
  void dispose() {
    text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: TextField(
          key: ValueKey('micro-field-${widget.id}'),
          controller: text,
          enabled: widget.doc.editable,
          maxLength: widget.limit,
          style: const TextStyle(fontSize: 13),
          onChanged: (v) => widget.doc.configure(widget.id, v),
          keyboardType: widget.id == 'length'
              ? const TextInputType.numberWithOptions(decimal: true)
              : null,
          decoration: InputDecoration(
              counterText: '',
              isDense: true,
              border: const OutlineInputBorder(),
              labelText: widget.caption)));
}

class MicroStudioInspector extends StatelessWidget {
  const MicroStudioInspector(
      {super.key,
      required this.doc,
      required this.english,
      required this.run,
      required this.info,
      required this.archive,
      required this.discard,
      this.showEditorActions = true,
      this.openRelated});
  // A modal inspector covers the toolbar. A docked inspector sits beside it.
  final bool showEditorActions;
  final ValueChanged<Map>? openRelated;
  final MicroDocument doc;
  final bool english;
  final Future<void> Function(String) run;
  final VoidCallback archive, discard;
  final Widget info;
  String t(String zh, String en) => english ? en : zh;
  @override
  Widget build(BuildContext context) => ListenableBuilder(
      listenable: doc, builder: (context, _) => _details(context));

  Widget _details(BuildContext context) {
    final d = doc;
    if (!d.loaded) return Text(d.error ?? t('正在核对照片…', 'Verifying photo…'));
    final scale = d.scale;
    final c = Theme.of(context).colorScheme;
    final changed = d.stale;
    final stamp = DateTime.tryParse(d.recordedAt ?? '')
        ?.toLocal()
        .toIso8601String()
        .split('.')
        .first
        .replaceFirst('T', ' ');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(t('宝石观察', 'Gem observation'), icon: Icons.diamond_outlined),
      if (d.hasPhoto) ...[
        Text(d.photoName, style: const TextStyle(fontWeight: FontWeight.w600)),
        Text(
            '${d.native.width.round()} × ${d.native.height.round()} px · ${d.photoHash!.substring(0, math.min(12, d.photoHash!.length))}',
            style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: 7),
        StudioNotice(
            changed
                ? t('标尺或对象已改变，原读数失效，请重新计算。',
                    'Calibration or geometry changed. Recalculate these measurements.')
                : d.frozen
                    ? t('归档版本 ${d.version} · 只读',
                        'Archived version ${d.version} · Read only')
                    : d.restored
                        ? t('已恢复同版照片草稿，请重新核对标尺。',
                            'Draft restored for this photo. Check the scale again.')
                        : d.preview != null
                            ? t('计算完成 · 尚未归档', 'Calculated · pending archive')
                            : d.savedDraft
                                ? t('本机草稿已保存', 'Draft saved locally')
                                : d.dirty
                                    ? t('未归档草稿', 'Unarchived draft')
                                    : t('原始照片 · 先选标尺两端',
                                        'Source photo · pick scale endpoints first'),
            warning: changed || d.restored),
        if (d.persistenceError != null)
          StudioNotice(d.persistenceError!, error: true),
        if (d.error != null) StudioNotice(d.error!, error: true),
        const SizedBox(height: 8),
        StudioHeading(t('校准标尺', 'Calibration'),
            operation: true, icon: _microIcons['scale']),
        if (d.validBar)
          StudioValue(t('像素长度', 'Scale span'),
              '${_value((d.bar.last - d.bar.first).distance)} px')
        else
          Text(t('点击标尺两端后选「设为标尺」。端点间距至少 2 px。',
              'Select the two scale endpoints at least 2 px apart, then Set scale.')),
        if (d.validBar && (d.bar.last - d.bar.first).distance < 30)
          StudioNotice(
              t('标尺短于 30 像素，端点误差影响较大。',
                  'Scale shorter than 30 px. Endpoint errors may be significant.'),
              warning: true),
        if (d.frozen) ...[
          StudioValue(t('真实长度', 'Known length'), '${d.length} ${d.unit}'),
          StudioValue(t('标尺来源', 'Scale source'), d.source),
          StudioValue(t('适用倍率', 'Magnification'), d.magnification),
          StudioValue(t('拍摄方向', 'Orientation'), d.direction),
        ] else ...[
          Row(children: [
            Expanded(
                child: _MicroInput(
                    d, 'length', t('真实长度', 'Known length'), d.length,
                    limit: 48)),
            const SizedBox(width: 8),
            DropdownButton<String>(
                key: const Key('micro-unit'),
                value: d.unit,
                items: [
                  for (final u in _units)
                    DropdownMenuItem(value: u, child: Text(u))
                ],
                onChanged: d.editable ? (v) => d.configure('unit', v!) : null),
          ]),
          if (d.length.trim().isNotEmpty && !_validReference(d.reference))
            Text(t('长度范围为 10⁻⁹ 至 10¹²。', 'Enter a length from 10⁻⁹ to 10¹².'),
                style: TextStyle(color: c.error)),
          _MicroInput(d, 'source',
              t('标尺来源与成像条件', 'Scale source and conditions'), d.source,
              limit: 200),
          _MicroInput(
              d, 'magnification', t('适用倍率', 'Magnification'), d.magnification),
          _MicroInput(d, 'direction', t('拍摄方向', 'Orientation'), d.direction),
          CheckboxListTile(
              key: const Key('micro-confirm'),
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(
                  t('已核对共面、像素等距且图像未变形',
                      'Same plane, square pixels and no distortion verified'),
                  style: const TextStyle(fontSize: 13)),
              value: d.confirmed,
              onChanged: d.validCalibration && d.editable
                  ? (v) => d.confirm(v == true)
                  : null),
        ],
        if (stamp != null)
          StudioValue(t('确认时间 · 本地', 'Verified · local'), stamp),
        if (scale != null)
          StudioValue(
              d.confirmed ? t('比例', 'Scale') : t('待核对比例', 'Provisional scale'),
              '${_value(scale)} ${d.unit}/px'),
        if (!d.frozen) ...[
          const Divider(),
          Text(_instruction(d, english),
              style: TextStyle(fontSize: 12, color: c.onSurfaceVariant)),
          if (d.tool != 'scale')
            _MicroInput(
                d, 'label', t('对象名称 · 可选', 'Object label · optional'), d.label,
                limit: 60),
          if (showEditorActions)
            Wrap(
                spacing: 4,
                runSpacing: 4,
                children: _measurementActions(d, english, archive, discard)),
        ] else
          Wrap(children: [
            if (showEditorActions)
              StudioAction(t('新建修订草稿', 'Start revision'),
                  Icons.note_alt_outlined, d.revise),
            StudioAction(t('返回原件', 'Source'), commandIcon('source'),
                () => run('source')),
          ]),
        for (final warning in d.warnings)
          StudioNotice(microWarning(warning, english), warning: true),
        const Divider(),
        StudioHeading(t('显示图层', 'Layers'),
            operation: true, icon: Icons.layers_outlined),
        for (final layer in _layers)
          CheckboxListTile(
              key: ValueKey('micro-layer-$layer'),
              contentPadding: EdgeInsets.zero,
              dense: true,
              visualDensity: VisualDensity.compact,
              value: d.layers.contains(layer),
              title: Row(children: [
                Icon(_microIcons[layer]!, size: 16),
                const SizedBox(width: 7),
                Expanded(child: Text(_microLabel(layer, english))),
              ]),
              onChanged: (_) => d.toggleLayer(layer)),
        Text(
            t('隐藏图层仅改变显示。实验性平面测量无法推断三维形态。',
                'Layers affect display only. Planar measurements do not establish 3D shape.'),
            style: Theme.of(context).textTheme.bodySmall),
        const Divider(),
        _ObservationFields(d, english),
      ],
      if (d.related.isNotEmpty) ...[
        StudioHeading(t('关联原件', 'Linked sources'), icon: Icons.link),
        for (final file in d.related)
          ListTile(
              key: ValueKey('micro-related-${file['id']}'),
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: Text('${file['name']}'),
              subtitle: Tooltip(
                  message: 'SHA-256 ${file['sha256']}',
                  child: Text('${file['kind']} · ${file['sha256']}',
                      maxLines: 1, overflow: TextOverflow.ellipsis)),
              trailing: const Icon(Icons.arrow_forward, size: 16),
              onTap: openRelated == null || d.saving
                  ? null
                  : () => openRelated!(file)),
      ],
      Wrap(spacing: 3, children: [
        if (showEditorActions) _evidenceAction(english, run),
        if (showEditorActions || d.hasPhoto)
          StudioAction(t('新观察', 'New observation'), commandIcon('observe'),
              () => run('observe')),
        StudioAction(t('宝石参考库', 'Gem library'), commandIcon('gem.library'),
            () => run('gem.library')),
      ]),
      if (d.hasPhoto)
        ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: Text(t('来源详情', 'Source details')),
            children: [info]),
    ]);
  }
}
