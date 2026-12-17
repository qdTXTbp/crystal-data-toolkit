/// 分析页每个按钮对应的请求（纯数据，便于单测）。
///
/// 之前每个按钮直接写 `_runTool('/api/tool', {'name': ...})`，参数散在界面里：
/// 想验证"点这个按钮到底发了什么请求"只能靠肉眼看网络。抽成这里之后可以断言。
library;

class ToolCall {
  const ToolCall(this.path, this.query);
  final String path;
  final Map<String, String> query;

  /// 拼成实际请求的相对地址（参数按 key 排序，便于比较和缓存）。
  String get url {
    if (query.isEmpty) return path;
    final keys = query.keys.toList()..sort();
    final qs = keys
        .map((k) => '$k=${Uri.encodeQueryComponent(query[k]!)}')
        .join('&');
    return '$path?$qs';
  }

  @override
  String toString() => url;
}

/// 分析工具（/api/tool 的 name 取值）。
const List<String> analysisToolNames = [
  'cluster',
  'map',
  'overlay',
  'grid',
  'identify',
  'pair',
  'quant',
  'peak_search',
  'subtract_k',
  'replace',
];

/// 构造分析工具的调用；空参数会被丢掉（不要把空串发给后端，
/// 后端会当成"给了一个空路径"而报错）。
ToolCall toolCall(
  String name, {
  String cal = '',
  String table = '',
  String lo = '',
  String hi = '',
  String y = '',
}) {
  final q = <String, String>{'name': name};
  if (cal.trim().isNotEmpty) q['cal'] = cal.trim();
  if (table.trim().isNotEmpty) q['table'] = table.trim();
  if (lo.trim().isNotEmpty) q['lo'] = lo.trim();
  if (hi.trim().isNotEmpty) q['hi'] = hi.trim();
  if (y.trim().isNotEmpty) q['y'] = y.trim();
  return ToolCall('/api/tool', q);
}

/// 本地 RRUFF 数据包检索（离线，数据在 工具数据/RRUFF数据包）。
ToolCall rruffCall(String query, {bool export = false, bool packagesOnly = false}) {
  final q = <String, String>{};
  if (!packagesOnly && query.trim().isNotEmpty) q['q'] = query.trim();
  if (export) q['export'] = '1';
  return ToolCall('/api/rruff', q);
}

/// 把用户框选的两个端点整理成 [小, 大]。反着拖也一样能用。
List<double> orderedRange(double a, double b) =>
    a <= b ? [a, b] : [b, a];

/// 分峰拟合：区间 + 峰数上限 + 是否共享半高宽。
///
/// 后端 /api/analysis/fit 的参数是 lo / hi / n / share —— 界面之前发的是
/// peaks=6，后端根本不认，等于永远按默认 4 峰拟合。
ToolCall fitCall({double? lo, double? hi, int n = 4, bool share = false}) {
  final q = <String, String>{'n': '$n'};
  if (lo != null) q['lo'] = lo.toString();
  if (hi != null) q['hi'] = hi.toString();
  if (share) q['share'] = '1';
  return ToolCall('/api/fit', q);
}
ToolCall peaksCall() => const ToolCall('/api/peaks', {});
ToolCall reportCall({String fmt = 'html'}) =>
    ToolCall('/api/report', {'fmt': fmt});

/// 结构编辑的请求体（POST /api/structure/edit）。
Map<String, dynamic> editBody(
  String op, {
  int? index,
  String? element,
  double? x,
  double? y,
  double? z,
  int a = 1,
  int b = 1,
  int c = 1,
  int w = 900,
  int h = 700,
}) {
  final body = <String, dynamic>{'op': op, 'w': w, 'h': h};
  if (index != null) body['index'] = index;
  if (element != null) body['element'] = element;
  if (x != null) body['x'] = x;
  if (y != null) body['y'] = y;
  if (z != null) body['z'] = z;
  if (op == 'supercell') {
    body['a'] = a;
    body['b'] = b;
    body['c'] = c;
  }
  return body;
}
/// 分析页的一个按钮：标题 + 点下去要发的请求。
///
/// 把"按钮"和"请求"绑成一个列表，界面直接遍历它生成按钮 ——
/// 这样**不存在"列表里有、界面上没有"或"界面接了别的端点"的偏差**，
/// 测试也只需断言这个列表（纯数据，不依赖界面）。
class AnalysisAction {
  const AnalysisAction(this.label, this.call);
  final String label;
  final ToolCall Function() call;
}

