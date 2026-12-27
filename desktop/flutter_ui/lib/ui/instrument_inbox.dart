import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';
import 'curve_import.dart';
import 'opus_import.dart';
import 'jcamp_import.dart';
import 'spc_import.dart';

const _endpoint = '/api/desktop/instruments/inbox';
const _statuses = {
  'writing': ('等待写入完成', 'Writing'),
  'ready': ('可导入', 'Ready'),
  'archived': ('已归档', 'Archived'),
  'error': ('需检查', 'Check file'),
  'unsupported': ('暂不支持', 'Unsupported'),
};

/// The local intake receipt is separate from a polling event in the device profile.
class AcquisitionSummary extends StatelessWidget {
  const AcquisitionSummary({super.key, required this.receipt, required this.english,
    this.archived = false});

  final Map receipt;
  final bool english, archived;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => english ? en : zh;
    final state = switch (receipt['status']) {
      'completed' => tr('已完成', 'Completed'),
      'running' => tr('采集中', 'Running'),
      'timeout' => tr('超时，需到厂商端核实', 'Timeout. Verify in vendor software'),
      'cancelled' => tr('已取消', 'Cancelled'),
      'failed' => tr('采集失败', 'Failed'),
      _ => tr('状态未知', 'Unknown status'),
    };
    final lines = [
      '${tr("采集回执", "Acquisition receipt")} · ${receipt["run"]} · $state',
      '${tr("开始", "Started")} ${receipt["started"]} · ${tr("观测", "Observed")} ${receipt["observed"]}',
      if (receipt['method_sha256'] case final String digest) ...[
        if (receipt['method_result'] != null)
          '${tr("仪器方法", "Instrument method")} · ${receipt["method_title"] ?? receipt["method_result"]}'
        else
          tr('未唯一匹配到归档方法，请核对方法摘要。', 'No unique archived method match. Check the method digest.'),
        '${tr("方法", "Method")} SHA-256 $digest',
      ],
      if (archived) '${tr("回执", "Receipt")} SHA-256 ${receipt["sha256"]}',
    ].join('\n');
    final theme = Theme.of(context);
    return SelectableText(lines, style: theme.textTheme.bodySmall?.copyWith(
        color: receipt['status'] == 'completed' ? theme.colorScheme.primary : null));
  }
}

class InstrumentInbox extends StatefulWidget {
  const InstrumentInbox({super.key, required this.api, required this.project,
    required this.projectName, required this.kind, required this.english,
    required this.onImported});
  final Api api;
  final String project, projectName, kind;
  final bool english;
  final ValueChanged<String> onImported;

  @override
  State<InstrumentInbox> createState() => _InstrumentInboxState();
}

class _InstrumentInboxState extends State<InstrumentInbox> with WidgetsBindingObserver {
  final _instrument = TextEditingController();
  Map<String, dynamic>? _profile;
  String _manualName = '';
  String? _profileNote;
  Timer? _timer;
  String _folder = '', _template = '';
  String? _candidate;
  bool _busy = false, _paused = false, _auto = false, _locked = false;
  bool _closed = false, _importing = false, _arming = false;
  bool _requireReceipt = false;
  String? _error;
  List<Map> _items = [], _templates = [];
  List<String> _warnings = [];
  final _history = <String>[];
  final _failures = <String, String>{};
  final _observed = <String>{};
  final _pending = <String>{};
  final _pendingRuns = <String, String>{};
  final _ready = <String, (String, int, String, String?)>{};
  final _digest = RegExp(r'^[0-9a-fA-F]{64}$');
  final _binary = RegExp(r'\.(jws|jrs|spc|jdx|dx)$', caseSensitive: false);
  int _tab = 0;
  int _session = 0;

