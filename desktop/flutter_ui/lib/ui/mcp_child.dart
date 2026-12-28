import 'dart:async';
import 'dart:math';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import 'mcp_controls.dart';

/// Private messages on an existing child pipe. No paths, service requests or
/// parent credentials are part of the control protocol.
const mcpWindowUnavailable = FormatException('窗口未就绪或操作未完成，请重新激活并查看窗口。');
const _limit = Duration(seconds: 20);
const _gestures = {
  'tap',
  'doubleTap',
  'longPress',
  'text',
  'scroll',
  'drag',
  'hover'
};
const _plain = {'inspect', 'back', 'focus'};

bool _valid(Map<String, dynamic> params) {
  final action = params['action'];
  if (_plain.contains(action)) return params.length == 1;
  if (!_gestures.contains(action)) return false;
  final node = params['node'];
  final keys = {
    'action',
    if (node != null) 'node' else ...['x', 'y'],
    if (action == 'text') 'value',
    if (action == 'scroll') ...['dx', 'dy'],
    if (action == 'drag') ...['toX', 'toY'],
  };
  if (!keys.containsAll(params.keys)) return false;
  for (final key in keys) {
    final value = params[key];
    if (key == 'action') continue;
    if (key == 'node') {
      if (value is! String ||
          !RegExp(r'^[A-Za-z0-9-]{1,48}$').hasMatch(value)) {
        return false;
      }
    } else if (key == 'value') {
      if (value is! String || value.length > 4096) return false;
    } else if (!params.containsKey(key) && (key == 'dx' || key == 'dy')) {
      continue;
    } else if (value is! num || !value.isFinite) {
      return false;
    }
  }
  return action != 'scroll' ||
      params.containsKey('dx') ||
      params.containsKey('dy');
}

/// Fail closed on unexpected replies. In particular, never forward diagnostics,
/// project data, or arbitrary extra fields from a child as a control result.
bool _validResult(Map<String, dynamic> data, bool inspect) {
  if (!inspect) return data.length == 1 && data['ok'] == true;
  final nodes = data['nodes'];
  if (data.length != 3 ||
      data['width'] is! num ||
      data['height'] is! num ||
      nodes is! List ||
      nodes.length > 512) return false;
  for (final node in nodes) {
    if (node is! Map ||
        node['id'] is! String ||
        node['label'] is! String ||
        (node['label'] as String).length > 240) return false;
    for (final e in node.entries) {
      final v = e.value;
      final valid = switch (e.key) {
        'id' => v is String && RegExp(r'^[A-Za-z0-9-]{1,48}$').hasMatch(v),
        'label' => true,
        'role' => v is String && RegExp(r'^[a-z]{1,28}$').hasMatch(v),
        'x' ||
        'y' ||
        'left' ||
        'top' ||
        'width' ||
        'height' =>
          v is num && v.isFinite,
        'actions' => v is List &&
            v.length <= _gestures.length &&
            v.every(_gestures.contains),
        'enabled' ||
        'checked' ||
        'selected' ||
        'readOnly' ||
        'focused' ||
        'protected' ||
        'expanded' =>
          v is bool,
        _ => false,
      };
      if (!valid) return false;
    }
  }
  return true;
}

/// Per-process handle. A reopened document always gets a fresh random ID.
/// One outstanding operation per window, so a late reply cannot finish or
/// overtake a different gesture. Process exit cancels the wait immediately.
class McpWindowLink {
  static final _random = Random.secure();
  final id = List.generate(
      16, (_) => _random.nextInt(256).toRadixString(16).padLeft(2, '0')).join();
  int _serial = 0;
  bool _closed = false, _inspect = false;
  Map<String, String>? _nodeIds;
  Completer<Map<String, dynamic>>? _pending;
  bool get busy => _pending != null;

  Future<Map<String, dynamic>> request(Map<String, dynamic> params,
      void Function(Map<String, dynamic>) write) async {
    if (_closed || busy || !_valid(params)) throw mcpWindowUnavailable;
    final args = Map<String, dynamic>.of(params);
    _inspect = args['action'] == 'inspect';
    if (args['action'] != 'focus') {
      final previous = _nodeIds;
      _nodeIds = null;
      if (!_inspect && previous == null) throw mcpWindowUnavailable;
      if (args['node'] != null) {
        final local = previous?[args['node']];
        if (local == null) throw mcpWindowUnavailable;
        args['node'] = local;
      }
    }
    final seq = ++_serial;
    final wait = _pending = Completer<Map<String, dynamic>>();
    try {
      write({
        'type': 'mcp',
        'window': id,
        'serial': seq,
        'expires': DateTime.now().add(_limit).millisecondsSinceEpoch,
        'params': args,
      });
      final result = await wait.future.timeout(_limit);
      if (_closed || seq != _serial) throw mcpWindowUnavailable;
      if (!_inspect) return result;

      // Control IDs are generated in separate processes and can coincide. Bind
      // each public handle to this window and this particular inspection.
      final local = <String, String>{};
      final nodes = <Map<String, dynamic>>[];
      for (final node in (result['nodes'] as List).cast<Map>()) {
        final key = '$id-${_serial.toRadixString(36)}-${nodes.length}';
        local[key] = node['id'] as String;
        nodes.add({...node.cast<String, dynamic>(), 'id': key});
      }
      _nodeIds = local;
      return {...result, 'nodes': nodes};
    } catch (_) {
      throw mcpWindowUnavailable;
    } finally {
      _pending = null;
    }
  }

