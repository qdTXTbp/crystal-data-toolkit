import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:crystal_ui/ui/tool_window_view.dart';
import 'package:crystal_ui/ui/tool_windows.dart';
import 'package:flutter/material.dart';

/// Substitute the process pipes and window surface, keeping the real frame
/// encoding, ToolWindows protocol, child editor, and owner-side validation.
class IsolatedToolTransport {
  final child = ValueNotifier<Widget?>(null);
  final frames = <Map>[];
  late final windows = ToolWindows((message) => throw StateError(message),
      spawn: () async => _WindowPipe(this));

  Widget stack(Widget home) => ValueListenableBuilder<Widget?>(
      valueListenable: child,
      child: home,
      builder: (context, tool, parent) => Stack(
              textDirection: TextDirection.ltr,
              fit: StackFit.expand,
              children: [
                Offstage(offstage: tool != null, child: parent!),
                if (tool != null) tool
              ]));
}

class _ChildBridge extends ToolBridge {
  _ChildBridge(this.pipe);
  final _WindowPipe pipe;

  @override
  void send(Map message) {
    // Native finish exits the process before ToolHost's final status update.
    if (pipe.outgoing.isClosed && message['type'] == 'state') return;
    pipe.host.frames.add(message);
    pipe.outgoing.add(toolFrame(message));
  }

  @override
  Future<void> finish(dynamic result) async {
    send({'type': 'finished', 'result': result});
    pipe.kill();
  }
}

class _WindowPipe implements Process {
  _WindowPipe(this.host) {
    toolPackets(incoming.stream).listen((message) {
      switch (message['type']) {
        case 'open':
          if (host.child.value != null) {
            throw StateError('Only one isolated window is supported');
          }
          final data = message['data'];
          final dark = data['dark'] == true;
          final tok = dark ? Tok.dark : Tok.light;
          host.child.value = MaterialApp(
              locale: DesktopLocale.resolve(data['english'] == true),
              supportedLocales: DesktopLocale.supported,
              localizationsDelegates: DesktopLocale.delegates,
              title: message['label'],
              debugShowCheckedModeBanner: false,
              theme: buildTheme(tok, dark ? Brightness.dark : Brightness.light),
              home: ToolHost(api: bridge, request: message, tok: tok));
        case 'reply':
          bridge.accept(message);
        default:
          throw StateError('Unexpected message: ${message["type"]}');
      }
    });
  }
  final IsolatedToolTransport host;
  final incoming = StreamController<List<int>>();
  final outgoing = StreamController<List<int>>();
  late final bridge = _ChildBridge(this);
  @override
  late final IOSink stdin = IOSink(incoming.sink);
  @override
  Stream<Uint8List> get stdout => outgoing.stream.map(Uint8List.fromList);
  @override
  Stream<Uint8List> get stderr => const Stream.empty();
  @override
  int get pid => 1;
  @override
  Future<int> get exitCode => Future.value(0);
  @override
  bool kill([ProcessSignal signal = ProcessSignal.sigterm]) {
    if (outgoing.isClosed) return false;
    outgoing.close();
    stdin.close();
    host.child.value = null;
    return true;
  }
}