  String tr(String zh, String en) => widget.english ? en : zh;
  bool get _alive => mounted && !_closed;
  String get _technique =>
      const {'raman': 'Raman', 'uvvis': 'UV–Vis–NIR', 'ir': 'IR'}[widget.kind] ?? widget.kind;
  bool get _editable => !_importing && !_arming && !_auto && !_locked && _folder.isNotEmpty;
  bool get _templateMissing => _template.isNotEmpty && !_templates.any((t) => t['id'] == _template);
  String _key(Map item) => (item['name'] as String).toLowerCase();
  String _time() => TimeOfDay.now().format(context);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    _instrument.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (_alive && _folder.isNotEmpty && !_paused &&
        (state == AppLifecycleState.hidden || state == AppLifecycleState.paused)) {
      _pause();
    }
  }

  void _disarm() {
    _auto = false;
    _pending.clear();
    _pendingRuns.clear();
    _ready.clear();
    _session++;
  }

  void _pause() {
    _timer?.cancel();
    setState(() { _paused = true; _disarm(); });
  }

  void _schedule() {
    _timer?.cancel();
    if (!_alive || _paused || _folder.isEmpty || _busy || _candidate != null) return;
    _timer = Timer(const Duration(seconds: 4), () => _work(_scan));
  }

  Future<void> _work(Future<void> Function() action) async {
    if (!_alive || _busy) return;
    _timer?.cancel();
    setState(() { _busy = true; _error = null; });
    try {
      await action();
    } catch (e) {
      if (_alive) setState(() {
        _error = e.toString();
        _items = [];
        _paused = true;
        _disarm();
      });
    } finally {
      if (_alive) {
        setState(() { _busy = false; _arming = false; });
        _schedule();
      }
    }
  }

  Future<void> _pick() async {
    final paths = (await widget.api.getJson('/api/pick?kind=dir'))['paths'] as List;
    if (!_alive || paths.isEmpty) return;
    final path = paths.single as String;
    if (path.trim().isEmpty) return;
    // Picking is not permission to scan. Keep the current session intact
    // until the user confirms the sample, technique and full directory.
    setState(() => _candidate = path);
  }

  Future<void> _start(String path) async {
    if (!_alive || _candidate != path) return;
    setState(() {
      _candidate = null;
      _disarm();
    });
    if (_normalize(path) != _normalize(_folder)) {
      setState(() {
        _folder = path;
        _items = [];
        _templates = [];
        _observed.clear();
        _failures.clear();
        _warnings = [];
        _locked = false;
        _template = '';
        _profile = null;
        _requireReceipt = false;
        _profileNote = null;
        _manualName = '';
        _instrument.clear();
        _tab = 0;
        _history.insert(0, '${_time()}   $path');
      });
    }
    setState(() => _paused = false);
    await _scan();
  }

  String _normalize(String path) =>
      path.replaceAll('\\', '/').replaceFirst(RegExp(r'/+$'), '').toLowerCase();

  bool _safeItem(Map item) {
    final name = item['name'], path = item['path'];
    return name is String && name.isNotEmpty && name != '.' && name != '..' &&
        !name.contains(RegExp(r'[\\/:]')) && path is String &&
        _normalize(path) == _normalize('$_folder/$name');
  }

  Map<String, dynamic> _request(String action) => {
    'project': widget.project, 'kind': widget.kind, 'folder': _folder, 'action': action,
    'require_receipt': _requireReceipt,
    if (_profile case final Map profile)
      'profile': {'id': profile['id'], 'revision': profile['revision']},
  };

  Future<void> _scan({bool arm = false}) async {
    if (_folder.isEmpty || !_alive) return;
    final session = _session;
    if (arm) setState(() => _arming = true);
    final reply = await widget.api.postJson(_endpoint, _request('scan'));
    if (!_alive || session != _session) return;
    final items = (reply['items'] as List).cast<Map>();
    final warnings = List<String>.from(reply['warnings'] ?? const []);
    final templates = (reply['templates'] as List).cast<Map>();
    final visible = items.map(_key).toSet();

    // A name that disappears and later reappears is never considered new.
    _pending.retainAll(visible);
    _pendingRuns.removeWhere((name, _) => !_pending.contains(name));
    _ready.removeWhere((name, _) => !_pending.contains(name));
    // The server also emits a help message for a valid, empty directory.
    // Hard failures throw. A freshly created empty folder is safe to arm.
    final canAuto = _auto && !arm && !_paused;
    Map? next;
    for (final item in items) {
      final name = _key(item);
      final firstSeen = _observed.add(name);
      final status = item['status'];
      if (canAuto && firstSeen && _binary.hasMatch(name) &&
          !_failures.containsKey(name)) _pending.add(name);
      if (!_pending.contains(name)) continue;
      final receipt = item['acquisition'];
      // A pending run may finish but cannot change its ID or silently lose
      // the receipt and then be picked up as an ordinary spectrum.
      if (receipt is Map && receipt['run'] is String) {
        _pendingRuns.putIfAbsent(name, () => receipt['run'] as String);
      }
      if (_pendingRuns.containsKey(name) && _pendingRuns[name] != receipt?['run']) {
        _pending.remove(name);
        continue;
      }
      if (status == 'writing' && !_ready.containsKey(name) &&
          (receipt == null || receipt['status'] == 'running' || receipt['status'] == 'completed')) {
        continue;
      }
      if (status != 'ready' || !_eligible(item)) {
        _pending.remove(name);
        continue;
      }
      // Ready is established by the service on stable snapshots. A ready
      // item waiting behind another import may not change under its name.
      final stamp = (item['stamp'] as String, item['size'] as int, item['sha256'] as String,
          receipt?['sha256'] as String?);
      if (_ready.putIfAbsent(name, () => stamp) != stamp) {
        _pending.remove(name);
        continue;
      }
      next ??= item;
    }
    setState(() {
      _items = items;
      _warnings = warnings;
      _templates = templates;
      if ((_auto || arm) && (_templateMissing || _paused)) {
        _disarm();
        _error = tr('扫描不完整或模板不可用，自动导入已关闭。', 'Incomplete scan or unavailable template. Auto-import is off.');
      } else if (arm) {
        // This fresh scan establishes the baseline, including writing files.
        _auto = true;
      }
    });
    if (_auto && next != null && _alive && !_paused) {
      await _ingest(next, automatic: true);
    }
  }

  bool _receiptReady(Map item) {
    final receipt = item['acquisition'];
    if (receipt == null) return !_requireReceipt;
    return _profile != null && receipt is Map && receipt['status'] == 'completed' &&
        receipt['sha256'] is String && _digest.hasMatch(receipt['sha256']);
  }

  bool _eligible(Map item) =>
      _receiptReady(item) &&
      item['auto'] == true && item['text'] != true && item['opus'] != true &&
      (item['jcamp'] != true || item['jcamp_count'] == null || item['jcamp_count'] == 1) &&
      _binary.hasMatch(_key(item)) && _safeItem(item) && _digest.hasMatch(item['sha256'] ?? '');

  Future<void> _ingest(Map item, {bool automatic = false}) async {
    final name = _key(item);
    if (automatic && (!_auto || _paused || !_eligible(item) || !_pending.contains(name))) return;
    _pending.remove(name);
    _ready.remove(name);
    setState(() => _importing = true);
    final request = _request('import');
    final session = _session;
    try {
      if (!_safeItem(item) || !_digest.hasMatch(item['sha256'] ?? '')) {
        throw FormatException(tr('请重新扫描核对文件位置与摘要。', 'Rescan to verify the file path and digest.'));
      }
      if (!_receiptReady(item)) {
        throw FormatException(tr('请核对仪器档案和采集完成回执。', 'Check the profile and completion receipt.'));
      }
      if (_templateMissing) throw FormatException(tr('模板已不可用。', 'Template unavailable.'));
      final profile = _profile;
      final instrument = profile == null ? _instrument.text.trim() : profile['label'] as String;
      request.addAll({
        'name': item['name'], 'sha256': item['sha256'],
        if (automatic) 'automatic': true,
        if (_template.isNotEmpty) 'template': _template,
        if (instrument.isNotEmpty) 'instrument': instrument,
        if (item['acquisition'] case final Map receipt) 'receipt_sha256': receipt['sha256'],
      });
      if (item['jcamp'] == true || isJcampPath(item['name'])) {
        // The scanner only marks an available single spectrum as automatic.
        // Multi-block archives always need a reviewed, digest-bound choice.
        if (!automatic) {
          final selection = await selectJcamp(context: context, api: widget.api, path: item['path'],
              kind: widget.kind, english: widget.english, digest: item['sha256']);
          if (!_alive || selection == null || session != _session) return;
          request['jcamp_selection'] = selection;
        }
      } else if (item['spc'] == true || isSpcPath(item['name'])) {
        final selection = await selectSpc(context: context, api: widget.api, path: item['path'],
            kind: widget.kind, english: widget.english, digest: item['sha256'],
            automatic: automatic);
        if (!_alive || selection == null || session != _session) return;
        request['spc_selection'] = selection;
      } else if (item['text'] == true || item['opus'] == true) {
        final opus = item['opus'] == true;
        final choice = await showDialog<Map>(context: context, barrierDismissible: false,
          builder: (_) => opus
            ? OpusImportDialog(api: widget.api, path: item['path'], kind: widget.kind,
                english: widget.english, index: 1, count: 1)
            : CurveImportDialog(api: widget.api, path: item['path'], kind: widget.kind,
                english: widget.english, count: 1, projectName: widget.projectName));
        if (!_alive || choice == null || session != _session) return;
        if (choice['sha256'] != item['sha256']) {
          throw FormatException(tr('预览与扫描的原件摘要不符，请刷新再试。', 'Digest changed. Refresh and retry.'));
        }
        if (opus) {
          request['block'] = choice['block'];
          if (choice['indices'] case final List indices) request['indices'] = indices;
        } else {
          request['mapping'] = choice['mapping'];
          if (choice['conditions'] case final Map conditions) {
            final typed = conditions['instrument']?.toString().trim() ?? '';
            if (profile != null && typed.isNotEmpty && typed != instrument) {
              throw FormatException(tr(
                  '手动填写的仪器型号与所选档案不一致。请在列检查中将「仪器型号」留空，再使用所选档案导入。',
                  'The entered instrument does not match the selected profile. Leave the instrument field blank in column review to import with this profile.'));
            }
            request['conditions'] = conditions;
          }
        }
      }
      if (!_alive || session != _session) return;
      final reply = await widget.api.postJson(_endpoint, request);
      if (!_alive) return;
      widget.onImported(reply['id']);
      final workflow = reply['workflow_error']?.toString() ?? '';
      final log = [
        _time(), reply['name'], if (automatic) tr('自动', 'Auto'),
        reply['reused'] == true ? tr('已复用', 'Reused') : tr('已归档', 'Archived'),
        if (item['acquisition'] case final Map receipt)
          '${tr("测次", "Acquisition")} ${receipt["run"]}',
        if (reply['run'] != null) tr('流程 ${reply["run"]}', 'Run ${reply["run"]}'),
        if (reply['workflow_status'] != null) reply['workflow_status'],
        if (workflow.isNotEmpty) workflow,
      ].join(' · ');
      setState(() {
        _locked = true;
        _history.insert(0, log);
        _failures.remove(name);
        _items = [for (final value in _items)
          if (_key(value) == name)
            {...value, 'status': 'archived', 'reason': reply['workflow_status'] ?? ''}
          else value];
        if (workflow.isNotEmpty) {
          _tab = 1;
          _error = tr('原件已归档，流程需复核。$workflow', 'Archived. Review the workflow. $workflow');
          _disarm();
        }
      });
    } catch (e) {
      if (!_alive) return;
      setState(() {
        _failures[name] = e.toString();
        _history.insert(0, '${_time()} · ${item["name"]} · $e');
      });
    } finally {
      if (_alive) setState(() => _importing = false);
    }
  }

  Widget _row(Map item) {
    final status = item['status'];
    final entry = _statuses[status];
    final label = entry == null ? status.toString() : tr(entry.$1, entry.$2);
    final retry = _failures[_key(item)];
    final spc = item['spc'] == true || isSpcPath(item['name']);
    final jcamp = item['jcamp'] == true || isJcampPath(item['name']);
    final more = (item['opus'] == true || spc || jcamp && item['jcamp_count'] != 1) &&
        status == 'archived';
    final canImport = (status == 'ready' || more) && !_templateMissing && _receiptReady(item) &&
        _safeItem(item) && _digest.hasMatch(item['sha256'] ?? '');
    final colors = Theme.of(context).colorScheme;
    final text = [
      label,
      if (item['size'] is int) '${item["size"]} B',
      if (item['jcamp_count'] case final int n when jcamp && n > 0) tr('JCAMP-DX · $n 块', 'JCAMP-DX · $n blocks'),
      if (item['reason'] case final String reason when reason.isNotEmpty) reason,
    ].join(' · ');
    final button = OutlinedButton(
        onPressed: !_busy && canImport ? () => _work(() => _ingest(item)) : null,
        child: Text(retry != null ? tr('手动重试', 'Retry')
            : jcamp ? (more ? tr('另选数据块', 'Another block') : tr('预览并选块', 'Preview blocks'))
            : spc ? (more ? tr('另选子谱', 'Another batch') : tr('选择子谱', 'Select spectra'))
            : more ? tr('另选谱块或帧', 'More blocks or frames')
            : item['opus'] == true ? tr('选择谱块', 'Pick block')
            : item['text'] == true ? tr('核对列', 'Check columns') : tr('导入', 'Import')));
    return Padding(padding: const EdgeInsets.symmetric(vertical: 8),
      child: LayoutBuilder(builder: (context, box) {
        final info = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(item['name'], style: Theme.of(context).textTheme.titleSmall),
          Text(text, style: Theme.of(context).textTheme.bodySmall),
          if (item['acquisition'] case final Map receipt)
            AcquisitionSummary(receipt: receipt, english: widget.english),
          if (retry != null) SelectableText(retry, style: TextStyle(color: colors.error)),
        ]);
        if (box.maxWidth < 400) {
          return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            info, if (canImport) button,
          ]);
        }
        return Row(children: [
          Icon(status == 'archived' ? Icons.check_circle_outline :
               status == 'writing' ? Icons.hourglass_empty :
               status == 'error' || retry != null ? Icons.error_outline : Icons.insert_drive_file_outlined,
              color: status == 'error' || retry != null ? colors.error : colors.primary),
          const SizedBox(width: 12), Expanded(child: info),
          if (canImport) ...[const SizedBox(width: 10), button],
        ]);
      }));
  }

  Future<void> _changePolicy(VoidCallback update) async {
    if (!_editable) return;
    setState(() {
      _disarm();
      _items = [];
      _warnings = [];
      update();
    });
    await _scan();
  }

  // Read only local, enabled profiles on explicit request. Directory polling
  // never refreshes this selection or contacts the instrument.
  Future<void> _chooseProfile() async {
    if (!_editable) return;
    final session = _session;
    setState(() => _profileNote = null);
    final Map? selected;
    try {
      final reply = await widget.api.postJson('/api/desktop/instruments/profiles',
          {'action': 'list', 'kind': widget.kind});
      if (!_alive || session != _session || !_editable) return;
      final options = (reply['items'] as List).whereType<Map>().where((p) =>
          p['enabled'] == true && p['id'] is String && p['revision'] is int &&
          p['label'] is String && (p['label'] as String).trim().isNotEmpty).toList();
      if (options.isEmpty) {
        setState(() => _profileNote = tr(
            '当前技术没有启用的档案。可手填仪器名称，或在「仪器档案与状态」启用档案。',
            'No enabled profile for this technique. Enter a name manually or enable an instrument profile.'));
        return;
      }
      selected = await showDialog<Map>(context: context, builder: (ctx) => AlertDialog(
        title: Text(tr('选择本机仪器档案', 'Choose a local instrument profile')),
        content: SizedBox(width: 530, height: 380, child: ListView.separated(
          itemCount: options.length, separatorBuilder: (_, i) => const Divider(height: 1),
          itemBuilder: (_, i) {
            final option = options[i];
            final isSelected = option['id'] == _profile?['id'] &&
                option['revision'] == _profile?['revision'];
            return ListTile(
              selected: isSelected,
              leading: Icon(isSelected ? Icons.check_circle_outline : Icons.sensors_outlined),
              title: Text('${option["label"]} · v${option["revision"]}'),
              subtitle: Text([option['vendor'], option['model'], option['firmware'], option['software']]
                  .whereType<String>().where((s) => s.isNotEmpty).join(' · ')),
              onTap: () => Navigator.pop(ctx, option),
            );
          })),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('取消', 'Cancel')))],
      ));
    } catch (e) {
      if (!_alive) return;
      setState(() => _profileNote = tr('档案加载失败。仍可手填接收。$e',
          'Unable to load profiles. Manual entry remains available. $e'));
      return;
    }
    if (!_alive || selected == null || session != _session || !_editable) return;
    final profile = Map<String, dynamic>.unmodifiable(selected);
    await _changePolicy(() {
      if (_profile == null) _manualName = _instrument.text;
      _profile = profile;
      _instrument.text = profile['label'];
    });
  }

  Future<void> _useManualName() => _changePolicy(() {
    _profile = null;
    _requireReceipt = false;
    _profileNote = null;
    _instrument.text = _manualName;
  });

  Widget _settings() {
    return Wrap(spacing: 12, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
      SizedBox(width: 200, child: TextField(controller: _instrument,
        enabled: _editable && _profile == null, maxLength: 120,
        decoration: InputDecoration(labelText: _profile == null
            ? tr('仪器名称（可选）', 'Instrument (optional)')
            : tr('档案仪器 · v${_profile!["revision"]}', 'Profile · v${_profile!["revision"]}'),
            counterText: ''))),
      OutlinedButton.icon(
        onPressed: _busy || !_editable ? null : () => _work(_chooseProfile),
        icon: const Icon(Icons.sensors_outlined),
        label: Text(_profile == null ? tr('选择档案', 'Use profile') : tr('更换档案', 'Change profile'))),
      if (_profile != null)
        TextButton(onPressed: _busy || !_editable || _requireReceipt ? null : () => _work(_useManualName),
            child: Text(tr('切换手填', 'Manual entry'))),
      Row(mainAxisSize: MainAxisSize.min, children: [
        Checkbox(
            key: const ValueKey('require-acquisition-receipt'),
            value: _requireReceipt,
            onChanged: _busy || !_editable || _profile == null ? null
                : (v) => _work(() => _changePolicy(() => _requireReceipt = v == true))),
        Flexible(child: Text(tr('只接收带完成回执的光谱', 'Require a completed acquisition receipt'))),
      ]),
      SizedBox(width: 294, child: InputDecorator(
        decoration: InputDecoration(labelText: tr('后续科研工作流', 'Workflow after import')),
        child: DropdownButtonHideUnderline(child: DropdownButton<String>(
          isExpanded: true, isDense: true, value: _template,
          items: [
            DropdownMenuItem(value: '', child: Text(tr('仅归档', 'Archive only'))),
            if (_templateMissing)
              DropdownMenuItem(value: _template, child: Text(tr('模板不可用', 'Unavailable template'))),
            for (final template in _templates)
              DropdownMenuItem(value: template['id'] as String,
                child: Text('${template["title"]} · v${template["version"]}', overflow: TextOverflow.ellipsis)),
          ],
          onChanged: !_editable ? null : (v) => setState(() => _template = v ?? ''),
        )))),
      Row(mainAxisSize: MainAxisSize.min, children: [
        Switch(value: _auto, onChanged: _auto
            ? (_) => setState(_disarm)
            : _busy || _paused || _templateMissing
                ? null : (_) => _work(() => _scan(arm: true))),
        const SizedBox(width: 6),
        Text(tr('自动导入新文件', 'Auto-import new files')),
      ]),
    ]);
  }

  Widget _reviewFolder(String path) {
    final theme = Theme.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(tr('请核对接收范围', 'Review intake settings'), style: theme.textTheme.titleMedium),
      const SizedBox(height: 12),
      SelectableText('${tr("接收样品", "Receiving sample")} · ${widget.projectName}'),
      SelectableText('${tr("技术", "Technique")} · $_technique'),
      const SizedBox(height: 8),
      Text(tr('监看目录', 'Folder to monitor'), style: theme.textTheme.labelLarge),
      SelectableText(path, key: const ValueKey('intake-folder')),
      const SizedBox(height: 12),
      Text(tr('开始后每 4 秒检查所选目录的直接文件。自动导入默认关闭，监看不会连接或控制仪器。',
          'Only files directly in this folder will be checked every 4 seconds. Auto-import starts off. Monitoring does not connect to or control the instrument.')),
      if (_folder.isNotEmpty)
        Text(tr('取消后保留原目录与监看设置。', 'Cancel to keep the previous folder and settings.')),
      const SizedBox(height: 16),
      Wrap(spacing: 8, runSpacing: 6, alignment: WrapAlignment.end, children: [
        TextButton(
          onPressed: _busy ? null : () {
            setState(() => _candidate = null);
            _schedule();
          },
          child: Text(tr('取消', 'Cancel'))),
        OutlinedButton.icon(
          onPressed: _busy ? null : () => _work(_pick),
          icon: const Icon(Icons.folder_open_outlined),
          label: Text(tr('重选目录', 'Choose another folder'))),
        FilledButton.icon(
          onPressed: _busy ? null : () => _work(() => _start(path)),
          icon: const Icon(Icons.play_arrow),
          label: Text(tr('开始监看', 'Start monitoring'))),
      ]),
    ]);
  }

  Widget _scope() {
    final colors = Theme.of(context).colorScheme;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(tr('仅监看所选目录的直接文件，每 4 秒检查一次。关闭窗口即停止。采集与设备控制仍由厂商软件负责。',
          'Only files directly in this folder are checked every 4 seconds. Closing stops monitoring. Acquisition and instrument control remain in vendor software.')),
      Text(tr('每轮最多 500 个候选文件、256 MiB，单件不超过 32 MiB。自动接收前需两次扫描一致。',
          'Up to 500 files and 256 MiB per scan, 32 MiB per file. Two stable scans are required.'),
          style: Theme.of(context).textTheme.bodySmall),
      const SizedBox(height: 8),
      Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
        FilledButton.tonalIcon(onPressed: _busy ? null : () => _work(_pick),
          icon: const Icon(Icons.folder_open_outlined),
          label: Text(_folder.isEmpty ? tr('选择目录', 'Choose folder') : tr('更换目录', 'Change folder'))),
        if (_folder.isNotEmpty) ...[
          OutlinedButton.icon(
            onPressed: _paused ? (_busy ? null : () {
              setState(() => _paused = false);
              _work(_scan);
            }) : _pause,
            icon: Icon(_paused ? Icons.play_arrow : Icons.pause),
            label: Text(_paused ? tr('继续监看', 'Resume') : tr('暂停监看', 'Pause'))),
          IconButton(onPressed: _busy ? null : () => _work(_scan), icon: const Icon(Icons.refresh),
              tooltip: tr('刷新一次', 'Refresh once')),
          Text(_paused ? tr('已暂停', 'Paused') : tr('监看中', 'Monitoring'),
              style: TextStyle(color: colors.primary, fontWeight: FontWeight.bold)),
        ],
      ]),
      if (_folder.isNotEmpty) ...[
        SelectableText('${tr("监看目录", "Folder")} · $_folder'),
        const SizedBox(height: 10),
        _settings(),
        Text(tr('若有「光谱文件名.acq.json」，必须选用匹配的档案并核对回执。需等待回执时，请先选择档案并勾选上方选项。',
            'A matching profile is required for any <filename>.acq.json. To wait for receipts, select a profile and check the option above.'),
            style: Theme.of(context).textTheme.bodySmall),
        if (_profile case final Map pinned)
          SelectableText(tr(
              '已固定 ${pinned["label"]} · v${pinned["revision"]}。文本导入时请将仪器栏留空。',
              'Pinned ${pinned["label"]} · v${pinned["revision"]}. Leave the instrument field empty in text import.')),
        if (_profileNote != null)
          SelectableText(_profileNote!, style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: 8),
        Text(tr('自动导入仅处理开启后首次出现并稳定写入的 JWS/JRS、单谱 SPC 和单谱 JCAMP-DX 文件。多子谱 SPC、多块 JCAMP-DX、已有文件、同名更新、文本和 OPUS 须手动核对。暂停时关闭自动导入。',
            'Auto-import only picks up new, stable JWS/JRS, single-spectrum SPC and single-spectrum JCAMP-DX files after activation. Check multi-spectrum SPC, multi-block JCAMP-DX, existing files, replacements, text and OPUS manually. Pausing turns auto-import off.'),
            style: Theme.of(context).textTheme.bodySmall),
        Text(tr('首次导入后仪器、回执要求和模板固定。选用模板时自动执行到需复核的步骤，请到科研工作流继续。',
            'Instrument, receipt policy and template are fixed after the first import. A workflow runs until review is needed. Continue in Workflows.'),
            style: Theme.of(context).textTheme.bodySmall),
        if (_templateMissing) Text(tr('模板不可用，请核对该模板版本。', 'Check the unavailable template version.'),
            style: TextStyle(color: colors.error)),
      ],
      if (_error != null) SelectableText(_error!, style: TextStyle(color: colors.error)),
      for (final warning in _warnings) Text(warning, style: TextStyle(color: colors.error)),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(canPop: !_busy, onPopInvokedWithResult: (didPop, result) {
      if (didPop) {
        _closed = true;
        _timer?.cancel();
      }
    }, child: Dialog(insetPadding: const EdgeInsets.all(14),
      child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 920, maxHeight: 760),
        child: Padding(padding: const EdgeInsets.all(16), child: LayoutBuilder(builder: (context, box) {
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              Icon(Icons.folder_open, color: theme.colorScheme.primary),
              const SizedBox(width: 10),
              Expanded(child: Text(tr('监看仪器目录', 'Watch instrument folder'), style: theme.textTheme.titleLarge)),
              IconButton(icon: const Icon(Icons.close), tooltip: tr('关闭并停止', 'Close and stop'),
                onPressed: _busy ? null : () => Navigator.pop(context)),
            ]),
            if (_candidate case final String path)
              Expanded(child: SingleChildScrollView(child: _reviewFolder(path)))
            else ...[
            Text('${tr("接收样品", "Receiving sample")} · ${widget.projectName}　${tr("技术", "Technique")} · $_technique',
              maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall),
            const SizedBox(height: 8),
            ConstrainedBox(constraints: BoxConstraints(maxHeight: box.maxHeight * .48),
              child: SingleChildScrollView(primary: false, child: _scope())),
            const SizedBox(height: 8),
            if (_busy && ModalRoute.of(context)?.isCurrent != false)
              const LinearProgressIndicator() else const Divider(height: 4),
            Wrap(spacing: 10, children: [
              ChoiceChip(selected: _tab == 0, label: Text('${tr("文件", "Files")} · ${_items.length}'),
                onSelected: (_) => setState(() => _tab = 0)),
              ChoiceChip(selected: _tab == 1, label: Text(tr('本次记录', 'Session history')),
                onSelected: (_) => setState(() => _tab = 1)),
            ]),
            Expanded(child: _tab == 1
                ? ListView.builder(key: const ValueKey('history'), itemCount: _history.length,
                    itemBuilder: (_, i) => Padding(padding: const EdgeInsets.symmetric(vertical: 6),
                      child: SelectableText(_history[i])))
                : _items.isEmpty
                    ? Center(child: Text(_folder.isEmpty ? tr('选择目录，核对接收范围后开始监看。', 'Choose a folder and review intake settings before monitoring.')
                        : tr('目录中还没有文件。', 'No files in this folder.')))
                    : ListView.separated(key: ValueKey(_folder), itemCount: _items.length,
                        itemBuilder: (_, i) => _row(_items[i]),
                        separatorBuilder: (_, i) => const Divider(height: 1))),
            ],
          ]);
        })),
      )));
  }
}
