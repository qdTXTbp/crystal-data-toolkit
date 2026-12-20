import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';

const _endpoint = '/api/desktop/instruments/profiles';
const _capabilities = {
  'status': ('状态查询', 'Read status'),
  'acquire': ('采集', 'Acquisition'),
  'method': ('方法', 'Methods'),
  'quantify': ('定量', 'Quantitation'),
  'report': ('报告', 'Reports'),
};

class InstrumentProfilesDialog extends StatefulWidget {
  const InstrumentProfilesDialog({
    super.key,
    required this.api,
    required this.kind,
    required this.english,
  });

  final Api api;
  final String kind;
  final bool english;

  @override
  State<InstrumentProfilesDialog> createState() => _InstrumentProfilesDialogState();
}

class _InstrumentProfilesDialogState extends State<InstrumentProfilesDialog> {
  List<Map> _items = const [], _events = const [], _versions = const [];
  Map? _selected;
  Map<String, dynamic>? _draft;
  bool _busy = true, _visa = false, _loaded = false;
  final _uncertain = <String>{};
  String? _error;
  final _form = GlobalKey<FormState>();

  String tr(String zh, String en) => widget.english ? en : zh;
  String get _technique =>
      const {'raman': 'Raman', 'ir': 'IR', 'uvvis': 'UV–Vis–NIR'}[widget.kind] ?? widget.kind;
  Map<String, String> get _vendors => {
    'jasco': 'JASCO',
    'bruker': 'Bruker',
    'other': tr('其他', 'Other'),
  };
  Map<String, String> get _adapters => {
    'files': tr('文件交换', 'File exchange'),
    'snapshot': tr('状态快照', 'Status snapshot'),
    'visa': 'VISA · USB / GPIB',
  };

  String _capability(String key) {
    final name = _capabilities[key];
    return name == null ? key : tr(name.$1, name.$2);
  }

  @override
  void initState() {
    super.initState();
    _list();
  }

  Future<Map> _call(String action, {Map? target, Map<String, dynamic>? fields}) async {
    final result = await widget.api.postJson(_endpoint, {
      'kind': widget.kind,
      'action': action,
      if (target != null) ...{'id': target['id'], 'revision': target['revision']},
      ...?fields,
    });
    return result as Map;
  }

  Future<void> _work(Future<void> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _list() async {
    try {
      final result = await _call('list');
      if (!mounted) return;
      setState(() {
        _items = (result['items'] as List).cast<Map>();
        _visa = result['visa_available'] == true;
        _loaded = true;
        _uncertain.clear();
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _edit([Map? profile]) {
    if (profile?['blocked'] == true) return;
    setState(() {
      _error = null;
      _draft = {
        if (profile != null) ...{'id': profile['id'], 'revision': profile['revision']},
        'enabled': profile?['enabled'] == true,
        'vendor': profile?['vendor'] ?? 'other',
        'adapter': profile?['adapter'] ?? 'files',
        for (final field in ['label', 'model', 'software', 'firmware',
          'manufacturer', 'resource', 'evidence'])
          field: profile?[field] ?? '',
        'permissions': List<String>.from(profile?['permissions'] ?? const []),
      };
    });
  }

  void _updated(Map profile) {
    if (!mounted) return;
    setState(() {
      _items = [profile, ..._items.where((p) => p['id'] != profile['id'])];
      _draft = null;
      _selected = null;
    });
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    final draft = _draft!;
    final payload = <String, dynamic>{
      for (final e in draft.entries)
        e.key: e.value is String ? (e.value as String).trim() : e.value,
      if (draft['adapter'] != 'visa') 'resource': '',
      if ((draft['permissions'] as List).isEmpty) 'evidence': '',
    };
    _updated(await _call('save', fields: {'profile': payload}));
  }

  Future<void> _history(Map profile) async {
    final history = await _call('history', target: profile);
    if (!mounted) return;
    setState(() {
      _events = (history['events'] as List).cast<Map>();
      _versions = (history['versions'] as List).cast<Map>();
      _selected = profile;
    });
  }

  Future<bool> _confirm(Map profile, String title, String description, String action) async {
    return await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        title: Text(title),
        scrollable: true,
        content: SelectableText(
            '${profile["label"]} · v${profile["revision"]} · ${profile["model"]}\n\n$description'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false),
              child: Text(tr('取消', 'Cancel'))),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(action)),
        ],
      ),
    ) == true;
  }

