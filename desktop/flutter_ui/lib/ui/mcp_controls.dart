import 'dart:async';
import 'dart:ui' as ui;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/scheduler.dart';

// Only the host authorizes requests. This adapter has no desktop input,
// clipboard, process, storage, network or platform-channel capability.
class _ControlError extends FormatException {
  const _ControlError(super.message);
}

Never _reject([String why = '控件已更改或不可操作，请重新检查当前窗口。']) =>
    throw _ControlError(why);

const _gestures = {
  'tap',
  'doubleTap',
  'longPress',
  'drag',
  'hover',
  'scroll',
  'text'
};
final _privateLabel = RegExp(
  r'密码|口令|令牌|密钥|私钥|验证码|凭据|私密|隐私|身份证|手机号|银行卡|授权码|安全码|电子邮箱|剪贴板|粘贴|'
  r'pass(?:word|phrase|code)|secret|credential|token|api[ _-]?key|private[ _-]?key|'
  r'one[ _-]?time[ _-]?code|personal[ _-]?(?:info|id)|private|sensitive|clipboard|paste',
  caseSensitive: false,
);

String _short(String value) {
  final text = value.replaceAll(RegExp(r'\s+'), ' ').trim();
  if (text.length <= 240) return text;
  final end = text.codeUnitAt(238);
  return '${text.substring(0, end >= 0xd800 && end <= 0xdbff ? 238 : 239)}…';
}

bool _sensitive(
        bool obscure, TextInputType? type, Iterable<String>? autofill) =>
    obscure ||
    type == TextInputType.visiblePassword ||
    type == TextInputType.phone ||
    type == TextInputType.emailAddress ||
    type == TextInputType.streetAddress ||
    (autofill != null && autofill.isNotEmpty);

/// Resolve interactive elements using public production APIs. A widget's
/// existence alone never makes it visible or eligible for an action.
class _Control {
  _Control(
      this.element, this.box, this.bounds, this.role, this.label, this.enabled);
  final Element element;
  final RenderBox box;
  final Rect bounds;
  final String role;
  String label;
  bool enabled;
  bool masked = false, hasNestedControl = false;
  bool? selected, checked, expanded, readOnly, focused;
  EditableTextState? editor;
  final actions = <String>{};
  late Offset point;

  void describe(String? text) {
    if (text == null || text.isEmpty || masked) return;
    if (_privateLabel.hasMatch(text)) {
      masked = true;
      return;
    }
    if (label.isEmpty) label = _short(text);
  }

  bool get available => enabled && !masked;
  bool get field => role == 'input';

  Map<String, dynamic> data(String id) => {
        'id': id,
        'role': role,
        'label': masked ? '受保护' : label,
        'x': point.dx,
        'y': point.dy,
        'left': bounds.left,
        'top': bounds.top,
        'width': bounds.width,
        'height': bounds.height,
        'enabled': available,
        'actions': available ? actions.toList() : <String>[],
        if (masked) 'protected': true,
        if (available && checked != null) 'checked': checked,
        if (available && selected != null) 'selected': selected,
        if (available && expanded != null) 'expanded': expanded,
        if (!masked && readOnly != null) 'readOnly': readOnly,
        if (!masked && focused != null) 'focused': focused,
      };

  bool matches(_Control previous) =>
      identical(element, previous.element) &&
      identical(box, previous.box) &&
      identical(editor, previous.editor) &&
      bounds == previous.bounds &&
      point == previous.point &&
      role == previous.role &&
      label == previous.label &&
      available == previous.available &&
      checked == previous.checked &&
      selected == previous.selected &&
      expanded == previous.expanded &&
      readOnly == previous.readOnly &&
      actions.length == previous.actions.length &&
      actions.containsAll(previous.actions);
}

class _Screen {
  _Screen(this.view) : viewport = Offset.zero & view.size {
    final root = WidgetsBinding.instance.rootElement;
    if (root == null || viewport.isEmpty || !viewport.isFinite) _reject();
    _walk(root);
    for (final item in _items) {
      if (item.masked) {
        item.label = '';
        item.editor = null;
      }
      if (!item.available) _forbidden.add(item.box);
    }
    // Keep controls in preference to incidental text on dense workbenches.
    for (final textOnly in [false, true]) {
      for (final item in _items) {
        if (visible.length == 512) return;
        if ((item.role == 'text') != textOnly) continue;
        if (item.role == 'control' &&
            item.hasNestedControl &&
            item.label.isEmpty &&
            !item.actions.contains('drag') &&
            !item.actions.contains('scroll')) continue;
        if (item.field && item.editor == null) item.actions.remove('text');
        for (final p in _samples(item.bounds)) {
          final path = _path(p);
          if (!path.contains(item.box)) continue;
          if (item.available && path.any(_forbidden.contains)) continue;
          item.point = p;
          visible.add(item);
          break;
        }
      }
    }
  }

