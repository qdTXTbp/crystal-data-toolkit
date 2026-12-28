/// Markdown projection of the runtime registry, with fixed historical routes
/// from v5.1.0. Regenerate with the targeted test described in the document.
library;

import 'package:crystal_ui/ui/command_registry.dart';

// Historical locations only. No command key or condition is defined here.
String _oldRoute(String id) => switch (id) {
      'home' => '任一步骤 › 科研工作台',
      'learn' => '顶部 › 学习中心',
      'import' || 'data' || 'cif' || 'inbox' => '导入 › 任务条',
      'table' || 'preprocess' || 'batch' => '处理 › 任务条',
      'quick' || 'stats' || 'workflow' || 'library' => '分析 › 任务条',
      'plot' || 'structure' || 'panels' || 'publication' => '制图 › 任务条',
      'report' || 'outputs' || 'spectrumReport' || 'assistant' => '报告 › 任务条',
      'crystal' || 'section' || 'xrd' || 'index' || 'lattice' => '晶体与 XRD › 工具',
      'peaks' || 'fit' || 'quant' || 'pls' => '光谱分析 › 工具',
      'observe' || 'micro' || 'compare' || 'color' => '宝石观察 › 工具',
      'open' => '全部任务 › 打开原件绘图',
      'command.search' => '顶部 › 搜索工具',
      'sample.new' || 'sample.resume' => '样品页 › 样品选择',
      'sample.tasks' || 'sample.importPhoto' => '5.2 新入口',
      'sample.backup' ||
      'sample.restore' ||
      'sample.diagnostics' ||
      'peak.library' =>
        '样品库管理 › 菜单',
      'source' => '文档 › 原始数据',
      'source.reread' => '原件 › 属性',
      'cell' ||
      'sites' ||
      'simulate' ||
      'xrd.compare' ||
      'absorption' ||
      'baselines' =>
        '原件 › 分析并记录',
      'spectrum.continuePeaks' || 'spectrum.continueFit' => '预处理结果 › 用处理谱继续',
      'result.methodJson' || 'result.methodOriginal' => '仪器方法记录 › 导出',
      'spectrum.advancedFit' ||
      'spectrum.advancedPeaks' ||
      'spectrum.advancedPreprocess' =>
        '原件 › 分析并记录',
      'spectral_stats' ||
      'joint_fit' ||
      'paper_table' ||
      'absorption_bands' ||
      'xrd.annotate' ||
      'xrd.difference' =>
        '结果 › 图与分析',
      'rruff' || 'rod' => '检索页 › 搜索',
      'files' || 'terms' => '命令面板',
      'quick.fitRange' || 'quick.peaks' || 'quick.subtract_k' => '分析页 › 工具',
      'quick.export.cif' ||
      'quick.export.html' ||
      'quick.xrdCompare' ||
      'quick.snapshot' =>
        '结构页 › 工具',
      'quick.molecule' => '绘图页 › 分子结构图',
      'quick.peakTable' || 'quick.archive' => '快速文件 › 操作',
      'mcp' ||
      'components' ||
      'setup' ||
      'protect' ||
      'data.root' ||
      'health' ||
      'updates' ||
      'manual' ||
      'theme' ||
      'data.folder' =>
        '工具与设置或命令面板',
      _ when id.startsWith('example.') => '示例与操作指南',
      _ when id.startsWith('spectrum.') => '5.2 新入口',
      _ when id.startsWith('doc.') => '文档栏 › 文档与布局',
      _ when id.startsWith('quick.') => '快速区 › 命令面板',
      _ when id.startsWith('result.') => '结果 › 图与分析',
      _ => '样品页 › 全部样品工具',
    };

String _safe(String value) =>
    value.replaceAll('|', r'\|').replaceAll('\n', ' ');
String _shortcut(String value) => value.isEmpty ? '—' : '`$value`';

