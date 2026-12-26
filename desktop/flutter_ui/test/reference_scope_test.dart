import 'dart:convert';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/reference_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

const source = {
  'project': 'p',
  'name': 'same.csv',
  'asset': 'alpha',
  'kind': 'raman',
  'channel': 1,
  'x_unit': 'cm⁻¹',
  'sha256': 'verified',
  'metadata_sha256': 'metadata',
};

class _References extends Api {
  _References() : super('http://localhost');
  final List<Map> calls = [];
  bool changed = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> spec) async {
    calls.add(spec);
    expect(path, '/api/desktop/project/reference');
    final browse = spec['action'] == 'browse';
    return {
      'mode': browse ? 'browse' : 'match',
      'total': 1,
      'conditions': {'laser_nm': 532},
      'trace': {
        'source': {...source, if (changed) 'asset': 'another'},
        if (!browse) ...{'result': 'r', 'version': 7, 'output_sha256': 'digest'}
      },
      'warnings': [],
      'observed': [
        if (!browse) ...[450, 550]
      ],
      'window': [400, 600],
      'channel': 1,
      'query': 'SYN01',
      'tolerance': spec['tolerance'],
      'algorithm': {'id': 'raman-local-grid-1'},
      'excluded': {'no_overlap': 1, 'no_peaks': 0},
      'candidates': [
        {
          'overlap': [430, 495],
          'range': [430, 495],
          'name': 'Synthetic',
          'id': 'SYN01',
          'points': 66,
          'type': 'Processed Raman',
          'condition': '一致',
          'wavelength': '532 nm',
          'phase': 'processed',
          'orientation': 'c',
          'unit_basis': 'package',
          'y_unit': 'counts',
          'polarization': 'VH',
          'pairs': [
            if (!browse) [450, 449]
          ],
          'unmatched': [],
          'outside': [if (!browse) 550],
          'package': 'offline',
          'entry': 'ref.txt',
          'reference_count': 1,
          'reference': [449],
          'unpaired_reference': [],
          'citation': 'Synthetic example',
          'sha256': 'd' * 64,
          'error': 1,
        }
      ]
    };
  }
}

void main() {
  for (final browse in [true, false]) {
    testWidgets(
        'Raman scope stays locked during lookup and citation copy · browse=$browse',
        (t) async {
      final api = _References();
      addTearDown(api.close);
      await t.binding.setSurfaceSize(const Size(683, 384));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      Map? copied;
      messenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
        if (c.method == 'Clipboard.setData')
          copied = jsonDecode(c.arguments['text']);
        return null;
      });
      addTearDown(() =>
          messenger.setMockMethodCallHandler(SystemChannels.platform, null));
      await t.pumpWidget(MaterialApp(
          theme: ThemeData.dark(),
          home: Scaffold(
              body: ReferenceDialog(
                  api: api,
                  project: 'p',
                  result: browse ? null : 'r',
                  source: source,
                  browse: browse,
                  digest: browse ? null : 'digest',
                  range: const [400, 600],
                  english: true))));
      await t.enterText(find.byType(TextField).first, 'SYN01');
      Future<void> click(Finder finder, {bool back = false}) async {
        if (finder.evaluate().isEmpty) {
          await t.scrollUntilVisible(finder, back ? -100 : 100,
              scrollable: find
                  .descendant(
                      of: find.byType(ListView),
                      matching: find.byType(Scrollable))
                  .first,
              maxScrolls: 20);
        }
        await t.ensureVisible(finder);
        await t.pumpAndSettle();
        await t.tap(finder);
        await t.pumpAndSettle();
      }

      await click(find.text('Search local library'));
      expect(api.calls.single.containsKey('source'), browse);
      expect(api.calls.single.containsKey('result'), !browse);
      expect(api.calls.single.containsKey('tolerance'), !browse);
      if (browse) expect(api.calls.single['range'], [400, 600]);
      await click(find.textContaining('Synthetic · SYN01'));
      expect(find.text('430 – 495 cm⁻¹'), findsOneWidget);
      expect(find.text('550.000'), browse ? findsNothing : findsOneWidget);
      expect(find.text('Synthetic example'), findsOneWidget);
      await click(find.text('Copy evidence'));
      expect(copied!['candidate']['sha256'], 'd' * 64);
      expect(copied!['trace']['source'], source);
      expect(copied!['mode'], browse ? 'browse' : 'match');
      api.changed = true;
      await click(find.text('Search local library'), back: true);
      expect(find.textContaining('The sample, channel, range or version'),
          findsOneWidget);
      expect(find.textContaining('Synthetic · SYN01'), findsNothing);
      expect(t.takeException(), isNull);
    });
  }
}