  final RenderView view;
  final Rect viewport;
  final _items = <_Control>[];
  final _forbidden = <RenderObject>{};
  final visible = <_Control>[];

  // A hit on a translucent overlay can also contain the sibling *behind* it.
  // Keep only the frontmost hit and its branch, not all targets in the result.
  List<RenderObject> _path(Offset p) {
    final result = HitTestResult();
    WidgetsBinding.instance.hitTestInView(result, p, view.flutterView.viewId);
    final hit = result.path.map((e) => e.target).whereType<RenderObject>();
    final path = <RenderObject>[];
    for (var box = hit.firstOrNull; box != null; box = box.parent) {
      path.add(box);
    }
    return path;
  }

  Iterable<Offset> _samples(Rect rect) sync* {
    yield rect.center;
    for (final d in const [.2, .8, .04, .96]) {
      yield Offset(rect.left + d * rect.width, rect.center.dy);
      yield Offset(rect.center.dx, rect.top + d * rect.height);
    }
  }

  // Do not derive a control from its coordinates alone: the same viewport
  // point may have been taken by a different dialog, row or nested button.
  _Control at(Offset p, String action) {
    if (!viewport.contains(p)) _reject();
    final path = _path(p);
    if (path.any(_forbidden.contains)) _reject();
    for (final box in path) {
      for (final c in visible) {
        if (!identical(c.box, box) || !c.bounds.contains(p)) continue;
        if (c.available && c.actions.contains(action)) return c;
        if (c.role != 'text' &&
            c.role != 'scroll' &&
            action != 'scroll' &&
            action != 'hover' &&
            (c.field || c.actions.contains('tap'))) _reject();
      }
    }
    _reject();
  }

  void checkDestination(Offset p) {
    if (!viewport.contains(p)) _reject();
    final path = _path(p);
    if (path.isEmpty || path.any(_forbidden.contains)) _reject();
  }

  _Control? _create(
      Element e, String role, String? label, Iterable<String> actions,
      {bool enabled = true}) {
    final render = e.findRenderObject();
    if (render is! RenderBox ||
        !render.attached ||
        !render.hasSize ||
        render.owner != view.owner ||
        render.size.isEmpty) return null;
    final bounds = MatrixUtils.transformRect(
        render.getTransformTo(null), Offset.zero & render.size);
    if (!bounds.isFinite || !bounds.overlaps(viewport)) return null;
    final item =
        _Control(e, render, bounds.intersect(viewport), role, '', enabled)
          ..describe(label);
    item.actions.addAll(actions);
    _items.add(item);
    return item;
  }

  void _block(Element e) {
    final box = e.findRenderObject();
    if (box != null) _forbidden.add(box);
  }

