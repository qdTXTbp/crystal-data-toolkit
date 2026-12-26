import 'package:flutter/material.dart';

/// Advisory checks use only the metadata already provided to both dialogs.
/// The server verifies complete channels, units, full-resolution samples,
/// NFKC group names and archived references again before any calculation.
class ModelChoice {
  ModelChoice(
      {required this.english,
      required this.files,
      required this.roles,
      required this.levels,
      required this.settings,
      required this.channel,
      this.groups}) {
    final identities = <(String, Object?)>{};
    final assignments = <String, (String, double?)>{};
    final conditions = <String, Object>{};
    final lo = _number(settings['lo']), hi = _number(settings['hi']);
    final grid = int.tryParse(settings['points'] ?? '');
    for (final file in files) {
      final id = file['id'] as String;
      final role = roles[id] ?? 'exclude';
      if (role == 'exclude') continue;
      selected.add(file);
      counts[role] = (counts[role] ?? 0) + 1;
      final meta = file['metadata'] as Map? ?? const {};
      final value = _number(levels[id]);
      void mark(String msg, [String? field]) => issues.putIfAbsent(
          id, () => (message: msg, field: field ?? 'role-$id'));
      final channels = meta['channels'];
      if (channels is! List || channel < 0 || channel >= channels.length) {
        mark(t('缺少所选通道', 'Missing channel'));
      }
      final span = meta['range'];
      if (span is List &&
          span.length == 2 &&
          lo != null &&
          hi != null &&
          span.first is num &&
          span.last is num &&
          (span.first > lo || span.last < hi)) {
        mark(t('未覆盖所选区间', 'Outside the measured range'));
      }
      if (pls &&
          grid != null &&
          meta['points'] is num &&
          meta['points'] < grid) {
        mark(t('原件点数少于网格点数', 'Fewer source points than grid points'));
      }
      final digest = meta['derivation']?['source_sha256'] ?? file['sha256'];
      if (digest is String &&
          digest.isNotEmpty &&
          !identities.add((digest, meta['opus']?['id']))) {
        mark(t('同一原谱已入选', 'Repeated original spectrum'));
      }
      for (final key in const [
        'instrument',
        'path_mm',
        'laser_nm',
        'power_mw',
        'polarization',
        'integration_s'
      ]) {
        final v = meta['conditions']?[key];
        if (v != null && conditions.putIfAbsent(key, () => v) != v) {
          mark(t('采集条件不一致', 'Different acquisition settings'));
        }
      }
      if (pls) {
        final group = (groups![id] ?? '').trim().toLowerCase();
        if (group.isEmpty) {
          mark(t('缺少材料组', 'Missing material group'), 'group-$id');
        } else {
          final pair = (role, value);
          if (assignments.putIfAbsent(group, () => pair) != pair) {
            mark(t('同一组跨用途或浓度', 'Group spans roles or levels'), 'group-$id');
          }
          if (role == 'standard') trainingGroups.add(group);
        }
      }
      if (const {'standard', 'qc', 'test'}.contains(role)) {
        if (value == null || value < 0 || role == 'qc' && value == 0) {
          mark(t('请核对参考浓度', 'Check the reference concentration'), 'value-$id');
        } else if (role == 'standard') {
          standards.add(value);
        } else if (role == 'test') {
          tests.add(value);
        }
      }
    }
    if (standards.isNotEmpty) {
      final sorted = standards.toList()..sort();
      for (final file in selected) {
        final String id = file['id'];
        final value = _number(levels[id]);
        if (const {'qc', 'test'}.contains(roles[id]) &&
            value != null &&
            (value < sorted.first || value > sorted.last)) {
          issues.putIfAbsent(
              id,
              () => (
                    message: t('超出标定范围', 'Outside calibration range'),
                    field: 'value-$id'
                  ));
        }
      }
    }
  }

  final bool english;
  final List<Map> files;
  final Map<String, String> roles, levels, settings;
  final Map<String, String>? groups;
  final int channel;
  final selected = <Map>[];
  final trainingGroups = <String>{};
  final counts = <String, int>{};
  final standards = <double>{}, tests = <double>{};
  final issues = <String, ({String message, String field})>{};
  bool get pls => groups != null;
  String t(String zh, String en) => english ? en : zh;
  static double? _number(String? value) {
    final n = double.tryParse(value?.trim() ?? '');
    return n != null && n.isFinite ? n : null;
  }