/// 分析页的全部动作（顺序即界面顺序）。
///
/// [sel] 是光谱图上框选的区间；有选区时"对选区拟合"用它。
List<AnalysisAction> buildAnalysisActions({
  double? selLo,
  double? selHi,
  String cal = '',
  String table = '',
  String lo = '',
  String hi = '',
  int n = 4,
  bool share = false,
}) {
  return [
    AnalysisAction('对选区拟合',
        () => fitCall(lo: selLo, hi: selHi, n: n, share: share)),
    AnalysisAction('分峰拟合', () => fitCall(lo: null, hi: null, n: n, share: share)),
    AnalysisAction('峰位表', peaksCall),
    AnalysisAction('聚类 + 主成分', () => toolCall('cluster')),
    AnalysisAction('二维成像热图', () => toolCall('map')),
    AnalysisAction('多数据图叠加', () => toolCall('overlay')),
    AnalysisAction('拼版 A/B/C', () => toolCall('grid')),
    AnalysisAction('定性鉴定', () => toolCall('identify')),
    AnalysisAction('配对比较', () => toolCall('pair')),
    AnalysisAction('定量标定', () => toolCall('quant', cal: cal)),
    AnalysisAction('峰位检索', () => toolCall('peak_search', table: table)),
    AnalysisAction('交互相减', () => toolCall('subtract_k')),
    AnalysisAction('谱段替换', () => toolCall('replace', lo: lo, hi: hi)),
    AnalysisAction('导出报告', () => reportCall()),
  ];
}
/// 结构页的一个编辑动作：标题 + 请求体构造 + 是否必须先选原子。
class EditAction {
  const EditAction(this.label, this.body,
      {this.needsSelection = false, this.url = '/api/structure/edit'});
  final String label;
  final Map<String, dynamic> Function() body;
  final bool needsSelection;

  /// 少数动作不在 /api/structure/edit 上（比如"重置"走 /reset）。
  final String url;
}

/// 结构页的编辑按钮（顺序即界面顺序）。
///
/// 坐标与元素来自右栏输入框，[index] 是点选中的原子（可能为 null）。
List<EditAction> buildEditActions({
  int? index,
  String element = 'Si',
  double x = 0,
  double y = 0,
  double z = 0,
  int a = 1,
  int b = 1,
  int c = 1,
  int w = 900,
  int h = 700,
}) {
  return [
    EditAction('应用元素',
        () => editBody('set_element', index: index, element: element, w: w, h: h),
        needsSelection: true),
    EditAction('删除', () => editBody('delete', index: index, w: w, h: h),
        needsSelection: true),
    EditAction('移动',
        () => editBody('move', index: index, x: x, y: y, z: z, w: w, h: h),
        needsSelection: true),
    EditAction('加原子',
        () => editBody('add', element: element, x: x, y: y, z: z, w: w, h: h)),
    EditAction('重建键', () => editBody('rebond', w: w, h: h)),
    EditAction('超胞', () => editBody('supercell', a: a, b: b, c: c, w: w, h: h)),
    EditAction('重置编辑', () => const <String, dynamic>{},
        url: '/api/structure/reset'),
    // 结构库索引是增量写的，旧版可能把 data_global 当矿物名；
    // 提供一键重建（Tkinter 版结构页有这条入口）。
    EditAction('重建结构索引', () => const <String, dynamic>{},
        url: '/api/structure/reindex'),
  ];
}
/// 绘图 / 导出页的一个动作。
class ExportAction {
  const ExportAction(this.label, this.group, this.url);
  final String label;
  final String group; // 曲线 / 表格 / 分子
  final String url;

  String get format => Uri.parse(url).queryParameters['fmt']!;

  /// 在点击时绑定当前输入，避免沿用上次构建按钮时的文件或 SMILES。
  String withInput(String value) {
    final uri = Uri.parse(url);
    final key = switch (group) {
      '分子' => 'smiles',
      '表格' => 'path',
      '曲线' => 'expected',
      _ => throw StateError('未知导出类型 $group'),
    };
    return uri.replace(queryParameters: {...uri.queryParameters, key: value}).toString();
  }
}