  bool _canProbe(Map p) =>
      p['enabled'] == true && p['blocked'] != true &&
      (p['permissions'] as List).contains('status') &&
      (p['adapter'] == 'snapshot' || (p['adapter'] == 'visa' && _visa));

  Future<void> _probe(Map p) async {
    if (!_canProbe(p)) return;
    String? path;
    if (p['adapter'] == 'snapshot') {
      final result = await widget.api.getJson('/api/pick?kind=instrument_status');
      if (!mounted) return;
      final paths = result['paths'] as List;
      if (paths.isEmpty) return;
      if (paths.length != 1 || paths.single is! String || paths.single == '') {
        throw FormatException(tr('请选择一份 JSON 状态快照。', 'Select one JSON status snapshot.'));
      }
      path = paths.single as String;
      if (!await _confirm(p, tr('读取状态快照', 'Read a status snapshot'),
          '$path\n\n' + tr('只读取所选文件并记录结果，不连接仪器。快照不代表当前状态。',
              'Read and log this file only. No instrument connection. A snapshot is not a live status.'),
          tr('读取快照', 'Read snapshot'))) return;
    } else {
      if (!await _confirm(p, tr('确认本次 VISA 查询', 'Confirm this VISA query'),
          '${p["resource"]}\n\n' + tr(
            '仅发送 *IDN? 和 *STB?，不发送其他指令。请确认已获授权，设备没有采集任务，也未被其他软件占用。状态字节不能证明设备已就绪。',
            'Only *IDN? and *STB? will be sent. Confirm authorization and that no acquisition or other software is using the device. The status byte does not establish readiness.'),
          tr('确认并查询一次', 'Confirm and query once'))) return;
    }
    if (!mounted) return;
    try {
      _updated(await _call('probe', target: p, fields: {
        'confirmed': true,
        'previous': p['latest']?['id'],
        if (path != null) 'path': path,
      }));
    } catch (_) {
      // A connection failure does not prove that the device request never ran.
      if (mounted) setState(() => _uncertain.add(p['id']));
      rethrow;
    }
  }

  Future<void> _acknowledge(Map p) async {
    if (p['blocked'] != true) return;
    final ok = await _confirm(p, tr('核实设备状态', 'Verify device status'),
        '${p["latest"]["checked"]} · ${_status(p["latest"]["status"])}\n' +
        tr('请先在原厂软件中核实设备状态。此操作仅解除查询阻止并记录确认，不会再次连接设备或启动采集。',
            'First verify the device status in the vendor software. This logs your acknowledgement and clears the query block without reconnecting or starting acquisition.'),
        tr('已在原厂软件核实', 'Verified in vendor software'));
    if (mounted && ok) {
      _updated(await _call('acknowledge', target: p, fields: {
        'confirmed': true,
        'event': p['latest']['id'],
      }));
    }
  }

  Widget _field(String key, String label, {bool needed = false, int? limit = 100, String? hint}) {
    final draft = _draft!;
    return TextFormField(
      key: ValueKey('profile-$key'),
      initialValue: draft[key] as String,
      enabled: !_busy,
      maxLength: limit,
      decoration: InputDecoration(
        border: const OutlineInputBorder(),
        labelText: needed ? '$label *' : label,
        hintText: hint,
        counterText: '',
      ),
      validator: (value) => needed && (value?.trim() ?? '').isEmpty
          ? tr('请填写此项', 'Required') : null,
      onChanged: (v) => draft[key] = v,
    );
  }

