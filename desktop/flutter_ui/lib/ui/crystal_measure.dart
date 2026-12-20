import 'package:flutter/material.dart';
import '../theme.dart';
import 'mol3d.dart';

/// The preview and its enlarged viewer share a selection. The validated
/// server routine measures Cartesian coordinates, never projected pixels.
class CrystalMeasure extends ChangeNotifier {
  CrystalMeasure(this.read);
  final Future<dynamic> Function(String) read;
  int _revision = 0;
  List<int> order = const [];
  Map<String, dynamic>? result;
  String? problem;
  bool get pending => order.length > 1 && result == null && problem == null;

  void reset({bool notify = true}) {
    _revision++;
    order = const [];
    result = null;
    problem = null;
    if (notify) notifyListeners();
  }

  @override
  void dispose() {
    _revision++;
    super.dispose();
  }

  Future<void> pick(int index, StructGeometry? model) async {
    if (index < 0 || (model != null && index >= model.atoms.length)) return;
    final next = order.toList();
    if (!next.remove(index)) {
      if (next.length == 4) next.clear();
      next.add(index);
    }
    final request = ++_revision;
    order = List.unmodifiable(next);
    result = null;
    problem = null;
    notifyListeners();
    if (next.length < 2) return;
    const keys = ['i', 'j', 'k', 'l'];
    final q = [for (var i = 0; i < next.length; i++) '${keys[i]}=${next[i]}']
        .join('&');
    try {
      final response =
          await read('/api/structure/measure?$q${model?.viewQuery ?? ""}');
      if (request != _revision) return;
      final values = (response as Map).cast<String, dynamic>();
      if (values['d12'] is! num ||
          !(values['d12'] as num).isFinite ||
          (values['d12'] as num) < 0) {
        throw const FormatException('测量数据无效');
      }
      result = values;
    } catch (e) {
      if (request != _revision) return;
      problem = '测量失败，清空后重选或重新载入结构。$e';
    }
    notifyListeners();
  }

  String get message {
    if (problem != null) return problem!;
    if (order.isEmpty) return '依次点选原子 · 两点测距，三点测角，四点测二面角';
    if (order.length == 1) return '已选 1 个原子 · 再选一个测距离';
    if (pending) return '正在计算…';
    String value(String key, int digits, String unit) {
      final v = result?[key];
      return v is num && v.isFinite
          ? '${v.toStringAsFixed(digits)}$unit'
          : '未定义';
    }

    return [
      '距离 1–2  ${value("d12", 3, " Å")}',
      if (order.length >= 3) '夹角 1–2–3  ${value("angle", 2, "°")}',
      if (order.length == 4) '二面角  ${value("torsion", 2, "°")}',
    ].join('    ');
  }
}

class CrystalMeasureBar extends StatelessWidget {
  const CrystalMeasureBar(
      {super.key,
      required this.measure,
      required this.tok,
      required this.onClear,
      required this.onUndo});
  final CrystalMeasure measure;
  final Tok tok;
  final VoidCallback onClear, onUndo;

  @override
  Widget build(BuildContext context) {
    final active = measure.order.isNotEmpty;
    return Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
            color: active ? tok.accentBg : tok.panel2,
            border: Border(top: BorderSide(color: tok.line))),
        child: Row(children: [
          Icon(Icons.straighten_outlined, size: 18, color: tok.accent),
          const SizedBox(width: 8),
          Expanded(
              child: Tooltip(
                  message: measure.problem ??
                      '按当前位点的三维坐标测量直线距离，第二点是夹角顶点。再次点击已选原子可取消。',
                  child: Text(measure.message,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                          fontSize: 12.5,
                          height: 1.4,
                          fontWeight:
                              active ? FontWeight.w600 : FontWeight.w400,
                          color: measure.problem != null
                              ? Theme.of(context).colorScheme.error
                              : active
                                  ? tok.text
                                  : tok.dim)))),
          if (active) ...[
            IconButton(
                onPressed: onUndo,
                tooltip: '撤回最后一个测量点',
                icon: const Icon(Icons.undo, size: 17),
                color: tok.accent,
                constraints:
                    const BoxConstraints.tightFor(width: 32, height: 32),
                padding: EdgeInsets.zero),
            TextButton(
                onPressed: onClear,
                style: TextButton.styleFrom(
                    minimumSize: const Size(40, 32),
                    padding: const EdgeInsets.symmetric(horizontal: 5)),
                child: const Text('清空', style: TextStyle(fontSize: 12))),
          ],
        ]));
  }
}