  Map<String, String> get labels => {
        'standard': pls ? t('训练', 'Train') : t('标准', 'Standards'),
        if (pls) 'test': t('测试', 'Test') else 'blank': t('空白', 'Blank'),
        'qc': t('质控', 'QC'),
        'unknown': t('待测', 'Unknown')
      };
  String get summary => labels.entries
      .map((e) => '${e.value} ${counts[e.key] ?? 0}')
      .join('  ·  ');
  String get span {
    if (standards.isEmpty) return t('暂无标定范围', 'No calibration range yet');
    final sorted = standards.toList()..sort();
    return '${sorted.first} – ${sorted.last} ${settings["unit"] ?? ""}';
  }

  List<String> get warnings => [
        if (standards.length < 3)
          t('需至少 3 个标准浓度', 'At least 3 calibration levels needed'),
        if (pls && trainingGroups.length < 4)
          t('需至少 4 个独立训练组', 'At least 4 independent training groups needed'),
        if (pls &&
            trainingGroups.length <
                (int.tryParse(settings['folds'] ?? '') ?? 0))
          t('折数超过训练组数', 'Folds exceed training groups'),
        if (pls && tests.length < 2)
          t('独立测试不足两个浓度，预测受限', 'Prediction requires 2 independent test levels'),
        if (!counts.containsKey('qc'))
          t('缺少独立质控，不报告待测浓度', 'No independent QC. Predictions withheld'),
      ];
}

class ModelInputFocus {
  final filter = TextEditingController();
  final _nodes = <String, FocusNode>{};
  String? pinned;
  int revision = 0;
  FocusNode field(String name) => _nodes.putIfAbsent(name, FocusNode.new);
  void dispose() {
    filter.dispose();
    for (final node in _nodes.values) node.dispose();
  }

  void jump(String key) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _nodes[key];
      if (target == null || target.context == null || !target.context!.mounted)
        return;
      target.requestFocus();
      Scrollable.ensureVisible(target.context!, alignment: .38);
    });
  }

  void method(Map<String, String> settings, String? signal) {
    double? n(String key) => ModelChoice._number(settings[key]);
    for (final key in ['analyte', 'unit']) {
      if (settings[key]?.trim().isEmpty ?? true) return jump(key);
    }
    if (signal == null) return jump('signal');
    if (n('lo') == null) return jump('lo');
    if (n('hi') == null || n('hi')! <= n('lo')!) return jump('hi');
    if (n('tolerance_pct') == null ||
        n('tolerance_pct')! <= 0 ||
        n('tolerance_pct')! > 100) return jump('tolerance_pct');
    if (settings.containsKey('max_rmsep') && (n('max_rmsep') ?? 0) <= 0)
      return jump('max_rmsep');
    for (final e in const {
      'points': (5, 4096),
      'components': (1, 12),
      'folds': (2, 10)
    }.entries) {
      if (!settings.containsKey(e.key)) continue;
      final v = int.tryParse(settings[e.key]!.trim());
      if (v == null || v < e.value.$1 || v > e.value.$2) return jump(e.key);
    }
  }

  List<Map> arrange(List<Map> files, bool Function(Map) matches) => [
        if (pinned != null)
          for (final file in files)
            if (file['id'] == pinned) file,
        for (final file in files)
          if (file['id'] != pinned && matches(file)) file,
      ];
  void locate(String id, String target) {
    pinned = id;
    revision++;
    jump(target);
  }
}

class ModelAssignments extends StatelessWidget {
  const ModelAssignments(
      {super.key, required this.choice, required this.locate});
  final ModelChoice choice;
  final void Function(String, String) locate;