/// 全部导出动作（顺序即界面顺序）。
///
/// 之前这些按钮与路径都是手写的：改一个参数要全改一遍，还容易漏掉 save=1。
List<ExportAction> buildExportActions({
  String tablePath = '',
  String smiles = '',
  int rows = 80,
}) {
  final enc = Uri.encodeQueryComponent;
  return [
    const ExportAction('PNG', '曲线', '/api/export?fmt=png&save=1'),
    const ExportAction('SVG', '曲线', '/api/export?fmt=svg&save=1'),
    const ExportAction('PDF', '曲线', '/api/export?fmt=pdf&save=1'),
    const ExportAction('CSV', '曲线', '/api/export?fmt=csv&save=1'),
    const ExportAction('峰表', '曲线', '/api/export?fmt=peaks&save=1'),
    ExportAction('导出 LaTeX', '表格',
        '/api/table/export?fmt=latex&rows=' + rows.toString() + '&path=' + enc(tablePath)),
    ExportAction('导出 Markdown', '表格',
        '/api/table/export?fmt=markdown&rows=' + rows.toString() + '&path=' + enc(tablePath)),
    ExportAction('导出 HTML', '表格',
        '/api/table/export?fmt=html&rows=' + rows.toString() + '&path=' + enc(tablePath)),
    ExportAction('保存 PNG', '分子',
        '/api/molecule?save=1&fmt=png&name=molecule&smiles=' + enc(smiles)),
    ExportAction('保存 SVG', '分子',
        '/api/molecule?save=1&fmt=svg&name=molecule&smiles=' + enc(smiles)),
  ];
}
/// 检索页的一个动作（GET URL）。
class SearchAction {
  const SearchAction(this.label, this.group, this.url);
  final String label;
  final String group; // 矿物 / RRUFF
  final String url;
}

/// 检索页的全部动作。
///
/// 之前是四个按钮各自手写 URL，改一个参数要翻四处；现在集中在这里，
/// 测试也能直接断言"导入"一定带 export=1（漏了它只会检索、不会入库）。
List<SearchAction> buildSearchActions({
  String mineral = '',
  String rruff = '',
}) {
  final enc = Uri.encodeQueryComponent;
  final m = mineral.trim();
  final r = rruff.trim();
  return [
    SearchAction('矿物检索', '矿物', '/api/mineral?q=' + enc(m)),
    SearchAction('RRUFF 检索', 'RRUFF', '/api/rruff?q=' + enc(r)),
    SearchAction('数据包清单', 'RRUFF', '/api/rruff'),
    SearchAction('导入到参考谱库', 'RRUFF', '/api/rruff?q=' + enc(r) + '&export=1'),
  ];
}


/// 文件页的一个动作。
class FileAction {
  const FileAction(this.label, this.url, {this.method = 'GET'});
  final String label;
  final String url;
  final String method; // GET / POST
}

/// 文件页里"点一下就打一个请求"的动作。
///
/// 导入文件、批处理这类需要两步（选文件 → 加入列表）的仍由界面自己处理，
/// 但最近打开、数据文件夹、说明书、清空列表都能收敛成一条 URL，便于测试。
List<FileAction> buildFileActions() {
  return const [
    FileAction('最近打开', '/api/recent'),
    FileAction('数据文件夹', '/api/openfolder?which=data'),
    FileAction('报告文件夹', '/api/openfolder?which=report'),
    FileAction('说明书', '/api/manual'),
    FileAction('清空列表', '/api/clear', method: 'POST'),
  ];
}


/// RRUFF 数据包管理动作（全部本地操作，不需要外网）。
///
/// 下载也在这里：复用 jws2csv.rruff_download，网络不通时后端会把原工具的
/// 错误原样返回，界面照实显示。
List<FileAction> buildPackActions({String key = ''}) {
  final enc = Uri.encodeQueryComponent;
  final k = key.trim();
  return [
    const FileAction('数据包清单', '/api/rruff/packs?op=list'),
    const FileAction('重建索引', '/api/rruff/packs?op=rebuild'),
    FileAction('下载数据包', '/api/rruff/packs?op=download&key=' + enc(k)),
    FileAction('删除数据包', '/api/rruff/packs?op=delete&confirm=1&key=' + enc(k)),
  ];
}
