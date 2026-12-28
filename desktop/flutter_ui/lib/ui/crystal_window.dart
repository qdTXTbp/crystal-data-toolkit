import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'mcp_child.dart';

const panelArgument = '--crystal-panel-v1';
const _prefix = 'CRYSTALVIEW1 ';

bool validCamera(dynamic camera) {
  if (camera is! Map || camera.length != 4) return false;
  for (final key in const ['yaw', 'pitch', 'roll', 'zoom']) {
    final value = camera[key];
    if (value is! num ||
        !value.isFinite ||
        (key == 'zoom' ? value < .1 || value > 4 : value.abs() > 180))
      return false;
  }
  return true;
}

// Only the selected panel and common projection frame leave this isolate.
// Never pass through the result, filenames, source IDs or project credentials.
Map crystalScene(Map data, int index, bool dark, {bool english = false}) {
  final p = data['projection'];
  final panel = p['panels'][index];
  return {
    'dark': dark,
    if (english) 'english': true,
    'projection': {
      'span': p['span'] * (p['camera']?['zoom'] ?? 1),
      'direction': p['direction'],
      if (p['depth_order'] == 'panel-index') 'depth_order': 'panel-index',
      'legend': p['legend'],
      'panels': [
        {'atoms': panel['atoms'], 'corners': panel['corners']}
      ]
    }
  };
}

Stream<Map> crystalPackets(Stream<List<int>> input) async* {
  await for (final line in input.cast<List<int>>()
      .transform(const Utf8Decoder(allowMalformed: true))
      .transform(const LineSplitter())) {
    // The engine may write diagnostics to stdout in development builds.
    if (!line.startsWith(_prefix)) continue;
    final value = jsonDecode(line.substring(_prefix.length));
    if (value is! Map) throw const FormatException('Invalid camera frame');
    yield value;
  }
}

List<int> encodePacket(Map frame) =>
    utf8.encode('$_prefix${jsonEncode(frame)}\n');

class CrystalWindows {
  CrystalWindows(this.changed, this.accept, {this.launch});
  final void Function(bool failed) changed;
  final void Function(Map camera) accept;
  final Future<Process> Function(int)? launch;
  final _windows = <int, _Panel>{};
  Map? _frozen;
  Map? get frozen => _frozen;
  set frozen(Map? value) {
    _frozen = value;
    if (value != null) {
      for (final panel in _windows.values) {
        panel.invalidate();
      }
    }
  }

  // A comparison dialog owns its own set of panels. The workbench only sees
  // opaque IDs for live panels, even if two dialogs are both showing panel 1.
  static final _panels = <String, _Panel>{};
  static List<Map<String, dynamic>> _visible(Iterable<_Panel> panels) => [
        for (final p in panels)
          if (p.available) {'id': p.mcp.id, 'tool': 'crystal_panel'}
      ];

  List<Map<String, dynamic>> get mcpWindows => _visible(_windows.values);
  static List<Map<String, dynamic>> get mcpPanels => _visible(_panels.values);

  Future<Map<String, dynamic>> mcpAction(
      String id, Map<String, dynamic> params) async {
    final p = _panels[id];
    if (p == null || !identical(p.owner, this)) throw mcpWindowUnavailable;
    return p.control(params);
  }

  static void invalidateMcpPanels() {
    for (final p in _panels.values) {
      p.invalidate();
    }
  }

  static Future<Map<String, dynamic>> mcpPanelAction(
      String id, Map<String, dynamic> params) async {
    final p = _panels[id];
    if (p == null) throw mcpWindowUnavailable;
    return p.control(params);
  }

  bool contains(int index) => _windows.containsKey(index);
  bool ready(int index) => _windows[index]?.ready ?? false;
  bool get active => _windows.isNotEmpty;

  void toggle(int index, Map data, Map camera, bool dark, {bool english = false}) {
    if (contains(index)) {
      _windows.remove(index)!.close();
      changed(false);
      return;
    }
    final link = _Panel(this, index);
    _windows[index] = link;
    changed(false);
    link.replace(data, camera, dark, english);
    unawaited(link.open());
  }

  void reload(Map data, Map camera, bool dark, {bool english = false}) {
    for (final entry in _windows.entries.toList()) {
      if (entry.key >= data['projection']['panels'].length) {
        _windows.remove(entry.key)!.close();
      } else {
        entry.value.replace(data, camera, dark, english);
      }
    }
  }

  void move(Map camera, {int? except}) {
    for (final link in _windows.values) {
      if (link.index != except) link.update(camera);
    }
  }

