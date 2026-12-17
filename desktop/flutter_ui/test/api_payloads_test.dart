import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/api_payloads.dart';

void main() {
  group('分析工具请求', () {
    test('每个工具都带 name', () {
      for (final n in analysisToolNames) {
        final c = toolCall(n);
        expect(c.path, '/api/tool');
        expect(c.query['name'], n);
      }
    });

    test('空参数不发送（后端会当成空路径报错）', () {
      final c = toolCall('quant');
      expect(c.query.containsKey('cal'), isFalse);
      expect(c.url, '/api/tool?name=quant');
    });

    test('定量带标定路径', () {
      final c = toolCall('quant', cal: ' C:/data/cal.csv ');
      expect(c.query['cal'], 'C:/data/cal.csv');
      expect(c.url, contains('cal=C%3A%2Fdata%2Fcal.csv'));
    });

    test('谱段替换带 lo/hi', () {
      final c = toolCall('replace', lo: '400', hi: '500');
      expect(c.query['lo'], '400');
      expect(c.query['hi'], '500');
      expect(c.url, '/api/tool?hi=500&lo=400&name=replace');
    });

    test('峰位检索带 table', () {
      final c = toolCall('peak_search', table: 'C:/ref.csv');
      expect(c.query['table'], 'C:/ref.csv');
    });

    test('峰位表与报告端点', () {
      expect(peaksCall().url, '/api/peaks');
      expect(reportCall().url, '/api/report?fmt=html');
    });

    test('分峰拟合用后端认的参数（lo/hi/n/share，不是 peaks）', () {
      final c = fitCall(lo: 200, hi: 800, n: 5, share: true);
      expect(c.path, '/api/fit');
      expect(c.query.containsKey('peaks'), isFalse);
      expect(c.query['n'], '5');
      expect(c.query['lo'], '200.0');
      expect(c.query['hi'], '800.0');
      expect(c.query['share'], '1');
    });

    test('分峰不传区间时只带峰数', () {
      expect(fitCall().url, '/api/fit?n=4');
    });
  });

  group('结构编辑请求体', () {
    test('改元素只带 index 与 element', () {
      final b = editBody('set_element', index: 7, element: 'Mg');
      expect(b['op'], 'set_element');
      expect(b['index'], 7);
      expect(b['element'], 'Mg');
      expect(b.containsKey('x'), isFalse);
      expect(b.containsKey('a'), isFalse);
    });

    test('移动带三个坐标', () {
      final b = editBody('move', index: 2, x: 0.1, y: 0.2, z: 0.3);
      expect([b['x'], b['y'], b['z']], [0.1, 0.2, 0.3]);
    });

    test('超胞带 a/b/c', () {
      final b = editBody('supercell', a: 2, b: 1, c: 3);
      expect([b['a'], b['b'], b['c']], [2, 1, 3]);
      expect(b.containsKey('index'), isFalse);
    });

    test('加原子带元素与坐标', () {
      final b = editBody('add', element: 'Si', x: 0.5, y: 0.5, z: 0.5);
      expect(b['element'], 'Si');
      expect(b['x'], 0.5);
    });
  });

  group('分析页动作表', () {
    test('每个动作都有不重复的标题', () {
      final acts = buildAnalysisActions();
      final labels = acts.map((a) => a.label).toList();
      expect(labels.length, 14);
      expect(labels.toSet().length, labels.length, reason: '标题不能重复');
    });

    test('除特殊动作外都发到已知端点', () {
      const known = {
        '/api/fit',
        '/api/peaks',
        '/api/tool',
        '/api/report',
      };
      for (final a in buildAnalysisActions()) {
        expect(known.contains(a.call().path), isTrue,
            reason: a.label + ' 发到了未知端点 ' + a.call().path);
      }
    });

    test('对选区拟合带选区，普通拟合不带', () {
      final acts = buildAnalysisActions(selLo: 400, selHi: 600, n: 3);
      final sel = acts.firstWhere((a) => a.label == '对选区拟合').call();
      expect(sel.query['lo'], '400.0');
      expect(sel.query['hi'], '600.0');
      expect(sel.query['n'], '3');

      final plain = acts.firstWhere((a) => a.label == '分峰拟合').call();
      expect(plain.query.containsKey('lo'), isFalse);
      expect(plain.query['n'], '3');
    });

    test('参数透传到对应动作', () {
      final acts = buildAnalysisActions(cal: 'C:/cal.csv', table: 'C:/ref.csv',
          lo: '400', hi: '500');
      expect(acts.firstWhere((a) => a.label == '定量标定').call().query['cal'],
          'C:/cal.csv');
      expect(acts.firstWhere((a) => a.label == '峰位检索').call().query['table'],
          'C:/ref.csv');
      final rep = acts.firstWhere((a) => a.label == '谱段替换').call();
      expect(rep.query['lo'], '400');
      expect(rep.query['hi'], '500');
    });

    test('每次调用都是独立的 ToolCall（不会被上次参数污染）', () {
      final acts = buildAnalysisActions(lo: '1', hi: '2');
      final a = acts.firstWhere((x) => x.label == '谱段替换');
      final first = a.call();
      final second = a.call();
      expect(identical(first, second), isFalse);
      expect(second.query['lo'], '1');
    });
  });

  group('结构页编辑动作表', () {
    test('八个动作都在，标题不重复', () {
      final acts = buildEditActions();
      expect(acts.length, 8);
      final labels = acts.map((a) => a.label).toList();
      expect(labels,
          ['应用元素', '删除', '移动', '加原子', '重建键', '超胞',
           '重置编辑', '重建结构索引']);
      expect(labels.toSet().length, labels.length);
    });

    test('需要选中的动作被正确标记', () {
      final acts = buildEditActions();
      final need = acts.where((a) => a.needsSelection).map((a) => a.label).toSet();
      expect(need, {'应用元素', '删除', '移动'});
    });

    test('选中原子时请求体带 index', () {
      final acts = buildEditActions(index: 7, element: 'Mg');
      final set = acts.firstWhere((a) => a.label == '应用元素').body();
      expect(set['op'], 'set_element');
      expect(set['index'], 7);
      expect(set['element'], 'Mg');
    });

    test('没选中时请求体不带 index（由界面拦住）', () {
      final acts = buildEditActions();
      final set = acts.firstWhere((a) => a.label == '应用元素').body();
      expect(set.containsKey('index'), isFalse);
    });

    test('超胞带 a/b/c，坐标不参与', () {
      final acts = buildEditActions(a: 2, b: 3, c: 1);
      final sc = acts.firstWhere((x) => x.label == '超胞').body();
      expect([sc['a'], sc['b'], sc['c']], [2, 3, 1]);
      expect(sc.containsKey('x'), isFalse);
    });

    test('加原子带元素与坐标', () {
      final acts = buildEditActions(element: 'O', x: 0.1, y: 0.2, z: 0.3);
      final add = acts.firstWhere((x) => x.label == '加原子').body();
      expect(add['element'], 'O');
      expect([add['x'], add['y'], add['z']], [0.1, 0.2, 0.3]);
      expect(add.containsKey('index'), isFalse);
    });

    test('画布尺寸透传到每个请求体（重置动作没有请求体，跳过）', () {
      final acts = buildEditActions(w: 800, h: 600);
      for (final a in acts.where((x) =>
          x.label != '重置编辑' && x.label != '重建结构索引')) {
        expect(a.body()['w'], 800, reason: a.label);
        expect(a.body()['h'], 600, reason: a.label);
      }
    });

    test('重置编辑走 /api/structure/reset，且不需要选原子', () {
      final acts = buildEditActions();
      final reset = acts.firstWhere((a) => a.label == '重置编辑');
      expect(reset.url, '/api/structure/reset');
      expect(reset.needsSelection, isFalse);
      expect(reset.body(), isEmpty);
    });

    test('其余动作都走 /api/structure/edit', () {
      // 这两个是独立端点，不走 edit
      const special = {'重置编辑', '重建结构索引'};
      for (final a in buildEditActions()) {
        if (special.contains(a.label)) continue;
        expect(a.url, '/api/structure/edit', reason: a.label);
      }
    });

  });

  group('导出动作表', () {
    test('十个动作分三组，标题不重复', () {
      final acts = buildExportActions();
      expect(acts.length, 10);
      expect(acts.map((a) => a.group).toSet(), {'曲线', '表格', '分子'});
      final labels = acts.map((a) => a.label).toList();
      expect(labels.toSet().length, labels.length);
    });

    test('曲线导出一律带 save=1（否则只回字节不落盘）', () {
      for (final a in buildExportActions().where((x) => x.group == '曲线')) {
        expect(a.url, contains('save=1'), reason: a.label);
        expect(a.url, startsWith('/api/export?fmt='));
      }
    });

    test('导出点击时绑定新输入，保留格式与行数，特殊字符只编码一次', () {
      const path = 'F:/样品/a+b #2.csv';
      const smiles = '[NH4+].[Cl-]';
      final actions = buildExportActions(tablePath: 'old.csv', smiles: 'CCO', rows: 17);
      for (final a in actions) {
        final value = a.group == '分子' ? smiles : path;
        final uri = Uri.parse(a.withInput(value));
        final q = uri.queryParameters;
        expect(q['fmt'], a.format);
        expect(a.format, isNotEmpty);
        expect(uri.path, Uri.parse(a.url).path);
        if (a.group == '表格') {
          expect(q['path'], path);
          expect(q['rows'], '17');
        } else {
          expect(q['save'], '1');
          expect(q[a.group == '分子' ? 'smiles' : 'expected'], value);
        }
      }
    });

    test('表格导出带 fmt 与可还原的路径', () {
      final src = 'F:/数据/a b.csv';
      final acts = buildExportActions(tablePath: src, rows: 20);
      final tex = acts.firstWhere((a) => a.label == '导出 LaTeX').url;
      expect(tex, contains('fmt=latex'));
      expect(tex, contains('rows=20'));
      // 空格在 query 里可以是 + 或 %20，关键是解码回原路径
      final q = Uri.parse(tex).queryParameters['path'];
      expect(q, src, reason: '路径要能原样还原');
    });

    test('分子导出带 SMILES 与格式', () {
      final acts = buildExportActions(smiles: 'c1ccccc1');
      final svg = acts.firstWhere((a) => a.label == '保存 SVG').url;
      expect(svg, contains('fmt=svg'));
      expect(svg, contains('smiles=c1ccccc1'));
      expect(svg, contains('save=1'));
    });
  });

  group('检索页动作表', () {
    test('四个动作两组，标题不重复', () {
      final acts = buildSearchActions();
      expect(acts.length, 4);
      expect(acts.map((a) => a.group).toSet(), {'矿物', 'RRUFF'});
      final labels = acts.map((a) => a.label).toList();
      expect(labels.toSet().length, labels.length);
    });

    test('导入必须带 export=1（否则只检索不入库）', () {
      final a = buildSearchActions(rruff: 'quartz')
          .firstWhere((x) => x.label == '导入到参考谱库');
      expect(a.url, contains('export=1'));
      expect(a.url, contains('q=quartz'));
    });

    test('空白输入不产生空 q 参数', () {
      final acts = buildSearchActions(mineral: '  ', rruff: '');
      expect(acts.firstWhere((a) => a.label == '矿物检索').url, '/api/mineral?q=');
      // 数据包清单永远不带 q
      expect(acts.firstWhere((a) => a.label == '数据包清单').url, '/api/rruff');
    });

    test('中文矿物名会被转义', () {
      final a = buildSearchActions(mineral: '石英').first;
      expect(a.url, contains('%E7%9F%B3%E8%8B%B1'));
    });
  });

  group('文件页动作表', () {
    test('五个动作，方法类型正确', () {
      final acts = buildFileActions();
      expect(acts.length, 5);
      final byLabel = {for (final a in acts) a.label: a};
      expect(byLabel['最近打开']!.url, '/api/recent');
      expect(byLabel['数据文件夹']!.url, '/api/openfolder?which=data');
      expect(byLabel['说明书']!.url, '/api/manual');
      expect(byLabel['报告文件夹']!.url, '/api/openfolder?which=report');
      expect(byLabel['清空列表']!.url, '/api/clear');
      expect(byLabel['清空列表']!.method, 'POST');
      expect(byLabel['最近打开']!.method, 'GET');
    });

    test('标题不重复', () {
      final labels = buildFileActions().map((a) => a.label).toList();
      expect(labels.toSet().length, labels.length);
    });
  });

  group('数据包管理动作', () {
    test('四个动作，删除必须带 confirm=1', () {
      final acts = buildPackActions(key: 'excellent_oriented');
      expect(acts.length, 4);
      final byLabel = {for (final a in acts) a.label: a};
      expect(byLabel['删除数据包']!.url, contains('confirm=1'));
      expect(byLabel['删除数据包']!.url, contains('key=excellent_oriented'));
      expect(byLabel['重建索引']!.url, '/api/rruff/packs?op=rebuild');
      expect(byLabel['数据包清单']!.url, '/api/rruff/packs?op=list');
    });

    test('key 里有特殊字符会被转义（解回来是原文）', () {
      final a = buildPackActions(key: 'a b').firstWhere((x) => x.label == '下载数据包');
      // query 里的空格可以是 + 或 %20，关键是解码回原值
      expect(Uri.parse(a.url).queryParameters['key'], 'a b');
    });
  });
}
