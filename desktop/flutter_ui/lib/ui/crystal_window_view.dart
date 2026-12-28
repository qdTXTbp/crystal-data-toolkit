import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import '../theme.dart';
import 'crystal_sync.dart';
import 'crystal_window.dart';
import 'mcp_child.dart';

/// A viewer starts before any server bootstrap, file picker or preference load.
void runCrystalWindow(List<String> args) {
  final panel = args.length == 2 ? int.tryParse(args.last) : null;
  if (panel == null || panel < 1 || panel > 6) exit(2);
  WidgetsFlutterBinding.ensureInitialized();
  runApp(CrystalWindowView(panel: panel));
}

class CrystalWindowView extends StatefulWidget {
  const CrystalWindowView({super.key, required this.panel});
  final int panel;
  @override
  State<CrystalWindowView> createState() => _ViewState();
}

class _ViewState extends State<CrystalWindowView> {
  final output = stdout.nonBlocking;
  late final StreamSubscription<Map> subscription;
  int revision = 0;
  Map? data;
  final remote = ValueNotifier<Map?>(null);
  bool dark = false, english = false;
  late final Timer startup;
  Timer? tick;
  Map? local;
  bool _ready = false;
  late final _mcp = McpChildBridge.forWindow(
      () => mounted && _ready,
      (packet) => output.add(encodePacket({...packet, 'panel': widget.panel})));

  void send(String type, [Map? camera]) {
    output.add(encodePacket({
      'type': type,
      'panel': widget.panel,
      'revision': revision,
      if (camera != null) 'camera': camera
    }));
  }

  @override
  void initState() {
    super.initState();
    startup = Timer(const Duration(seconds: 15), () => exit(2));
    output.done.catchError((Object _) => exit(0));
    subscription = crystalPackets(stdin)
        .listen(receive, onError: (Object _) => exit(2), onDone: () => exit(0));
    send('hello');
  }

  void receive(Map packet) {
    if (packet['panel'] != widget.panel) return;
    final next = packet['revision'];
    if (packet['type'] == 'mcp' || packet['type'] == 'mcpClear') {
      unawaited(_mcp.receive(packet, validView: next == revision));
      return;
    }
    if (next is! int ||
        next <= revision ||
        !validCamera(packet['camera'])) return;
    final first = data == null;
    if (packet['scene'] case final Map scene) {
      dark = scene['dark'] == true;
      english = scene['english'] == true;
      data = {
        'projection': scene['projection'],
        'rows': [
          {
            '样品': english ? 'Panel ${widget.panel}' : '主视图第 ${widget.panel} 图',
            '文件': english ? 'Read-only · Orthographic' : '只读联动 · 正交投影',
          }
        ]
      };
    }
    if (data == null) return;
    tick?.cancel();
    tick = null;
    revision = next;
    remote.value = packet['camera'];
    // Only rebuild the app for a change in geometry or palette.
    if (packet.containsKey('scene')) setState(() {});
    if (first) {
      startup.cancel();
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        _ready = true;
        send('ready');
      });
    }
  }

  void motion(Map camera) {
    local = camera;
    tick ??= Timer(const Duration(milliseconds: 16), () {
      tick = null;
      send('motion', local);
    });
  }

  @override
  void dispose() {
    _mcp.close();
    tick?.cancel();
    startup.cancel();
    remote.dispose();
    subscription.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
      debugShowCheckedModeBanner: false,
      locale: DesktopLocale.resolve(english),
      supportedLocales: DesktopLocale.supported,
      localizationsDelegates: DesktopLocale.delegates,
      title: english
          ? 'Structure comparison · Panel ${widget.panel} · Orthographic'
          : '结构对照 · 图 ${widget.panel} · 正交投影',
      theme: buildTheme(dark ? Tok.dark : Tok.light,
          dark ? Brightness.dark : Brightness.light),
      home: Scaffold(
          body: data == null
              ? Center(child: Text(english ? 'Connecting…' : '正在连接主视图…'))
              : ValueListenableBuilder<Map?>(
                  valueListenable: remote,
                  builder: (_, camera, __) => CrystalSync(
                      key: ObjectKey(data),
                      data: data!,
                      english: english,
                      remoteCamera: camera,
                      onMotion: motion,
                      onClose: () => exit(0)))));
}