  void _walk(Element e,
      [_Control? parent,
      String? hint,
      bool raw = false,
      SemanticsProperties? state]) {
    if (!e.mounted) return;
    final w = e.widget;
    if (e is RenderObjectElement) {
      final ro = e.renderObject;
      if (!ro.attached || ro.parent?.paintsChild(ro) == false) return;
    }
    if (w is Offstage && w.offstage ||
        w is Opacity && w.opacity == 0 ||
        w is FadeTransition && w.opacity.value == 0 ||
        w is AbsorbPointer && w.absorbing ||
        w is IgnorePointer && w.ignoring ||
        w is ModalBarrier) {
      _block(e);
      return;
    }
    final nested = parent != null && parent.role != 'scroll';
    final custom = parent?.role == 'control';
    var current = parent;
    if (w is Semantics) {
      final p = w.properties;
      if (p.hidden == true) {
        _block(e);
        return;
      }
      if (p.obscured == true) {
        if (parent?.field == true) {
          parent!.masked = true;
        } else {
          _create(e, 'input', null, const [])?.masked = true;
        }
        _block(e);
        return;
      }
      if (p.enabled == false) _block(e);
      if (p.selected != null ||
          p.checked != null ||
          p.toggled != null ||
          p.expanded != null ||
          p.enabled != null) state = p;
      if (p.namesRoute != true && p.scopesRoute != true) {
        hint = p.label ?? p.tooltip ?? hint;
      }
      if (nested) {
        current!.checked ??= p.checked ?? p.toggled;
        current.selected ??= p.selected;
        current.expanded ??= p.expanded;
        if (p.button == true) current.describe(hint);
      }
    } else if (w is Tooltip) {
      if (w.excludeFromSemantics != true) {
        hint ??= w.message ?? w.richMessage?.toPlainText();
        if (nested) current!.describe(hint);
      }
    } else if (w is TextField) {
      final decoration = w.decoration;
      final label = decoration?.label;
      final caption =
          label is Text ? label.data ?? label.textSpan?.toPlainText() : null;
      current = _create(
          e,
          'input',
          decoration?.labelText ?? caption ?? decoration?.hintText ?? hint,
          const ['tap', 'hover'],
          enabled: w.enabled ?? decoration?.enabled ?? true);
      if (current == null) return;
      current.readOnly = w.readOnly;
      current.describe(decoration?.hintText);
      current.describe(hint);
      if (_sensitive(w.obscureText, w.keyboardType, w.autofillHints)) {
        current.masked = true;
      }
      if (current.masked) return;
      hint = null;
    } else if (w is EditableText) {
      final field = parent?.field == true
          ? parent
          : _create(e, 'input', hint, const ['tap', 'hover']);
      if (field == null) return;
      field.masked |=
          _sensitive(w.obscureText, w.keyboardType, w.autofillHints);
      field.readOnly = w.readOnly;
      field.focused = w.focusNode.hasFocus;
      if (!field.masked &&
          !w.readOnly &&
          w.focusNode.canRequestFocus &&
          e is StatefulElement &&
          e.state is EditableTextState) {
        field.editor = e.state as EditableTextState;
        field.actions.add('text');
      }
      // Never enumerate an input's rendered content, selection or controller.
      return;
    } else if ((w is ButtonStyleButton ||
            w is MaterialButton ||
            w is IconButton) &&
        parent?.role != 'button') {
      final (tap, hold, tip, selected) = switch (w) {
        ButtonStyleButton b => (
            b.onPressed != null,
            b.onLongPress != null,
            hint,
            null
          ),
        MaterialButton b => (
            b.onPressed != null,
            b.onLongPress != null,
            hint,
            false
          ),
        IconButton b => (
            b.onPressed != null,
            b.onLongPress != null,
            b.tooltip ?? hint,
            b.isSelected
          ),
        _ => (false, false, hint, null),
      };
      current = _create(
          e, 'button', tip, [if (tap) 'tap', if (hold) 'longPress', 'hover'],
          enabled: tap || hold);
      if (w is IconButton) current?.selected = selected;
      hint = null;
    } else if (w is Switch || w is Checkbox || w is Radio) {
      final (role, checked, enabled) = switch (w) {
        Switch s => ('switch', s.value, s.onChanged != null),
        Checkbox c => ('checkbox', c.value, c.onChanged != null),
        _ => ('radio', null, true),
      };
      current = _create(
          e, role, hint, ['tap', 'hover', if (w is Switch) 'drag'],
          enabled: enabled);
      current?.checked = checked;
      hint = null;
    } else if (w is Slider) {
      current = _create(
          e, 'slider', w.label ?? hint, const ['tap', 'hover', 'drag'],
          enabled: w.onChanged != null);
      hint = null;
    } else if (w is DropdownButton) {
      // Reading a typed ValueChanged<T> through DropdownButton<dynamic>
      // would require a contravariant cast. Only check for a null callback.
      final Object? onChanged = (w as dynamic).onChanged;
      current = _create(e, 'dropdown', hint, const ['tap', 'hover'],
          enabled: onChanged != null && (w.items?.isNotEmpty ?? false));
      hint = null;
    } else if (w is ListTile && (w.onTap != null || w.onLongPress != null)) {
      current = _create(
          e,
          'item',
          hint,
          [
            if (w.onTap != null) 'tap',
            if (w.onLongPress != null) 'longPress',
            'hover'
          ],
          enabled: w.enabled);
      current?.selected = w.selected;
      hint = null;
    } else if (w is Scrollable && (!nested || custom)) {
      if (w.physics?.allowUserScrolling != false) {
        current = _create(e, 'scroll', hint, const ['scroll', 'hover']);
      }
      hint = null;
    } else if (w is GestureDetector ||
        w is InkResponse ||
        w is MouseRegion && w.onHover != null ||
        w is Listener &&
            !raw &&
            (w.onPointerSignal != null ||
                w.onPointerMove != null ||
                w.onPointerHover != null)) {
      // Merge framework recognizers inside a named control. A recognizer
      // installed by a disabled button must never make it actionable again.
      final actions = <String>{};
      if (w is GestureDetector) {
        if (w.onTap != null || w.onTapUp != null || w.onTapDown != null)
          actions.add('tap');
        if (w.onDoubleTap != null || w.onDoubleTapDown != null)
          actions.add('doubleTap');
        if (w.onLongPress != null || w.onLongPressStart != null)
          actions.add('longPress');
        if (w.onPanUpdate != null ||
            w.onPanStart != null ||
            w.onScaleUpdate != null ||
            w.onHorizontalDragUpdate != null ||
            w.onVerticalDragUpdate != null) actions.add('drag');
      } else if (w is InkResponse) {
        if (w.onTap != null || w.onTapDown != null) actions.add('tap');
        if (w.onDoubleTap != null) actions.add('doubleTap');
        if (w.onLongPress != null) actions.add('longPress');
      } else if (w is MouseRegion) {
        actions.add('hover');
      } else if (w is Listener) {
        if (w.onPointerSignal != null) actions.add('scroll');
        if (w.onPointerDown != null || w.onPointerUp != null)
          actions.add('tap');
        if (w.onPointerMove != null) actions.add('drag');
        if (w.onPointerHover != null) actions.add('hover');
      }
      if (actions.isNotEmpty &&
          (!nested || custom) &&
          (parent?.role != 'scroll' ||
              actions.length != 1 ||
              !actions.contains('scroll'))) {
        current = _create(e, 'control', hint, {...actions, 'hover'});
        if (current != null && custom && current.bounds == parent!.bounds) {
          // Listener and GestureDetector often describe the same canvas.
          _items.removeLast();
          current = parent;
          current.actions.addAll(actions);
          current.describe(hint);
        }
      }
      if (actions.isNotEmpty) hint = null;
    } else if (w is Text || w is RichText || w is Icon) {
      final text = switch (w) {
        Text t => t.semanticsLabel ?? t.data ?? t.textSpan?.toPlainText(),
        RichText t => t.text.toPlainText(),
        Icon i => i.semanticLabel,
        _ => null,
      };
      if (nested && !(custom && parent.hasNestedControl)) {
        if (!parent.field) parent.describe(text);
      } else if (text?.trim().isNotEmpty == true || hint != null) {
        _create(e, 'text', text ?? hint, const []);
      }
      return;
    }
    if (current != null && current != parent) {
      if (custom) parent!.hasNestedControl = true;
      if (state != null) {
        current.selected ??= state.selected;
        current.checked ??= state.checked ?? state.toggled;
        current.expanded ??= state.expanded;
        current.enabled &= state.enabled != false;
        state = null;
      }
    }
    // The Listener created by RawGestureDetector is an implementation
    // detail. Its pointer-down handler exists even for a disabled detector.
    final skipListener = w is RawGestureDetector || raw && w is! Listener;
    e.visitChildElements(
        (child) => _walk(child, current, hint, skipListener, state));
  }
}