  Future<void> _inspect(BuildContext context) async {
    final t = choice.t;
    final ordered = [
      for (final file in choice.selected)
        if (choice.issues.containsKey(file['id'])) file,
      for (final file in choice.selected)
        if (!choice.issues.containsKey(file['id'])) file
    ];
    final id = await showDialog<String>(
        context: context,
        builder: (context) => AlertDialog(
                insetPadding: const EdgeInsets.all(12),
                scrollable: true,
                title: Text(t('样品分配检查', 'Sample assignments')),
                content: SizedBox(
                    width: 600,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(choice.summary),
                          Text([
                            choice.span,
                            if (choice.pls)
                              t('训练 ${choice.trainingGroups.length} 组 / 测试 ${choice.tests.length} 个浓度',
                                  '${choice.trainingGroups.length} training groups / ${choice.tests.length} test levels')
                          ].join('  ·  ')),
                          for (final message in choice.warnings)
                            Text(message,
                                style: TextStyle(
                                    color:
                                        Theme.of(context).colorScheme.error)),
                          const Divider(),
                          if (ordered.isEmpty)
                            Text(t('尚未选择样品', 'No files selected'))
                          else
                            SizedBox(
                                height: MediaQuery.sizeOf(context).height * .37,
                                child: ListView.builder(
                                    itemCount: ordered.length,
                                    itemBuilder: (_, index) {
                                      final file = ordered[index];
                                      final String id = file['id'];
                                      final issue = choice.issues[id];
                                      final role = choice.roles[id];
                                      final hash = '${file['sha256'] ?? ''}';
                                      return ListTile(
                                          dense: true,
                                          contentPadding: EdgeInsets.zero,
                                          title: Text(
                                              '${choice.labels[role]}  ·  ${file["name"]}'),
                                          subtitle: Text(
                                              [
                                                if (issue != null)
                                                  issue.message,
                                                if (choice.pls)
                                                  choice.groups![id] ?? '—',
                                                if (['qc', 'standard', 'test']
                                                    .contains(role))
                                                  '${choice.levels[id] ?? "—"} ${choice.settings["unit"] ?? ""}',
                                                if (hash.isNotEmpty)
                                                  hash.substring(0,
                                                      hash.length.clamp(0, 12)),
                                              ].join(' · '),
                                              style: TextStyle(
                                                  color: issue == null
                                                      ? null
                                                      : Theme.of(context)
                                                          .colorScheme
                                                          .error)),
                                          trailing:
                                              const Icon(Icons.chevron_right),
                                          onTap: () =>
                                              Navigator.pop(context, id));
                                    })),
                        ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: Text(t('关闭', 'Close')))
                ]));
    if (context.mounted && id != null)
      locate(id, choice.issues[id]?.field ?? 'role-$id');
  }

  @override
  Widget build(BuildContext context) {
    final t = choice.t, errors = choice.issues.length + choice.warnings.length;
    final text = '${choice.summary}  ·  ${choice.span}';
    return Row(children: [
      Expanded(
          child: Tooltip(
              message: text,
              child: Text(text,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall))),
      TextButton.icon(
          key: const ValueKey('model-checks'),
          onPressed: () => _inspect(context),
          icon: Icon(errors > 0 ? Icons.warning_amber_rounded : Icons.checklist,
              size: 17,
              color: errors > 0 ? Theme.of(context).colorScheme.error : null),
          label: Text(errors == 0
              ? t('核对分配', 'Review')
              : t('核对 $errors 项', 'Review $errors')))
    ]);
  }
}

/// At high display scaling the full-height list would lose its viewport to
/// the fixed search and confirmation rows. Preserve lazy construction while
/// letting the entire panel scroll on these displays.
class ModelSamples extends StatelessWidget {
  const ModelSamples(
      {super.key,
      required this.summary,
      required this.files,
      required this.filter,
      required this.confirm,
      required this.revision});
  final Widget summary, filter, confirm;
  final ListView files;
  final int revision;

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        if (box.maxHeight < 285 || box.maxWidth < 470) {
          return CustomScrollView(key: ValueKey(revision), slivers: [
            SliverToBoxAdapter(child: summary),
            SliverToBoxAdapter(child: filter),
            SliverList(delegate: files.childrenDelegate),
            SliverToBoxAdapter(child: confirm),
          ]);
        }
        return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [summary, Expanded(child: files), filter, confirm]);
      });
}