  Widget _choice(String field, String title, Map<String, String> options) {
    return InputDecorator(
      decoration: InputDecoration(labelText: title, border: const OutlineInputBorder()),
      child: DropdownButtonHideUnderline(
        child: DropdownButton<String>(
          isExpanded: true,
          isDense: true,
          value: _draft![field],
          items: [
            for (final option in options.entries)
              DropdownMenuItem(value: option.key, child: Text(option.value)),
          ],
          onChanged: _busy ? null : (v) {
            if (v != null) setState(() => _draft![field] = v);
          },
        ),
      ),
    );
  }

  Widget _snapshotHelp() => ExpansionTile(
    tilePadding: EdgeInsets.zero,
    title: Text(tr('状态快照格式', 'Status snapshot format')),
    children: [
      SelectableText(tr(
          'UTF-8 JSON。必填 schema = "crystal.status/1"、label、vendor、model、firmware（未知填空串）、observed（ISO 8601 带时区）和 state（idle / busy / fault / offline / unknown）。可选 byte 为 0–255 整数。只接受上述字段。',
          'UTF-8 JSON. Required fields are schema = "crystal.status/1", label, vendor, model, firmware (empty string if unknown), observed (ISO 8601 with time zone) and state (idle / busy / fault / offline / unknown). Optional byte is an integer from 0 to 255. No other keys.')),
      const SizedBox(height: 8),
    ],
  );