  void accept(Map packet) {
    final wait = _pending;
    if (_closed ||
        wait == null ||
        wait.isCompleted ||
        packet['type'] != 'mcpReply' ||
        packet['window'] != id ||
        packet['serial'] != _serial) return;
    final result = packet['result'];
    if (result is Map<String, dynamic> && _validResult(result, _inspect)) {
      wait.complete(result);
    } else {
      wait.completeError(mcpWindowUnavailable);
    }
  }

  void invalidate([void Function(Map<String, dynamic>)? write]) {
    if (_closed || _serial == 0) return;
    _nodeIds = null;
    final barrier = ++_serial;
    if (_pending?.isCompleted == false) {
      _pending!.completeError(mcpWindowUnavailable);
    }
    try {
      write?.call({'type': 'mcpClear', 'window': id, 'serial': barrier});
    } catch (_) {
      // Local revocation still takes effect if the child has already left.
    }
  }

  void close() {
    invalidate();
    _closed = true;
  }
}

/// Runs inside the child. Do not await this in the pipe reader: a gesture may
/// trigger a normal editor API request, whose reply arrives on that same pipe.
class McpChildBridge {
  McpChildBridge(this.execute, this.available, this.send, {this.onClose});
  factory McpChildBridge.forWindow(
      bool Function() available, void Function(Map<String, dynamic>) send) {
    McpControls? controls;
    return McpChildBridge(
        (params) => (controls ??= McpControls()).execute(params),
        available,
        send, onClose: () {
      final old = controls;
      controls = null;
      old?.dispose();
    });
  }
  final void Function()? onClose;
  final Future<Map<String, dynamic>> Function(Map<String, dynamic>) execute;
  final bool Function() available;
  final void Function(Map<String, dynamic>) send;
  String? _window;
  int _last = 0;
  bool _closed = false, _busy = false;

  Future<void> receive(Map frame, {bool validView = true}) async {
    final id = frame['window'], seq = frame['serial'];
    if (_closed ||
        !const {'mcp', 'mcpClear'}.contains(frame['type']) ||
        id is! String ||
        !RegExp(r'^[0-9a-f]{32}$').hasMatch(id) ||
        seq is! int ||
        (_window != null && _window != id)) return;
    if (frame['type'] == 'mcpClear') {
      if (seq > _last) {
        _last = seq;
        onClose?.call();
      }
      return;
    }
    final params = frame['params'], expiry = frame['expires'];
    final reply = <String, dynamic>{
      'type': 'mcpReply',
      'window': id,
      'serial': seq
    };
    bool current() =>
        !_closed &&
        _last <= seq &&
        available() &&
        expiry is int &&
        expiry > DateTime.now().millisecondsSinceEpoch;
    if (validView &&
        !_busy &&
        seq > _last &&
        current() &&
        params is Map<String, dynamic> &&
        _valid(params)) {
      _window = id;
      _last = seq;
      _busy = true;
      try {
        final result = params['action'] == 'focus'
            ? await _focus()
            : await execute(params);
        if (current() && _validResult(result, params['action'] == 'inspect')) {
          reply['result'] = result;
        }
      } catch (_) {
        // Only the absence of a result is reported. Never serialize exceptions.
      } finally {
        _busy = false;
      }
    }
    if (!_closed) {
      try {
        send(reply);
      } catch (_) {
        // The owner may have closed the pipe during the gesture.
      }
    }
  }

  Future<Map<String, dynamic>> _focus() async {
    await const MethodChannel('crystal/workspace').invokeMethod<void>('focus');
    // Windows may choose to flash the taskbar instead. Never infer focus from
    // a successful channel call or simulate actions on an inactive surface.
    for (var i = 0; i < 20 && !_closed; i++) {
      if (WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed) {
        return {'ok': true};
      }
      await Future<void>.delayed(const Duration(milliseconds: 40));
    }
    throw mcpWindowUnavailable;
  }

  void close() {
    if (_closed) return;
    _closed = true;
    onClose?.call();
  }
}
