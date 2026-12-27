import 'package:flutter/material.dart';

import 'mol3d.dart';

/// Keep the model, labels and selection from the same geometry response.
/// Never infer a chemical species from the file name or switch to another atom.
Future<MolPoly?> chooseCoordinationCentre(
    BuildContext context,
    StructGeometry model,
    List<Map<String, dynamic>> rows,
    List<int> selectedAtoms,
    String Function(String, String) tr) async {
  final centres = model.polys
      .where((p) =>
          p.centre >= 0 &&
          p.centre < model.atoms.length &&
          p.centre < rows.length &&
          p.faces.isNotEmpty)
      .toList();
  if (centres.isEmpty) return null;
  final selected =
      centres.where((p) => selectedAtoms.contains(p.centre)).toList();
  return selected.length == 1
      ? selected.single
      : centres.length == 1
          ? centres.single
          : await showDialog<MolPoly>(
              context: context,
              builder: (ctx) {
                var filter = '';
                return StatefulBuilder(builder: (ctx, update) {
                  final matches = centres
                      .where((p) =>
                          '${p.element} #${p.centre + 1} ${rows[p.centre]['label'] ?? ''}'
                              .toLowerCase()
                              .contains(filter))
                      .toList();
                  return AlertDialog(
                    title: Text(tr('选择配位中心', 'Choose a coordination centre')),
                    content: SizedBox(
                        width: 390,
                        height: 320,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(tr('A 局部配位 · B 整体结构',
                                  'A Local coordination · B Full structure')),
                              const SizedBox(height: 12),
                              TextField(
                                  autofocus: true,
                                  decoration: InputDecoration(
                                      prefixIcon: const Icon(Icons.search),
                                      labelText: tr('元素、标签或序号',
                                          'Element, label or number')),
                                  onChanged: (v) => update(
                                      () => filter = v.trim().toLowerCase()),
                                  onSubmitted: (_) {
                                    if (matches.length == 1)
                                      Navigator.of(ctx).pop(matches.first);
                                  }),
                              const SizedBox(height: 6),
                              Expanded(
                                  child: matches.isEmpty
                                      ? Center(
                                          child: Text(tr(
                                              '未找到配位中心', 'No centres found')))
                                      : ListView.builder(
                                          itemCount: matches.length,
                                          itemBuilder: (_, i) {
                                            final p = matches[i];
                                            final row = rows[p.centre];
                                            return ListTile(
                                                dense: true,
                                                leading: Icon(
                                                    Icons.hub_outlined,
                                                    color: Color(p.color)),
                                                title: Text(
                                                    '${p.element} #${p.centre + 1} · ${row['label'] ?? p.element}'),
                                                subtitle: row['frac'] is List
                                                    ? Text((row['frac'] as List)
                                                        .map((v) => (v as num)
                                                            .toStringAsFixed(4))
                                                        .join('   '))
                                                    : null,
                                                onTap: () =>
                                                    Navigator.of(ctx).pop(p));
                                          })),
                            ])),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.of(ctx).pop(),
                          child: Text(tr('取消', 'Cancel')))
                    ],
                  );
                });
              });
}