  Widget _editor() {
    final draft = _draft!;
    final visa = draft['adapter'] == 'visa';
    final permissions = draft['permissions'] as List<String>;
    final theme = Theme.of(context);
    return SingleChildScrollView(
      key: const ValueKey('profile-editor'),
      child: Form(
        key: _form,
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(draft['id'] == null
              ? tr('新建本机档案', 'New local profile')
              : tr('基于 v${draft["revision"]} 保存新版本', 'Save a revision of v${draft["revision"]}'),
              style: theme.textTheme.titleMedium),
          const SizedBox(height: 14),
          LayoutBuilder(builder: (context, box) {
            final width = box.maxWidth < 510 ? box.maxWidth : (box.maxWidth - 12) / 2;
            final fields = [
              _field('label', tr('档案名称', 'Profile name'), needed: true),
              _choice('vendor', tr('仪器厂商', 'Vendor'), _vendors),
              _field('model', tr('仪器型号', 'Model'), needed: true),
              _field('software', tr('软件和版本', 'Software and version'), needed: true),
              _choice('adapter', tr('接入方式', 'Connection'), _adapters),
              _field('firmware', tr('固件版本', 'Firmware'), needed: visa),
              if (visa) _field('manufacturer', tr('厂商标识', 'Manufacturer ID'), needed: true),
              if (visa) _field('resource', tr('本机资源', 'Local VISA resource'),
                  needed: true, limit: null, hint: 'GPIB0::1::INSTR'),
            ];
            return Wrap(spacing: 12, runSpacing: 14, children: [
              for (final field in fields) SizedBox(width: width, child: field),
            ]);
          }),
          const SizedBox(height: 10),
          if (visa) ...[
            Text(tr('厂商标识、型号和固件须与 *IDN? 返回值完全一致，区分大小写。资源地址可能含设备序列号，仅保存在本机。可用地址示例',
                'Manufacturer ID, model and firmware must match *IDN? exactly, including case. Resource addresses may include a serial number and are stored locally. Example addresses')),
            const SelectableText('USB0::0x0001::0x0002::DEMO::INSTR\nGPIB0::1::INSTR'),
            if (!_visa)
              Text(tr('未检测到可用的 VISA 接口，当前无法查询设备。',
                  'VISA is unavailable. Device queries are disabled.'),
                  style: TextStyle(color: theme.colorScheme.error)),
          ] else if (draft['adapter'] == 'snapshot')
            _snapshotHelp()
          else
            Text(tr('文件交换只登记仪器信息，不连接设备。', 'File exchange records metadata only. No device connection.')),
          const Divider(height: 28),
          Text(tr('已获授权的能力', 'Authorized capabilities'), style: theme.textTheme.titleMedium),
          Text(tr('只勾选已核实的权限。登记不会授予权限，仅支持手动查询状态。其他能力只作记录。',
              'Record verified permissions only. This does not grant access. Only manual status checks are supported. Other capabilities are noted for reference.')),
          Wrap(spacing: 8, children: [
            for (final key in _capabilities.keys)
              FilterChip(
                label: Text(_capability(key)),
                selected: permissions.contains(key),
                onSelected: _busy ? null : (selected) => setState(() {
                  if (selected) {
                    permissions.add(key);
                  } else {
                    permissions.remove(key);
                  }
                }),
              ),
          ]),
          if (permissions.isNotEmpty) ...[
            const SizedBox(height: 10),
            _field('evidence', tr('授权依据编号', 'Authorization reference'), needed: true, limit: 160),
            Text(tr('仅填非敏感编号。请勿填写令牌、密码、许可密钥或个人信息。',
                'Use a non-sensitive reference only. Omit tokens, passwords, license keys and personal data.'),
                style: theme.textTheme.bodySmall),
          ],
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: draft['enabled'] == true,
            title: Text(tr('启用档案', 'Enable profile')),
            subtitle: Text(tr('启用后不会自动查询或采集。', 'Enabling does not poll or acquire data.')),
            onChanged: _busy ? null : (value) => setState(() => draft['enabled'] = value),
          ),
        ]),
      ),
    );
  }

  String _status(String key) => switch (key) {
    'responded' => tr('收到状态字节', 'Status byte received'),
    'reported' => tr('外部快照', 'External report'),
    'stale' => tr('快照已过期', 'Stale snapshot'),
    'mismatch' => tr('设备身份不符', 'Identity mismatch'),
    'timeout' => tr('查询超时', 'Query timed out'),
    'error' => tr('查询出错', 'Query error'),
    'pending' => tr('查询待核实', 'Pending verification'),
    'acknowledged' => tr('已人工核实', 'Manually verified'),
    _ => key,
  };

  Widget _event(Map event) {
    final theme = Theme.of(context);
    final warning = const {'stale', 'mismatch', 'timeout', 'error', 'pending'}.contains(event['status']);
    final details = [
      if ((event['state'] ?? '') != '')
        tr('外部报告 ${event["state"]}', 'Reported state ${event["state"]}'),
      if (event['byte'] != null) tr('状态字节 ${event["byte"]}', 'Status byte ${event["byte"]}'),
      if ((event['firmware'] ?? '') != '') tr('固件 ${event["firmware"]}', 'Firmware ${event["firmware"]}'),
      if ((event['observed'] ?? '') != '') tr('观测 ${event["observed"]}', 'Observed ${event["observed"]}'),
    ];
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SelectableText('v${event["revision"]} · ${event["checked"]} · ${_status(event["status"])}',
            style: theme.textTheme.titleSmall?.copyWith(
                color: warning ? theme.colorScheme.error : theme.colorScheme.primary)),
        if (details.isNotEmpty) SelectableText(details.join(' · ')),
        if ((event['message'] ?? '') != '') SelectableText(event['message'].toString()),
        if ((event['sha256'] ?? '') != '')
          SelectableText('SHA-256  ${event["sha256"]}', style: theme.textTheme.bodySmall),
      ]),
    );
  }

  Widget _description(Map p, {bool history = false}) {
    final capabilities = (p['permissions'] as List).cast<String>();
    final text = [
      _vendors[p['vendor']] ?? p['vendor'],
      p['model'],
      p['software'],
      if ((p['firmware'] ?? '') != '') tr('固件 ${p["firmware"]}', 'Firmware ${p["firmware"]}'),
      _adapters[p['adapter']],
      p['enabled'] == true ? tr('已启用', 'Enabled') : tr('未启用', 'Disabled'),
    ].join(' · ');
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText('${p["label"]} · v${p["revision"]}', style: Theme.of(context).textTheme.titleMedium),
      SelectableText(text),
      if (p['adapter'] == 'visa')
        SelectableText('${p["manufacturer"]} · ${p["resource"]}'),
      SelectableText(capabilities.isEmpty
          ? tr('尚未登记能力', 'No capabilities recorded')
          : tr('登记能力', 'Recorded capabilities') + ' · ' +
              capabilities.map(_capability).join(' / ')),
      if (history && (p['evidence'] ?? '') != '')
        SelectableText(tr('授权依据', 'Authorization reference') + ' · ${p["evidence"]}'),
    ]);
  }

  Widget _reviewBlock(Map p) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(p['latest']?['status'] == 'pending'
          ? tr('查询结果待核实。超过 60 秒仍未返回时，请先在原厂软件核实，再进行人工确认。请勿重复查询。',
              'Query pending. If no result returns after 60 seconds, verify in the vendor software before acknowledging. Do not repeat the query.')
          : tr('查询和编辑已阻止。请先在原厂软件核实状态。',
              'Queries and edits are blocked. Verify status in the vendor software first.'),
          style: TextStyle(color: Theme.of(context).colorScheme.error)),
      const SizedBox(height: 6),
      OutlinedButton.icon(
        icon: const Icon(Icons.fact_check_outlined),
        label: Text(tr('核实后解除阻止', 'Acknowledge verification')),
        onPressed: _busy ? null : () => _work(() => _acknowledge(p)),
      ),
    ],
  );

  Widget _card(Map p) {
    final theme = Theme.of(context);
    final blocked = p['blocked'] == true;
    final snapshot = p['adapter'] == 'snapshot';
    final uncertain = _uncertain.contains(p['id']);
    final canProbe = _canProbe(p) && !uncertain;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _description(p),
          if (p['latest'] case final Map event)
            _event(event)
          else
            Text(tr('暂无查询记录。', 'No recorded status checks.')),
          if (blocked)
            _reviewBlock(p)
          else if (uncertain)
            Text(tr('本次查询结果未知，请刷新档案列表并检查操作历史。',
                'The query outcome is unknown. Reload the profile list and review the activity history.'),
                style: TextStyle(color: theme.colorScheme.error))
          else if (p['adapter'] == 'files')
            Text(tr('此档案只用于文件交换。', 'This profile is for file exchange only.'))
          else if (p['adapter'] == 'visa' && !_visa)
            Text(tr('本机 VISA 不可用。', 'VISA is unavailable.'))
          else if (!canProbe)
            Text(tr('需启用档案并登记状态查询权限。', 'Enable the profile and record status permission.')),
          if (snapshot)
            Text(tr('仅转述外部报告，读取时超过 5 分钟的快照标记为过期。',
                'External report only. Snapshots older than five minutes at check time are marked stale.'),
                style: theme.textTheme.bodySmall)
          else if (p['adapter'] == 'visa')
            Text(tr('上次状态字节不代表设备当前已就绪。',
                'The last status byte does not indicate current readiness.'),
                style: theme.textTheme.bodySmall),
          const SizedBox(height: 10),
          Wrap(spacing: 8, runSpacing: 6, children: [
            if (!blocked && p['adapter'] != 'files')
              FilledButton.icon(
                key: ValueKey('profile-probe-${p["id"]}'),
                icon: Icon(snapshot ? Icons.file_open_outlined : Icons.sensors),
                label: Text(snapshot ? tr('读取快照', 'Read snapshot') : tr('查询状态', 'Query status')),
                onPressed: _busy || !canProbe ? null : () => _work(() => _probe(p)),
              ),
            OutlinedButton.icon(
              onPressed: _busy || blocked || uncertain ? null : () => _edit(p),
              icon: const Icon(Icons.edit_outlined),
              label: Text(tr('编辑版本', 'Edit revision')),
            ),
            TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _history(p)),
              icon: const Icon(Icons.history),
              label: Text(tr('操作与版本历史', 'Activity and revisions')),
            ),
          ]),
        ]),
      ),
    );
  }

  Widget _records() {
    final theme = Theme.of(context);
    return ListView(key: const ValueKey('profile-history'), children: [
      Text('${_selected!["label"]} · ${tr("操作历史", "Activity history")}',
          style: theme.textTheme.titleMedium),
      Text(tr('仅显示历史记录，不会连接设备或更新状态。', 'Saved events only. No device connection or status polling.')),
      if (_selected!['blocked'] == true) _reviewBlock(_selected!),
      if (_events.isEmpty) Text(tr('暂无查询或人工核实记录。', 'No checks or acknowledgements yet.')),
      for (final event in _events) ...[_event(event), const Divider(height: 1)],
      const SizedBox(height: 16),
      Text(tr('档案版本', 'Profile revisions'), style: theme.textTheme.titleMedium),
      for (final version in _versions)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: _description(version, history: true),
        ),
    ]);
  }

  Future<void> _matrix() async {
    final reply = await _call('capabilities');
    if (!mounted) return;
    final rows = (reply['items'] as List).cast<Map>();
    if (rows.isEmpty) {
      final create = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('${tr("本机仪器能力清单", "Instrument capabilities")} · $_technique'),
          content: Text(tr('此技术尚无仪器档案。先新建档案，填写仪器名称、型号与软件版本。登记不会连接设备。',
              'No profiles for this technique. Create a profile with the instrument name, model and software version. This does not connect to the device.')),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('关闭', 'Close'))),
            FilledButton.icon(
              key: const ValueKey('intake-new-profile'),
              onPressed: () => Navigator.pop(ctx, true),
              icon: const Icon(Icons.add),
              label: Text(tr('新建档案', 'New profile')),
            ),
          ],
        ),
      );
      if (mounted && create == true) _edit();
      return;
    }
    final labels = {
      for (final profile in _items)
        (profile['id'], profile['revision']): profile['label'] as String,
    };
    final metrics = {
      'files': tr('原件', 'Files'),
      'receipts': tr('完成回执', 'Receipts'),
      'methods': tr('方法归档', 'Methods'),
      'comparisons': tr('厂商结果对照', 'Comparisons'),
      'rebuild_pass': tr('重建通过', 'Rebuilt · pass'),
      'rebuild_fail': tr('重建未通过', 'Rebuilt · fail'),
      'reports': tr('项目报告', 'Reports'),
      'batches': tr('批量包', 'Batch packages'),
      'queries': tr('状态读数', 'Observations'),
    };
    String available(bool ok) => ok ? tr('可用', 'Available') : tr('停用', 'Unavailable');
    String permissions(Map p) => (p['permissions'] as List)
        .map((k) => _capability(k as String)).join(' / ');
    String status(Map p) {
      if (p['blocked'] == true || _uncertain.contains(p['id'])) {
        return tr('待核实', 'Check required');
      }
      if (p['can_query'] != true) return available(false);
      return p['adapter'] == 'snapshot' ? tr('读取快照', 'Read snapshot') : tr('单次查询', 'One-time check');
    }

    // Copy only generated row numbers, enumerated values, flags and counts.
    // Instrument labels and all other manually entered fields stay on screen.
    String summary() => [
      [tr('序号', 'Row'), tr('技术', 'Technique'), tr('版本', 'Revision'),
        tr('厂商', 'Vendor'), tr('接口', 'Interface'), tr('登记权限', 'Permissions'),
        tr('目录接收', 'Intake'), tr('状态检查', 'Status'), tr('设备控制', 'Control'),
        ...metrics.values].join('\t'),
      for (final (i, p) in rows.indexed)
        [i + 1, _technique, p['revision'], _vendors[p['vendor']], _adapters[p['adapter']],
          permissions(p), available(p['can_receive'] == true), status(p), available(false),
          for (final k in metrics.keys) p['counts'][k]].join('\t'),
    ].join('\r\n');

    await showDialog<void>(
      context: context,
      builder: (dialog) {
        final theme = Theme.of(dialog);
        var copied = false;
        String? error;
        return StatefulBuilder(builder: (ctx, update) => AlertDialog(
          title: Text('${tr("本机仪器能力清单", "Instrument capabilities")} · $_technique'),
          content: SizedBox(
            width: 820,
            child: ListView(shrinkWrap: true, children: [
              Text(tr('仅统计本机当前档案版本。登记权限和历史记录不能证明兼容性、授权有效性或实机验收。清单不会连接设备。',
                  'Current local revisions only. Records do not establish compatibility, authorization or hardware validation. No device connection.')),
              const SizedBox(height: 8),
              for (final (i, p) in rows.indexed)
                Card(child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Text('#${i+1}  ${labels[(p["id"], p["revision"])] ?? tr("档案已更新，请刷新", "Refresh profiles")} · v${p["revision"]}',
                        style: theme.textTheme.titleMedium),
                    SelectableText([_vendors[p['vendor']], p['model'], p['software'],
                      '${tr("固件", "Firmware")} ${p["firmware"] == "" ? "—" : p["firmware"]}',
                      _adapters[p['adapter']]].join(' · ')),
                    Text('${tr("登记权限", "Permissions")} · ${permissions(p).isEmpty ? "—" : permissions(p)}'),
                    const SizedBox(height: 6),
                    Text([
                      '${tr("目录接收", "Intake")} · ${available(p["can_receive"] == true)}',
                      '${tr("状态检查", "Status")} · ${status(p)}',
                      tr('设备控制和厂商方法执行未开放', 'Control and vendor execution disabled'),
                    ].join('    '), style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.primary)),
                    const Divider(),
                    Wrap(spacing: 12, runSpacing: 8, children: [
                      for (final metric in metrics.entries)
                        SizedBox(width: 162, child: Row(children: [
                          Expanded(child: Text(metric.value)),
                          Text('${p["counts"][metric.key]}', style: theme.textTheme.titleSmall),
                        ])),
                    ]),
                  ]),
                )),
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text(tr('统计口径与去重规则', 'Counting and deduplication rules')),
                children: [
                  Text(tr('原件和完成回执各按摘要去重。方法、对照和重建按主原件的结果版本计数，沿用模型不计为重建。曲线与质控均合格才计入重建通过。项目报告、批量包按关联导出记录去重。状态读数包含过期快照。',
                      'Files and completed receipts are deduplicated by digest. Method, comparison and rebuild counts follow the primary spectrum and exclude reused fits from rebuilds. A pass requires both curve and QC acceptance. Exports are counted once per profile. Observations include stale snapshots.'),
                      style: theme.textTheme.bodySmall),
                ],
              ),
              const SizedBox(height: 8),
              Text(tr('复制表只包含序号、技术、版本、厂商类别、接口、权限类别、可用状态和计数，不含手填内容。',
                  'The copied table contains row numbers, technique, revision, categories, availability and counts. Free text is omitted.'),
                  style: theme.textTheme.bodySmall),
              if (error != null) Text(error!, style: TextStyle(color: theme.colorScheme.error)),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialog), child: Text(tr('关闭', 'Close'))),
            FilledButton.tonalIcon(
              icon: Icon(copied ? Icons.check : Icons.copy_outlined),
              onPressed: () async {
                try {
                  await Clipboard.setData(ClipboardData(text: summary()));
                  if (ctx.mounted) update(() { copied = true; error = null; });
                } on PlatformException {
                  if (ctx.mounted) update(() {
                    copied = false;
                    error = tr('无法写入剪贴板，请重试。', 'Clipboard unavailable. Please retry.');
                  });
                }
              },
              label: Text(copied ? tr('已复制', 'Copied') : tr('复制脱敏表', 'Copy redacted table')),
            ),
          ],
        ));
      },
    );
  }

  Widget _catalog() {
    return ListView(key: const PageStorageKey('instrument-catalog'), children: [
      Wrap(spacing: 10, runSpacing: 6, children: [
        FilledButton.icon(
          key: const ValueKey('profile-create'),
          icon: const Icon(Icons.add),
          onPressed: _busy || !_loaded ? null : () => _edit(),
          label: Text(tr('新建档案', 'New profile')),
        ),
        OutlinedButton.icon(
          key: const ValueKey('instrument-capabilities'),
          icon: const Icon(Icons.table_chart_outlined),
          onPressed: _busy || !_loaded ? null : () => _work(_matrix),
          label: Text(tr('仪器能力清单', 'Capabilities')),
        ),
        TextButton.icon(
          icon: const Icon(Icons.refresh),
          onPressed: _busy ? null : () {
            setState(() {
              _busy = true;
              _error = null;
            });
            _list();
          },
          label: Text(tr('刷新档案列表', 'Reload profiles')),
        ),
      ]),
      const SizedBox(height: 10),
      if (_items.isEmpty && _loaded)
        Text(tr('尚未登记此类仪器。新建档案可记录机型、接入方式和授权依据。',
            'No profiles for this technique. Create one to record a model, connection type and authorization reference.')),
      for (final p in _items) _card(p),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final editing = _draft != null;
    final history = _selected != null;
    return PopScope(
      canPop: !_busy,
      child: Dialog(
        insetPadding: const EdgeInsets.all(14),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 860, maxHeight: 760),
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Icon(Icons.devices_other, color: theme.colorScheme.primary),
                const SizedBox(width: 10),
                Expanded(child: Text(
                    tr('本机仪器档案', 'Local instrument profiles') + ' · $_technique',
                    style: theme.textTheme.titleLarge)),
              ]),
              Text(tr('本机保存。仅在你明确确认后单次读取状态，不执行方法或启动采集。',
                  'Stored locally. Status checks require individual confirmation. No method execution or acquisition.'),
                  style: theme.textTheme.bodySmall),
              const SizedBox(height: 8),
              if (_busy && ModalRoute.of(context)?.isCurrent != false) const LinearProgressIndicator(),
              const SizedBox(height: 8),
              Expanded(child: editing ? _editor() : history ? _records() : _catalog()),
              if (_error != null)
                ConstrainedBox(
                  constraints: const BoxConstraints(maxHeight: 72),
                  child: SingleChildScrollView(child: SelectableText(_error!,
                      style: TextStyle(color: theme.colorScheme.error))),
                ),
              const SizedBox(height: 8),
              Wrap(alignment: WrapAlignment.end, spacing: 8, runSpacing: 6, children: [
                TextButton(
                  onPressed: _busy ? null : () {
                    if (editing || history) {
                      setState(() {
                        _draft = null;
                        _selected = null;
                        _error = null;
                      });
                    } else {
                      Navigator.pop(context);
                    }
                  },
                  child: Text(editing ? tr('取消编辑', 'Cancel edit')
                      : history ? tr('返回档案', 'Back to profiles') : tr('关闭', 'Close')),
                ),
                if (editing)
                  FilledButton.icon(
                    key: const ValueKey('profile-save'),
                    onPressed: _busy ? null : () => _work(_save),
                    icon: const Icon(Icons.save_outlined),
                    label: Text(tr('保存版本', 'Save revision')),
                  ),
              ]),
            ]),
          ),
        ),
      ),
    );
  }
}
