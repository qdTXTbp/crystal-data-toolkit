// Run via tests/verify_gsas_wire.py with an ephemeral loopback project.
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/gsas_exchange.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Local extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) =>
      super.createHttpClient(context)..findProxy = (_) => 'DIRECT';
}

void main() {
  testWidgets('Official GSAS-II mask, align, preview and archive', (t) async {
    final env = Platform.environment;
    final p = env['XRD_WIRE_PROJECT']!;
    final api = HttpOverrides.runWithHttpOverrides(
        () => Api('http://127.0.0.1:${env['XRD_WIRE_PORT']}',
            token: env['XRD_WIRE_TOKEN']!),
        _Local());
    addTearDown(api.close);
    await t.binding.setSurfaceSize(const Size(1160, 1020));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final overview = (await t.runAsync(
        () async => await api.getJson('/api/desktop/project?id=$p') as Map))!;
    final assets = overview['assets'] as List;
    final a = assets.singleWhere((v) => v['id'] == env['XRD_WIRE_ASSET']);
    final neutron = a['name'] == 'garnet.raw';
    final tables = assets.where((v) => v['kind'] == 'table').toList();
    Map? saved;

    Future<void> tap(String s) async {
      final item = s.startsWith('已归档的') || s.startsWith('可选的')
          ? find.widgetWithText(DropdownButtonFormField<String>, s)
          : find.textContaining(s).last;
      await t.ensureVisible(item);
      await t.tap(item);
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
      await t.pump(const Duration(milliseconds: 200));
    }

    Future<void> waitUntil(bool Function() done) async {
      for (var i = 0; i < 900; i++) {
        await t.pump(const Duration(milliseconds: 40));
        if (done()) return;
        if (find.textContaining('ValueError').evaluate().isNotEmpty ||
            find.textContaining('FormatException').evaluate().isNotEmpty) {
          fail('GSAS-II request rejected');
        }
        await t.runAsync(
            () => Future<void>.delayed(const Duration(milliseconds: 12)));
      }
      fail('No response from the GSAS-II dialog');
    }

    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      saved = await showDialog<Map>(
                          context: ctx,
                          builder: (_) => GsasExchangeDialog(
                              api: api, project: p, asset: a, tables: tables));
                    },
                    child: const Text('open'))))));
    await tap('open');
    await tap('读回精修谱');
    if (!neutron) await t.enterText(find.byType(TextFormField), '1.5406');
    await t.pump();
    await tap('已归档的 Powder CSV');
    await tap('powder.csv');
    await tap('可选的反射表 · reflection list CSV file');
    await tap('hkl.csv');
    if (!neutron) {
      final field = find.byKey(const ValueKey('gsas-exclusions'));
      await t.ensureVisible(field);
      await t.enterText(field, '30，32');
      await t.pump();
    }
    await tap('已核对');
    await tap('核对并预览');
    await waitUntil(() =>
        find.byKey(const ValueKey('gsas-radiation')).evaluate().isNotEmpty);
    if (neutron) {
      expect(find.textContaining('读回 PNC'), findsOneWidget);
      expect(find.textContaining('STD 逐点 Rwp 14.812%'), findsOneWidget);
    } else {
      expect(find.textContaining('读回 PXC'), findsOneWidget);
      expect(find.textContaining('排除 41 点'), findsOneWidget);
      expect(find.textContaining('Al · 谱内反射 8 / 8'), findsOneWidget);
      expect(find.textContaining('Ni · 谱内反射 5 / 5'), findsOneWidget);
    }
    await tap('确认与本轮仪器配置一致后归档');
    await tap('归档结果');
    await waitUntil(() => saved != null);
    if (neutron) {
      expect(saved!['data']['metrics']['正权重点数'], 2679);
      expect(saved!['data']['gsas_profile'].last[1], 135);
    } else {
      expect(saved!['data']['metrics']['正权重点数'], 2159);
      expect(saved!['data']['gsas_profile'][400][6], isNull);
    }
    await t.pump(const Duration(milliseconds: 600));
  });
}
