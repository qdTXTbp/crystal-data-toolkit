import 'dart:math' as math;
import 'package:flutter/material.dart';

/// Short prediction tasks using fixed, local examples. No project mutations.
class LessonModel extends StatefulWidget {
  const LessonModel({super.key, required this.lesson});
  final String lesson;
  @override
  State<LessonModel> createState() => _LessonModelState();
}

class _LessonModelState extends State<LessonModel> {
  int selection = -1;
  double? setting;
  Widget slider(
      double min, double max, int divisions, double value, String label) {
    return Slider(
        min: min,
        max: max,
        divisions: divisions,
        value: value,
        label: label,
        onChanged: (v) => setState(() => setting = v));
  }

  Widget choices(List<String> items, int active) => Wrap(spacing: 8, children: [
        for (final e in items.asMap().entries)
          ChoiceChip(
              selected: active == e.key,
              label: Text(e.value),
              onSelected: (_) => setState(() => selection = e.key))
      ]);
  Widget card(String title, Widget controls, String feedback) {
    final colors = Theme.of(context).colorScheme;
    return Card.outlined(
        margin: EdgeInsets.zero,
        child: Padding(
            padding: const EdgeInsets.all(14),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(
                    child: Text('动手试一试　$title',
                        style: const TextStyle(fontWeight: FontWeight.w700))),
                IconButton(
                    tooltip: '重新尝试',
                    onPressed: () => setState(() {
                          setting = null;
                          selection = -1;
                        }),
                    icon: const Icon(Icons.restart_alt))
              ]),
              controls,
              const SizedBox(height: 8),
              Semantics(
                  liveRegion: true,
                  child: Text(feedback,
                      style: TextStyle(
                          color: colors.primary, fontWeight: FontWeight.w600))),
              const Text('合成演示，实操中需自行设置参数。', style: TextStyle(fontSize: 12))
            ])));
  }

  Widget map() {
    return card(
        '找出净峰高最大的测点。横轴 X 向右，纵轴 Y 向上。',
        Column(children: [
          for (int y = 2; y >= 0; y--)
            Row(children: [
              for (int x = 0; x < 3; x++)
                Expanded(
                    child: Padding(
                        padding: const EdgeInsets.all(2),
                        child: FilledButton(
                            style: FilledButton.styleFrom(
                                backgroundColor: Color.lerp(
                                    const Color(0xff316bbb),
                                    const Color(0xff092953),
                                    (x + 3 * y) / 8),
                                padding: const EdgeInsets.all(8),
                                foregroundColor: Colors.white,
                                side: selection == x + 3 * y
                                    ? const BorderSide(
                                        color: Color(0xffb5dbff), width: 3)
                                    : null),
                            onPressed: () =>
                                setState(() => selection = x + 3 * y),
                            child: Text('${4 * (x + 3 * y + 1)}'))))
            ])
        ]),
        selection < 0
            ? '每个数是减去端点基线后的峰高，单位 counts。'
            : 'X = ${selection % 3} μm，Y = ${selection ~/ 3} μm。净峰高 ${4 * (selection + 1)} counts。${selection == 8 ? "找到了！再检查实操表。" : "还有更强的点。"}');
  }

  Widget profile(String id) {
    final (title, unit, min, max, n, start) = switch (id) {
      'baseline' => ('调整扣除量，观察无峰区', 'a.u.', 0.0, 30.0, 30, 9.0),
      'smooth' => ('展宽移动平均窗口，看窄峰变矮', '点', 1.0, 21.0, 10, 3.0),
      'fit' => ('移动模型中心，看残差何时最小', 'cm⁻¹', 458.0, 470.0, 24, 460.0),
      _ => ('调节模拟强度倍数，看差值如何翻转', '倍', 0.5, 1.5, 20, 0.6),
    };
    final v = setting ?? start;
    final label =
        '${v.toStringAsFixed(id == "residual" ? 2 : id == "fit" ? 1 : 0)} $unit';
    double peak(int i, [double offset = 0]) =>
        100 *
        math.exp(-math.pow((i - 50 - offset) / (id == 'smooth' ? 5 : 12), 2));
    final a = List.generate(101, (i) => peak(i) + (id == 'baseline' ? 15 : 0));
    final b = List<double>.generate(101, (i) {
      if (id == 'baseline') return a[i] - v;
      if (id == 'fit') return peak(i, (v - 464) * 2);
      if (id == 'smooth') {
        final h = v.round() ~/ 2;
        double total = 0;
        for (int j = -h; j <= h; j++) {
          total += peak(i + j);
        }
        return total / v.round();
      }
      return a[i] * v;
    });
    final delta = List.generate(101, (i) => a[i] - b[i]);
    final compare = id == 'fit' || id == 'residual';
    final rms =
        math.sqrt(delta.fold<double>(0, (s, d) => s + d * d) / delta.length);
    final colors = Theme.of(context).colorScheme;
    return card(
        title,
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(compare ? '实线为观测，虚线为模型，下方为观测减模型。' : '实线为原信号，虚线为处理后信号。'),
          SizedBox(
              width: double.infinity,
              height: 120,
              child: CustomPaint(
                  painter: _Profiles(a, b, compare ? delta : null, colors))),
          Text(label),
          slider(min, max, n, v, label)
        ]),
        compare
            ? '均方根误差 ${rms.toStringAsFixed(2)}。这里只改变一个参数，真实观测还包含噪声。'
            : id == 'baseline'
                ? '无峰区约 ${(15 - v).toStringAsFixed(0)} a.u.。扣除不足会保留偏置，过量会让两端掉到零以下。'
                : '峰顶从 100 变为 ${b[50].toStringAsFixed(1)}。这里用简单移动平均演示，实操再试 Savitzky–Golay。');
  }

  @override
  Widget build(BuildContext context) {
    final k = math.max(0, selection);
    switch (widget.lesson) {
      case 'diamond_counts':
        return card(
            '第五颗钻石该怎样计入？',
            choices(['未测', '测得无磷光', '测得蓝色磷光'], selection),
            selection < 0
                ? '前三颗呈蓝色，第四颗呈橙色。'
                : [
                    '缺失值不入分母，3 ÷ 4 = 75%。',
                    '新增一条有效观测，3 ÷ 5 = 60%。',
                    '分子与分母都增加，4 ÷ 5 = 80%。'
                  ][selection]);
      case 'displacements':
        return card('切换 Mg1 的位移概率水平。', choices(['50%', '99%'], k),
            'Mg1 位置不变。长半轴为 ${k == 0 ? "0.308" : "0.674"} Å。');
      case 'jasco_beams':
        final factor = setting ?? 1.0;
        final sample = (700 * factor).round();
        final reference = (1400 * factor).round();
        return card(
            '合成光谱的暗信号为零。拖动光源强度，观察 600 nm 处的两束读数。',
            slider(.5, 2, 6, factor, '光源 ${factor.toStringAsFixed(2)} 倍'),
            '样品束 $sample　参考束 $reference　'
                'T = $sample ÷ $reference = ${(sample / reference).toStringAsFixed(2)}。'
                '在这个线性例子中，两束读数同比例变化。');
      case 'series_flow':
        final frame = (setting ?? 4.0).round().clamp(1, 6).toInt();
        final run = const [1, 2, 3, 6, 7, 8][frame - 1];
        final mainArea = 1.8 * run;
        final referenceArea = 0.5 * (9 - run);
        return card(
            '拖动帧号，找出时间跳跃处，再比较最后两帧的参考面积。',
            slider(1, 6, 5, frame.toDouble(), '第 $frame 帧'),
            '测次 $run　结束时间 ${4 * run - 1} s　'
                '面积比 ${mainArea.toStringAsFixed(1)} ÷ ${referenceArea.toStringAsFixed(1)}'
                ' ≈ ${(mainArea / referenceArea).toStringAsFixed(3)}。'
                '${frame == 4 ? "测次 4 和 5 未保存，这里开始新线段。" : frame == 6 ? "参考窗面积减半，面积比随之放大。" : ""}');
      case 'quantitation':
        final result = setting ?? 4.0;
        final recovery = (result / 4 * 100).round();
        final pass = recovery >= 90 && recovery <= 110;
        return card(
            '质控样标称 4 mg/L。拖动反算浓度，观察回收率能否通过 ±10% 容差。',
            slider(3.2, 4.8, 20, result, '${result.toStringAsFixed(2)} mg/L'),
            '反算 ${result.toStringAsFixed(2)} mg/L，回收率 $recovery%。'
                '${pass ? "质控通过。还需确认未知样在标定范围内。" : "质控未通过，暂不报告未知样浓度。"}');
      case 'map':
        return map();
      case 'replay':
        return card(
            '哪组记录能复核同一份输出？',
            choices(['同名文件', '相同输出哈希', '同一操作者'], selection),
            [
              '文件名相同也可能是不同内容。',
              '找对了。还需核对输入哈希、版本与参数。',
              '同一人可以使用不同算法。',
              '先选一项，看它能证明什么。'
            ][selection < 0 ? 3 : k]);
      case 'identifier':
        return card(
            '哪种方式能区分 0032 和 32？',
            choices(['转整数', '加前缀', '去掉零'], selection),
            selection < 0
                ? '这两个编号属于不同样品。试着转换后再比较。'
                : k == 1
                    ? '得到 S-0032 和 S-32，编号仍然可以区分。'
                    : '两个编号都会变成 32，无法判断测量属于哪个样品。');
      case 'methods':
        return card(
            '比较两个峰的峰高',
            choices(['原谱', '归一化', '缩放后叠加'], selection),
            [
              '基线校正后，两个峰的峰高为 100 和 35。',
              '除以峰高最大值后得到 1 和 0.35。',
              '两份谱的相对峰高都是 1 和 0.35。形状相同，绝对强度单位已改变。'
            ][k]);
      case 'review_fit':
        return card(
            '峰表里新增了一个弱峰',
            choices(['原峰表', '新峰表', '重新选峰'], selection),
            [
              '1 号在 464，2 号在 608 cm⁻¹。',
              '弱峰插入 530 cm⁻¹。沿用 2 号会取到这个弱峰。',
              '按峰位复核。新表选 1 号和 3 号，目标仍是 464 和 608 cm⁻¹。'
            ][k]);
      case 'worksheet':
        return card('把 B2 改为 12，再撤销和重做', choices(['编辑', '撤销', '重做'], selection),
            '原件 B2 = 10　当前 B2 = ${selection < 0 || k == 1 ? 10 : 12}。这里只预演各步结果，进入练习表再试一次。');
      case 'paper':
        return card('切换小数位，看峰表如何显示', choices(['1 位', '2 位', '3 位'], k),
            '原始峰位 464.127 cm⁻¹　表中显示 ${464.127.toStringAsFixed(k + 1)} cm⁻¹。原始值一直保留。');
      case 'print':
        final width = setting ?? 85;
        final dpi = [300, 600][k];
        return card(
            '滑动版宽，预估图件尺寸',
            Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              choices(['300 dpi', '600 dpi'], k),
              slider(70, 220, 150, width, '${width.round()} mm')
            ]),
            '${width.round()} mm ÷ 25.4 × $dpi ≈ ${(width / 25.4 * dpi).round()} px。版宽不变时，分辨率加倍会让像素宽度加倍。');
      case 'unitcell':
        final a = setting ?? 5.431;
        return card(
            '改变立方晶胞边长，体积怎样变化？',
            slider(4.431, 6.431, 200, a, '${a.toStringAsFixed(3)} Å'),
            'a = ${a.toStringAsFixed(3)} Å　V = a³ = ${(a * a * a).toStringAsFixed(3)} Å³。这里只讨论立方晶胞。');
      case 'plane':
        final d = 5.431 / math.sqrt([3, 8, 11][k]);
        final t = 360 / math.pi * math.asin(1.5406 / (2 * d));
        return card('切换晶面，观察间距与衍射角', choices(['(111)', '(220)', '(311)'], k),
            'd = ${d.toStringAsFixed(4)} Å，几何 2θ = ${t.toStringAsFixed(3)}°。λ 固定为 1.5406 Å，未计算强度。');
      case 'orbit':
        final rotation = setting ?? 0;
        final phi = rotation * math.pi / 180;
        return card(
            '绕 Y 轴转动一根沿 +Z 的单位向量',
            slider(0, 180, 12, rotation, '${rotation.round()}°'),
            '屏幕横坐标 ${math.sin(phi).toStringAsFixed(3)}，深度 ${math.cos(phi).toStringAsFixed(3)}。转到 90° 时指向屏幕右侧。');
      case 'neighbors':
        final radius = setting ?? 2.2;
        final count = radius < 5.431 * math.sqrt(3) / 4
            ? 0
            : radius < 5.431 / math.sqrt(2)
                ? 4
                : 16;
        return card(
            '扩大半径，看硅的两层邻居依次进入',
            slider(2, 4, 100, radius, '${radius.toStringAsFixed(2)} Å'),
            '半径 ${radius.toStringAsFixed(2)} Å 内共 $count 个邻位。第一层约 2.352 Å，第二层约 3.840 Å。距离筛选不能单独判定成键。');
      case 'neutral':
        final t = setting ?? 50;
        final y = t / 100;
        final lightness =
            y > 216 / 24389 ? 116 * math.pow(y, 1 / 3) - 16 : 24389 / 27 * y;
        return card('改变中性透过率，观察亮度和明度', slider(0, 100, 100, t, '${t.round()}%'),
            'Y = ${t.round()}，L* = ${lightness.toStringAsFixed(2)}。${t == 0 ? "完全不透光时，色度无定义。" : "色度坐标保持在参比白点。"}');
      case 'micrometer':
        final bar = setting ?? 200;
        return card(
            '同为 100 μm 的标尺，像素数改变会怎样？',
            slider(100, 300, 20, bar, '${bar.round()} px'),
            '标尺 ${bar.round()} px，对应 ${(100 / bar).toStringAsFixed(3)} μm/px。240 px 的线段长度为 ${(24000 / bar).toStringAsFixed(1)} μm。');
      case 'optical':
        final transmission = setting ?? 50;
        return card(
            '改变透过率，观察吸光度',
            slider(1, 100, 99, transmission, '${transmission.round()}%'),
            '透过率 ${transmission.round()}%，吸光度 A = ${(-math.log(transmission / 100) / math.ln10).abs().toStringAsFixed(5)}。低透过率时要检查噪声和仪器量程。');
      case 'width':
        final instrument = setting ?? 0.1;
        final resolved = instrument < 0.2 - 1e-10;
        final corrected =
            math.sqrt(math.max(0, 0.04 - instrument * instrument));
        return card(
            '实测宽度固定为 0.20°，改变高斯仪器宽度',
            slider(0.05, 0.25, 20, instrument,
                '${instrument.toStringAsFixed(2)}°'),
            '仪器宽度 ${instrument.toStringAsFixed(2)}°。' +
                (resolved
                    ? '校正宽度 ${corrected.toStringAsFixed(4)}°。试试将仪器宽度调到 0.20°。'
                    : '无法分辨样品展宽，此时不报告尺寸。'));
      case 'protect':
        return card(
            '迁移前先核对哪些内容？',
            choices(['包名', '原件与结果摘要', '文件日期'], selection),
            selection < 0
                ? '目标是核对迁移后能否继续复现实验。'
                : [
                    '包名不能验证内容。',
                    '对照 SHA-256、版本和参数，还要检查导出件状态。',
                    '日期会随复制过程变化。'
                  ][k]);
      case 'plugin':
        return card(
            '选择本次允许读取的数据',
            choices(['整套样品库', '选中的一个通道', '所有项目'], selection),
            selection < 0
                ? '任务是计算当前曲线相对强度。'
                : ['范围过大。', '足够了。选择第一通道，并核对最大值。', '无需读取其他项目。'][k]);
      case 'assist':
        return card(
            '把想法变成可检查的步骤',
            choices(['直接运行', '先看草稿', '交给模型计算'], selection),
            selection < 0
                ? '先做线性基线校正，再按 9% 阈值寻峰。'
                : [
                    '先核对通道与原件。',
                    '检查寻峰上游是否为预处理，阈值是否为 9%。',
                    '数值计算始终由本机工作流完成。'
                  ][k]);
      case 'report':
        return card(
            '选择要写入报告的内容',
            choices(['实验记录', '论文附表', '样品对照'], selection),
            selection < 0
                ? '目标是先说明方法，再展示带图注的谱图。'
                : ['适合。先列方法与条件，再展示结果和图件。', '以表格为主，图件在子包。', '先比较结果，再检查方法。'][k]);
      case 'group':
        return card(
            '选择可以纳入统计的窗口',
            choices(['无峰', '唯一峰且无警告', '两个峰'], selection),
            selection < 0
                ? '全窗已覆盖。'
                : ['窗口内没有峰位。', '可以计入。先核对采集条件。', '多峰歧义，需要人工复核。'][k]);
      case 'flow':
        return card(
            '切换寻峰的数据来源',
            choices(['质量检查', '预处理'], selection),
            selection < 0
                ? '在基线校正后寻峰。'
                : selection == 0
                    ? '直接使用原始读数。'
                    : '使用预处理结果。先在上游设置线性基线。');
      case 'paired':
        return card(
            '寻找 P4 · 平行 · 前 的配对记录',
            choices(['P1 · 平行 · 后', 'P4 · 垂直 · 后', 'P4 · 平行 · 后'], selection),
            selection < 0
                ? '只改变处理状态。'
                : ['测点不同。', '测量方向不同。', '可以配对。再检查测量方法。'][k]);
      case 'fieldbook':
        return card(
            '点击可以作为同一点重复测量的记录',
            choices(['P1 · 测次 1', 'P2 · 测次 4', 'P1 · 测次 4'], selection),
            selection < 0
                ? '已有 P1 的测次 1–3，准备再测一次。'
                : [
                    '测次 1 已有记录，请避免重复编号。',
                    'P2 属于另一测点，应单独统计。',
                    '正确。还要记录测法和实验条件。'
                  ][k]);
      default:
        return profile(widget.lesson);
    }
  }
}

class _Profiles extends CustomPainter {
  _Profiles(this.a, this.b, this.diff, this.colors);
  final List<double> a, b;
  final List<double>? diff;
  final ColorScheme colors;
  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final pen = Paint()..color = colors.outline;
    for (final y in [65.0, if (diff != null) 95.0]) {
      canvas.drawLine(Offset(0, y), Offset(w, y), pen);
    }
    void trace(List<double> data, double base, double factor, Color color,
        {bool dashed = false}) {
      pen
        ..color = color
        ..strokeWidth = 2;
      Offset p(int i) => Offset(i * w / 100, base - data[i] * factor);
      for (int i = 1; i < data.length; i++) {
        if (!dashed || i % 3 != 0) canvas.drawLine(p(i - 1), p(i), pen);
      }
    }

    trace(a, 65, .42, colors.primary);
    trace(b, 65, .42, colors.error, dashed: true);
    if (diff != null) trace(diff!, 95, .22, colors.tertiary);
  }

  @override
  bool shouldRepaint(_Profiles old) =>
      a != old.a || b != old.b || colors != old.colors;
}
