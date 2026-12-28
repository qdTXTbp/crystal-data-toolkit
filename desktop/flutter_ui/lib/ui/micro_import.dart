part of 'micro_studio_session.dart';

/// Opening a local photo never creates a sample or an observation.
class MicroImportDialog extends StatefulWidget {
  const MicroImportDialog(
      {super.key,
      required this.api,
      required this.path,
      required this.inspected,
      required this.samples,
      required this.current,
      required this.english});
  final Api api;
  final String path;
  final Map inspected;
  final List samples;
  final String? current;
  final bool english;
  @override
  State<MicroImportDialog> createState() => _MicroImportState();
}

class _MicroImportState extends State<MicroImportDialog> {
  late final image = base64Decode(widget.inspected['image'] as String);
  late String project = widget.current ?? '+';
  final fields = <String, String>{};
  List<Map<String, String>> related = [];
  String name = '', mode = '';
  String? created, error;
  bool busy = false;
  String t(String zh, String en) => widget.english ? en : zh;
  bool get canSave => !busy && (project != '+' || name.trim().isNotEmpty);
  Future<void> save() async {
    if (!canSave) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final hash = widget.inspected['photo_sha256'] as String;
      if (project == '+' && created == null) {
        // Validate before creating a sample as well as when storing the bytes.
        final check = await widget.api
            .postJson(microPath, {'action': 'inspect', 'photo': widget.path});
        if (!mounted) return;
        if (check['photo_sha256'] != hash)
          throw FormatException(
              t('照片已变化，请重新选择。', 'The photo changed. Open it again.'));
        final next = await widget.api
            .postJson('/api/desktop/project/create', {'name': name.trim()});
        created = next['id'] as String;
      }
      if (!mounted) return;
      final target = project == '+' ? created! : project;
      final settings =
          [mode, fields['显微条件'] ?? ''].where((v) => v.isNotEmpty).join(' · ');
      final stored = Map<String, dynamic>.from(
          await widget.api.postJson('/api/desktop/project/observe', {
        'project': target,
        'photo': widget.path,
        'photo_sha256': hash,
        'fields': {
          ...fields,
          if (settings.isNotEmpty) '显微条件': settings,
          if (const {'X 射线', '微米 CT', '样照'}.contains(mode)) '影像类别': mode,
        },
        if (related.isNotEmpty) 'related': related,
      }) as Map);
      if (!mounted) return;
      if (stored['project'] != target ||
          stored['asset'] == null ||
          stored['operation'] != 'gem' ||
          stored['data']?['photo_sha256'] != hash) {
        throw FormatException(t('回执与当前照片不符，请核对观察记录。',
            'The receipt does not match this photo. Check the observation.'));
      }
      Navigator.pop(context, stored);
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final palette = Theme.of(context).colorScheme;
    final info = widget.inspected;
    final size = MediaQuery.sizeOf(context);
    final compact = size.width < 765;
    final projects = {
      for (final sample in widget.samples)
        if (sample['id'] is String)
          sample['id'] as String: sample['name'].toString()
    };
    if (widget.current != null)
      projects.putIfAbsent(widget.current!, () => widget.current!);
    final photograph = ColoredBox(
        color: palette.surfaceContainerHighest,
        child: InteractiveViewer(
            minScale: 1,
            maxScale: 16,
            child: Center(
                child: Image.memory(image,
                    fit: BoxFit.contain,
                    semanticLabel: info['photo_name'] as String?))));
    final form =
        Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(t('保存至样品', 'Save to sample'), icon: Icons.folder_outlined),
      DropdownButton<String>(
          isExpanded: true,
          value: project,
          key: const Key('micro-target'),
          items: [
            for (final p in projects.entries)
              DropdownMenuItem(
                  value: p.key,
                  child: Text(
                      '${p.value} · ${p.key.substring(0, math.min(p.key.length, 8))}',
                      overflow: TextOverflow.ellipsis)),
            DropdownMenuItem(value: '+', child: Text(t('新建样品', 'New sample'))),
          ],
          onChanged: busy || created != null
              ? null
              : (value) => setState(() {
                    if (project != value) related = [];
                    project = value!;
                  })),
      if (project == '+')
        TextField(
            key: const Key('micro-sample-name'),
            enabled: !busy && created == null,
            maxLength: 100,
            onChanged: (v) => setState(() => name = v),
            decoration: InputDecoration(labelText: t('样品名称', 'Sample name'))),
      if (project != '+')
        GemLinks(
            key: ValueKey(project),
            api: widget.api,
            project: project,
            english: widget.english,
            selected: related,
            enabled: !busy,
            changed: (v) => setState(() => related = v)),
      if (created != null)
        Text(t('样品已创建，等待归档照片。', 'Sample created. Photo still pending.')),
      const SizedBox(height: 6),
      StudioHeading(t('观察条件 · 可选', 'Optional observations'),
          icon: Icons.visibility_outlined),
      Wrap(spacing: 5, runSpacing: 4, children: [
        for (final pair in const {
          '透射': 'Transmitted',
          '反射': 'Reflected',
          '偏光': 'Polarized',
          '正交偏光': 'Crossed polars',
          'X 射线': 'X-ray',
          '微米 CT': 'Micro-CT',
          '样照': 'Specimen photo'
        }.entries)
          ChoiceChip(
              selected: mode == pair.key,
              label: Text(t(pair.key, pair.value)),
              onSelected: busy
                  ? null
                  : (v) => setState(() => mode = v ? pair.key : '')),
      ]),
      for (final key in const ['样品编号', '测点', '测次', '显微条件', '测量方向', '包裹体描述'])
        Padding(
            padding: const EdgeInsets.only(top: 9),
            child: TextField(
                enabled: !busy,
                key: ValueKey('micro-import-$key'),
                maxLength: key == '样品编号' ? 32 : 450,
                decoration: InputDecoration(
                    labelText: gemLabel(key, widget.english),
                    border: const OutlineInputBorder(),
                    counterText: '',
                    isDense: true),
                onChanged: (v) => fields[key] = v.trim())),
      const SizedBox(height: 10),
      Text(
          t('关闭只结束预览。保存时样品库会保留照片原始文件，包括原始元数据。',
              'Closing ends the preview. Saving keeps the original file and its metadata in the sample library.'),
          style: Theme.of(context).textTheme.bodySmall),
    ]);
    return PopScope(
        canPop: !busy,
        child: AlertDialog(
          insetPadding: const EdgeInsets.all(14),
          title: Text(t('显微照片 · 未归档', 'Micrograph · not yet archived')),
          content: SizedBox(
              width: 980,
              height: math.max(160, math.min(595, size.height - 215)),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                        '${info['photo_name']} · ${info['width']} × ${info['height']} px · SHA-256 ${(info['photo_sha256'] as String).substring(0, 12)}',
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: Theme.of(context).textTheme.bodySmall),
                    const SizedBox(height: 9),
                    Expanded(
                        child: compact
                            ? SingleChildScrollView(
                                child: Column(children: [
                                SizedBox(
                                    height: 220,
                                    width: double.infinity,
                                    child: photograph),
                                const SizedBox(height: 8),
                                form
                              ]))
                            : Row(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                    Expanded(child: photograph),
                                    const SizedBox(width: 16),
                                    SizedBox(
                                        width: 290,
                                        child:
                                            SingleChildScrollView(child: form)),
                                  ])),
                    if (error != null)
                      Text(error!,
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: palette.error)),
                    if (busy) const LinearProgressIndicator(),
                  ])),
          actions: [
            TextButton(
                key: const Key('micro-import-close'),
                onPressed: busy ? null : () => Navigator.pop(context),
                child: Text(t('关闭预览', 'Close preview'))),
            FilledButton(
                key: const Key('micro-import-save'),
                onPressed: canSave ? save : null,
                child: Text(t('归档照片并打开', 'Save photo and open'))),
          ],
        ));
  }
}