/// An authorized, one-window connection. Every operation consumes the previous
/// inspection, including coordinate-based requests and rejected attempts.
class McpControls with WidgetsBindingObserver {
  McpControls() {
    WidgetsBinding.instance.addObserver(this);
  }

  static int _serial = 0;
  static int _sequence = 0x31000000;
  final _binding = WidgetsBinding.instance;
  final int _device = ++_sequence;
  bool _busy = false, _disposed = false, _focused = true, _mouse = false;
  int? _down;
  int _viewId = 0, _epoch = 0;
  Offset _position = Offset.zero;
  Duration _time = Duration.zero;
  _Screen? _snapshot;
  Map<String, _Control> _ids = {};

  void dispose() {
    if (_disposed) return;
    _disposed = true;
    _binding.removeObserver(this);
    _snapshot = null;
    _ids.clear();
    _cancel();
  }

  @override
  void didChangeMetrics() {
    _snapshot = null;
    _ids.clear();
    _cancel();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) _cancel();
  }

  @override
  void didChangeViewFocus(ui.ViewFocusEvent event) {
    if (event.viewId != _viewId) return;
    _focused = event.state == ui.ViewFocusState.focused;
    if (!_focused) _cancel();
  }

  RenderView _foreground() {
    final view = _binding.renderViews.singleOrNull;
    if (_disposed ||
        !_focused ||
        _binding.lifecycleState != AppLifecycleState.resumed ||
        view == null ||
        !view.attached ||
        !view.hasConfiguration) {
      _reject('请先将目标窗口切到前台。');
    }
    _viewId = view.flutterView.viewId;
    return view;
  }

  void _emit(PointerEvent e) => _binding.handlePointerEvent(e);

  void _cancel() {
    _epoch++;
    final id = _down;
    _down = null;
    if (id != null) {
      _emit(PointerCancelEvent(
          pointer: id,
          device: _device,
          viewId: _viewId,
          kind: PointerDeviceKind.mouse,
          position: _position,
          timeStamp: _time));
    }
    if (_mouse) {
      _mouse = false;
      _emit(PointerRemovedEvent(
          device: _device,
          viewId: _viewId,
          kind: PointerDeviceKind.mouse,
          position: _position,
          timeStamp: _time));
    }
  }

  Future<void> _frame() async {
    if (_binding.hasScheduledFrame ||
        _binding.schedulerPhase != SchedulerPhase.idle) {
      await _binding.endOfFrame.timeout(const Duration(seconds: 2));
    }
    _foreground();
  }

  double _number(Object? n) {
    if (n is! num || !n.isFinite) _reject('请提供有效的逻辑像素坐标。');
    return n.toDouble();
  }

  Future<Map<String, dynamic>> execute(Map<String, dynamic> params) async {
    if (_disposed || _busy) _reject('窗口正在处理其他请求或已关闭。');
    _busy = true;
    final previous = _snapshot;
    final ids = _ids;
    _snapshot = null;
    _ids = {};
    try {
      // All accepted values are primitives. Freeze the request before the
      // first frame wait, even when the host reuses its transport map.
      params = Map<String, dynamic>.of(params);
      final a = params['action'];
      if (a is! String ||
          !(a == 'inspect' || a == 'back' || _gestures.contains(a))) {
        _reject('不支持此控件操作。');
      }
      final fields = {
        'action',
        if (_gestures.contains(a)) ...['node', 'x', 'y'],
        if (a == 'text') 'value',
        if (a == 'scroll') ...['dx', 'dy'],
        if (a == 'drag') ...['toX', 'toY'],
      };
      if (params.keys.any((k) => !fields.contains(k))) _reject('操作参数不匹配。');
      final view = _foreground();
      await _frame();
      if (!identical(view, _foreground())) _reject();
      final now = _Screen(view);
      if (a == 'inspect') {
        final tag = (++_serial).toRadixString(36);
        _snapshot = now;
        _ids = {for (final (i, n) in now.visible.indexed) 'n$tag-$i': n};
        return {
          'width': now.viewport.width,
          'height': now.viewport.height,
          'nodes': [
            for (final entry in _ids.entries) entry.value.data(entry.key)
          ],
        };
      }
      if (previous == null ||
          previous.view != view ||
          previous.viewport != now.viewport) {
        _reject('请先检查当前窗口，再执行一次操作。');
      }
      if (a == 'back') {
        if (previous.visible.length != now.visible.length ||
            now.visible.indexed
                .any((v) => !v.$2.matches(previous.visible[v.$1]))) _reject();
        // Only the route containing current keyboard focus may handle Back.
        // A dismiss barrier blocks the same operation that Escape would.
        final context = _binding.focusManager.primaryFocus?.context;
        final route = context == null ? null : ModalRoute.of(context);
        final nav = route?.navigator;
        if (route == null ||
            !route.isCurrent ||
            nav == null ||
            !nav.mounted ||
            !nav.canPop()) {
          _reject('当前窗口没有可返回的页面。');
        }
        if (route is! PageRoute && !route.barrierDismissible) {
          _reject('请使用对话框中的关闭或取消按钮。');
        }
        if (!await nav.maybePop()) _reject('当前页面无法返回。');
      } else {
        final byId = params.containsKey('node');
        if (byId && (params.containsKey('x') || params.containsKey('y')))
          _reject();
        final old = ids[params['node']];
        if (byId && (old == null || !old.available || !old.actions.contains(a)))
          _reject();
        final p =
            old?.point ?? Offset(_number(params['x']), _number(params['y']));
        final target = now.at(p, a);
        if (old != null
            ? !target.matches(old)
            : !previous.visible.any(target.matches)) _reject();
        if (a == 'text') {
          final value = params['value'];
          if (value is! String ||
              value.length > 4096 ||
              value.contains('\u0000')) {
            _reject('文本长度或内容无效。');
          }
          final editor = target.editor;
          if (editor == null || !editor.mounted || editor.widget.readOnly)
            _reject();
          if (!editor.widget.focusNode.hasFocus) {
            await _pointer('tap', now, target, p, params);
            await _frame();
          }
          final ready = _Screen(_foreground()).at(p, 'text');
          if (!identical(ready.editor, editor) ||
              !editor.mounted ||
              editor.widget.readOnly ||
              !editor.widget.focusNode.hasFocus) _reject();
          // Let EditableText run its normal formatters and change callbacks.
          editor.userUpdateTextEditingValue(
              TextEditingValue(
                  text: value,
                  selection: TextSelection.collapsed(offset: value.length)),
              SelectionChangedCause.keyboard);
        } else {
          await _pointer(a, now, target, p, params);
        }
      }
      return {'ok': true};
    } on FormatException catch (e) {
      _cancel();
      // No user-entered values, paths or control labels leave the action.
      if (e is _ControlError) rethrow;
      _reject();
    } catch (_) {
      _cancel();
      _reject();
    } finally {
      _busy = false;
    }
  }

  Future<void> _pointer(String action, _Screen screen, _Control target,
      Offset start, Map<String, dynamic> args) async {
    Offset? end, wheel;
    if (action == 'drag') {
      end = Offset(_number(args['toX']), _number(args['toY']));
      screen.checkDestination(end);
      if (end == start) _reject();
    } else if (action == 'scroll') {
      wheel = Offset(_number(args['dx'] ?? 0), _number(args['dy'] ?? 0));
      if (wheel == Offset.zero || wheel.distance > 4096) _reject('滚动距离无效。');
    }
    await _moveMouse(start);
    if (action == 'hover') return;
    if (!target.matches(_Screen(_foreground()).at(start, action))) _reject();
    if (wheel != null) {
      _emit(PointerScrollEvent(
          device: _device,
          viewId: _viewId,
          kind: PointerDeviceKind.mouse,
          position: start,
          scrollDelta: wheel,
          timeStamp: _time));
      return;
    }
    for (int i = 0; i < (action == 'doubleTap' ? 2 : 1); i++) {
      if (i > 0) {
        await _wait(65);
        if (!target.matches(_Screen(_foreground()).at(start, action)))
          _reject();
      }
      final pointer = _down = ++_sequence;
      _emit(PointerDownEvent(
          pointer: pointer,
          device: _device,
          viewId: _viewId,
          kind: PointerDeviceKind.mouse,
          position: start,
          timeStamp: _time));
      if (end != null) {
        for (var j = 1; j <= 12; j++) {
          await _wait(16);
          if (_down != pointer ||
              !target.element.mounted ||
              !target.box.attached) _reject();
          final next = Offset.lerp(start, end, j / 12)!;
          final delta = next - _position;
          _position = next;
          _emit(PointerMoveEvent(
              pointer: pointer,
              device: _device,
              viewId: _viewId,
              kind: PointerDeviceKind.mouse,
              position: next,
              delta: delta,
              buttons: kPrimaryMouseButton,
              timeStamp: _time));
        }
      } else {
        await _wait(32);
        // A focus handler can open a different route on pointer down.
        // Cancel rather than completing a click underneath that route.
        if (!target.matches(_Screen(_foreground()).at(start, action)))
          _reject();
        if (action == 'longPress') await _wait(528);
      }
      if (_down != pointer || !target.element.mounted || !target.box.attached)
        _reject();
      _down = null;
      _emit(PointerUpEvent(
          pointer: pointer,
          device: _device,
          viewId: _viewId,
          kind: PointerDeviceKind.mouse,
          position: _position,
          timeStamp: _time));
    }
  }

  Future<void> _wait(int millis) async {
    final epoch = _epoch;
    final delay = Duration(milliseconds: millis);
    await Future<void>.delayed(delay);
    if (epoch != _epoch) _reject();
    _time += delay;
    _foreground();
  }

  Future<void> _moveMouse(Offset p) async {
    final delta = _mouse ? p - _position : Offset.zero;
    _position = p;
    if (!_mouse) {
      _mouse = true;
      _emit(PointerAddedEvent(
          device: _device,
          viewId: _viewId,
          kind: PointerDeviceKind.mouse,
          position: p,
          timeStamp: _time));
    }
    _emit(PointerHoverEvent(
        device: _device,
        viewId: _viewId,
        kind: PointerDeviceKind.mouse,
        position: p,
        delta: delta,
        timeStamp: _time));
    await _wait(32);
    await _frame();
  }
}