/// Write exact stable anchors so help paths do not depend on a Markdown
/// renderer's heading normalization, especially for mixed-case legacy IDs.
String commandCatalog() {
  final nested = commandRegistry.expand((c) => c.steps).length;
  final out = StringBuffer();
  void line([String s = '']) => out.writeln(s);
  line('# Crystal 5.2.3 命令目录');
  line();
  line(
      '由 [Dart 注册表](../flutter_ui/lib/ui/command_registry.dart) 生成。共 ${commandRegistry.length} 个主命令、$nested 项编辑器内操作。每个主命令只有一个主要归属。');
  line();
  line('## 怎么找');
  line();
  line('用 `Ctrl+K` 搜索中文、英文、历史名称、关键词或稳定 ID。'
      '子操作搜索会定位到所属编辑器，需在该编辑器内选择实际对象。'
      '固定或最近使用不会改变命令的主要归属。');
  line();
  for (final area in commandAreas.keys) {
    final commands = commandRegistry.where((c) => c.area == area);
    line(
        '- [${commands.first.areaLabel(false)}](#area-$area) · ${commands.length} 项');
  }
  line('- [编辑器内操作与局部快捷键](#editor-actions)');
  line('- [5.1.0 入口与迁移说明](#baseline)');
  line('- [输入与禁用示例](#requirements)');
  line();
  line('<a id="baseline"></a>');
  line('## 5.1.0 入口与迁移说明');
  line();
  line('历史基线为 `v5.1.0`（`a5451a3`）。旧入口深度按该版本源码中的菜单关系记录。'
      '列出的是可复查路径，未计入打开样品、选择文件、滚动或对话框内的步骤。'
      '点击次数、耗时、误操作和 Windows 截图需另查实机记录。');
  line();
  line('| 基线源码（`desktop/flutter_ui/lib`） | 入口 | 源码观察 |');
  line('| --- | --- | --- |');
  line(
      '| `ui/research_navigation.dart:22–82` | 35 个任务 | 五个步骤加三组可折叠专业入口。已展开时点一次，切换步骤或展开菜单后再点一次。全部任务也可访问。 |');
  line(
      '| `main.dart:4152–4246` | Ctrl+K | 读取上述任务、59 条静态标题及 3 个动态示例标题。包含同义别名，部分只在指定工作区出现。 |');
  line(
      '| `main.dart:2003–2006, 2091–2155` | 顶栏与快速文件 | 导入和搜索有全局键。快速区操作随当前标签与窗口宽度变化。 |');
  line(
      '| `ui/projects.dart:266–328, 2698–2945` | 样品页与原件 | 选原件后展开全部样品工具，部分操作再进入分析并记录。XRD 的找峰和拟合位于原件菜单。 |');
  line('| `ui/projects.dart:1966–2355` | 已归档结果 | 打开记录的图与分析页，按结果类型展示下一步。 |');
  line('| `ui/documents.dart:151–275` | 文档栏 | 文档快捷键在文本输入框中让位于编辑。 |');
  line(
      '| `ui/sheet_editor.dart:1096–1154`、`ui/tool_window_view.dart:323–326` | 独立编辑器 | 表格和编辑器的键位只在相应窗口或焦点有效。 |');
  line();
  line('旧 ID 按大小写精确识别。`compare` 是宝石联合对照，旧英文 `Compare` 是样品对照 `stats`。'
      '`XRD 模拟` 保留快速文件入口，样品归档分析使用 `simulate`。'
      '`导出 CSV` 是快速文件导出，`result.csv` 是结果表，`spectrum.export` 是当前版本或原件的选区导出。'
      '迁移收藏时保序去重，未知 ID 保留，无法唯一解析的名称不执行。');
  line();
  line('<a id="requirements"></a>');
  line('## 输入与禁用示例');
  line();
  line('主命令的可用性按当前可见对象判断。快速文件与后台样品分开，勾选集合与活动文档分开。'
      '权限、文件完整性、输入通道、实际单位、仪器条件、参考库状态和算法参数仍由工具及本机服务继续核验。'
      '下表由注册表的禁用判定生成。');
  line();
  line('| 操作 | 示例状态 | 提示与补救 |');
  line('| --- | --- | --- |');
  for (final (id, reason, ctx) in const [
    ('preprocess', '未打开样品', CommandContext()),
    (
      'peaks',
      '拉曼原谱标为 nm',
      CommandContext(sample: true, asset: {
        'kind': 'raman',
        'metadata': {'axis': 'nm'}
      })
    ),
    (
      'fit',
      '大型谱图',
      CommandContext(sample: true, asset: {
        'kind': 'ir',
        'metadata': {'large': true}
      })
    ),
    (
      'color',
      '反射率通道',
      CommandContext(sample: true, asset: {
        'kind': 'uvvis',
        'metadata': {
          'channels': ['%R']
        }
      })
    ),
    (
      'spectrum.archive',
      '当前草稿参数有变化',
      CommandContext(
          sample: true, asset: {'kind': 'raman'}, draft: true, canFreeze: false)
    ),
    (
      'spectrum.export',
      '有未归档预览',
      CommandContext(sample: true, asset: {'kind': 'raman'}, pending: true)
    ),
    (
      'spectrum.export',
      '历史版本仅存预览',
      CommandContext(
          sample: true,
          asset: {'kind': 'raman'},
          frozen: true,
          locked: true,
          exportable: false)
    ),
    (
      'spectrum.recipe',
      '只读历史版本',
      CommandContext(
          sample: true, asset: {'kind': 'raman'}, frozen: true, locked: true)
    ),
    ('quick.overlay', '只勾选一条', CommandContext(quick: true, checked: 1)),
    ('quick.subtract', '勾选三条', CommandContext(quick: true, checked: 3)),
    (
      'section',
      '已选精修交换 CIF',
      CommandContext(sample: true, asset: {'kind': 'gsas_cif'})
    ),
    (
      'micro',
      '观察记录无照片',
      CommandContext(sample: true, result: {'operation': 'gem', 'data': {}})
    ),
    (
      'result.predict',
      '重建质控不通过',
      CommandContext(sample: true, result: {
        'operation': 'quantitation',
        'data': {
          'quantitation': {
            'reconstruction': {'status': 'pass'},
            'qc_status': 'fail'
          }
        }
      })
    ),
  ]) {
    final c = commandById(id);
    line('| [${c.zh}](#cmd-$id) | $reason | ${_safe(c.disabled(ctx)!)} |');
  }
  line();
  for (final area in commandAreas.keys) {
    final commands = commandRegistry.where((c) => c.area == area);
    line('<a id="area-$area"></a>');
    line(
        '## ${commands.first.areaLabel(false)} · ${commands.first.areaLabel(true)}');
    line();
    for (final group in commands.map((c) => c.group).toSet()) {
      final items = commands.where((c) => c.group == group);
      if (items.first.groupLabel(false) != items.first.areaLabel(false)) {
        line(
            '### ${items.first.groupLabel(false)} · ${items.first.groupLabel(true)}');
        line();
      }
      line('| 名称与稳定 ID | 5.1.0 入口与兼容名 | 输入与单位 | 操作说明 | 快捷键 |');
      line('| --- | --- | --- | --- | --- |');
      for (final c in items) {
        final id = c.id;
        final names = c.aliases.where((a) {
          final terms = a.split(' · ');
          return terms.length != 2 ||
              !terms.every(
                  (s) => s == c.zh || s == c.en || c.aliases.contains(s));
        });
        final alias = names.isEmpty ? '' : '<br>${_safe(names.join(' / '))}';
        final units = c.units.isEmpty ? '' : '<br>${c.units}';
        final more = c.steps.isEmpty ? '' : '<br>[窗口内操作](#steps-$id)';
        line(
            '| <a id="cmd-$id"></a>**${c.zh}** · ${c.en}<br>`$id` | ${_oldRoute(id)}$alias | ${c.target}$units | ${_safe(c.help)}$more | ${_shortcut(c.shortcut)} |');
      }
      line();
    }
  }
  line('<a id="editor-actions"></a>');
  line('## 编辑器内操作与局部快捷键');
  line();
  line('各项的父命令负责打开工作区，具体选择、编辑、确认和保存由相应窗口处理。'
      '例如表格 Ctrl+S 保存派生版本，独立编辑器 Ctrl+W 触发关闭确认。'
      '同一键位在主窗口与编辑器中可有不同作用。');
  line();
  for (final c in commandRegistry.where((c) => c.steps.isNotEmpty)) {
    line('<a id="steps-${c.id}"></a>');
    line('### [${c.zh}](#cmd-${c.id})');
    line();
    line('| 操作与局部 ID | 前提或路径 | 窗口内快捷键 |');
    line('| --- | --- | --- |');
    for (final s in c.steps) {
      line(
          '| ${s.zh} · ${s.en}<br>`${s.id}` | ${_safe(s.hint)} | ${_shortcut(s.shortcut)} |');
    }
    line();
  }
  line('## 维护与验证');
  line();
  line(
      '每个主命令对应 [command_registry_test.dart](../flutter_ui/test/command_registry_test.dart) 中的 `registry/<稳定 ID>`，'
      '覆盖名称、搜索、编辑器子项、快捷键、可用上下文与禁用原因。'
      '另有 5.1.0 旧任务、命令面板与常用控件的独立快照，命令目录排序、输入条件边界与文档一致性断言。'
      '入口和补救路径可查阅[命令入口验收](命令入口验收-v5.2.3.md)。'
      '这些检查不代表已实机操作所有按钮，亦不替代独立科学验证。');
  line();
  line(
      '在 `desktop/flutter_ui` 运行 `flutter --no-version-check test --no-pub test/command_registry_test.dart`。'
      '仅在有意更新目录时加入 `--dart-define=UPDATE_COMMAND_CATALOG=true`，'
      '由 [生成器](../flutter_ui/tool/command_catalog.dart) 根据运行时定义重写本文。');
  return out.toString();
}