  void dispose() {
    for (final link in _windows.values) {
      link.close();
    }
    _windows.clear();
  }
}

class _Panel {
  _Panel(this.owner, this.index);
  final CrystalWindows owner;
  final int index;
  final mcp = McpWindowLink();
  Process? process;
  bool get available => ready && !closed && owner.frozen == null;
  int? _inspectionRevision;

  void invalidate() {
    _inspectionRevision = null;
    mcp.invalidate((packet) => process?.stdin.add(
        encodePacket({...packet, 'panel': index + 1})));
  }

  Future<Map<String, dynamic>> control(Map<String, dynamic> params) async {
    if (!available || pending || sending) throw mcpWindowUnavailable;
    final before = revision;
    if (params['action'] != 'inspect' && params['action'] != 'focus' &&
        _inspectionRevision != before) throw mcpWindowUnavailable;
    final response = await mcp.request(params, (frame) {
      process!.stdin.add(encodePacket({
        ...frame,
        'panel': index + 1,
        'revision': revision,
      }));
    });
    if (!available) throw mcpWindowUnavailable;
    if (params['action'] == 'inspect') {
      if (before != revision) throw mcpWindowUnavailable;
      _inspectionRevision = before;
    }
    return response;
  }

  Timer? startup, tick;
  Map? scene;
  late Map camera;
  int revision = 0;
  bool ready = false,
      closed = false,
      sending = false,
      pending = false,
      connected = false;

  Future<void> open() async {
    startup = Timer(const Duration(seconds: 15), () => end(true));
    try {
      final exe = Platform.resolvedExecutable;
      final p = await (owner.launch?.call(index) ??
          Process.start(exe, [panelArgument, '${index + 1}'],
              workingDirectory: File(exe).parent.path));
      if (closed) {
        p.kill();
        return;
      }
      process = p;
      p.stderr.listen((_) {}, onError: (_) => end(true));
      p.stdin.done.catchError((Object e) {
        end(true);
      });
      p.exitCode.then((code) => end(!ready || code != 0));
      await for (final packet in crystalPackets(p.stdout)) {
        if (closed) break;
        if (packet['panel'] != index + 1) continue;
        if (packet['type'] == 'hello' && !connected) {
          connected = true;
          schedule();
        } else if (packet['type'] == 'ready' && connected && !ready) {
          startup?.cancel();
          ready = true;
          CrystalWindows._panels[mcp.id] = this;
          owner.changed(false);
        } else if (packet['type'] == 'mcpReply') {
          mcp.accept(packet);
        } else if (packet['type'] == 'motion' &&
            ready &&
            packet['revision'] == revision &&
            validCamera(packet['camera'])) {
          if (owner.frozen case final Map pose) {
            update(pose);
            continue;
          }
          owner.accept(packet['camera']);
          owner.move(packet['camera'], except: index);
        }
      }
      if (!closed) end(!ready);
    } catch (_) {
      end(true);
    }
  }

  void replace(Map data, Map pose, bool dark, bool english) {
    scene = crystalScene(data, index, dark, english: english);
    update(pose);
  }

  void update(Map pose) {
    camera = pose;
    revision++;
    pending = true;
    schedule();
  }

  // Keep a single latest pose while an earlier write drains.
  void schedule() {
    if (closed || sending || !connected || tick != null || !pending) return;
    tick = Timer(const Duration(milliseconds: 16), () async {
      tick = null;
      sending = true;
      pending = false;
      try {
        final sink = process!.stdin;
        sink.add(encodePacket({
          'panel': index + 1,
          'revision': revision,
          'camera': camera,
          if (scene != null) 'scene': scene
        }));
        scene = null;
        await sink.flush().timeout(const Duration(seconds: 10));
      } catch (_) {
        end(true);
      } finally {
        sending = false;
        schedule();
      }
    });
  }

  void end(bool failed) {
    if (closed) return;
    close();
    if (owner._windows[index] != this) return;
    owner._windows.remove(index);
    owner.changed(failed);
  }

  void close() {
    if (closed) return;
    closed = true;
    CrystalWindows._panels.remove(mcp.id);
    mcp.close();
    startup?.cancel();
    tick?.cancel();
    final p = process;
    if (p == null) return;
    // Closing the private pipe requests exit. Never close other app instances.
    // Closing while flush() owns the sink can fail synchronously.
    unawaited(Future<void>.sync(() async {
      await p.stdin.close();
    }).catchError((Object _) {}));
    final guard = Timer(const Duration(seconds: 2), () {
      p.kill();
    });
    p.exitCode.then((_) => guard.cancel());
  }
}
