part of '../main.dart';

final _publicControls = <String>{
  for (final cmd in commandRegistry) ...[
    cmd.zh,
    cmd.en,
    cmd.areaLabel(false),
    cmd.areaLabel(true),
    cmd.groupLabel(false),
    cmd.groupLabel(true),
    for (final step in cmd.steps) ...[step.zh, step.en]
  ],
  '取消',
  '关闭',
  '返回',
  '确定',
  '选择',
  '上一步',
  '下一步',
  '应用',
  '重置',
  '刷新',
  '继续',
  '预览',
  '归档',
  '保存',
  '另存为',
  '复制',
  '编辑',
  '添加',
  '删除',
  '打开',
  '开始',
  '导入',
  '导出',
  '继续核对',
  '自动识别并预览',
  '按此定义导入',
  '选择位置并导出',
  '确认保存',
  '仅导入',
  '启用',
  '停用',
  '停止',
  '重试',
  '图',
  '原始数据',
  '结果表',
  '图与分析',
  '普通表格',
  '新建样品',
  'Cancel',
  'Close',
  'Back',
  'Apply',
  'Reset',
  'Continue',
  'Next',
  'Preview',
  'Save',
  'Open',
  'Import',
  'Export',
  'Add',
  'Select',
  'Confirm',
  'Run',
  'Create',
  'Stop',
  'Retry',
  'Settings',
};

/// A control snapshot exposes public button names and layout by default.
/// Text entered by a researcher, sample names, paths and table rows are not
/// part of the public-label set. The user can release a reviewed view once.
Map<String, dynamic> publicMcpControls(Map<String, dynamic> snapshot) => {
      'width': snapshot['width'],
      'height': snapshot['height'],
      'nodes': [
        for (final node in snapshot['nodes'] as List)
          {
            for (final key in const [
              'id',
              'role',
              'x',
              'y',
              'left',
              'top',
              'width',
              'height',
              'enabled',
              'actions',
              'protected',
              'readOnly',
              'expanded',
              'focused'
            ])
              if (node.containsKey(key)) key: node[key],
            if (node['role'] != 'input' &&
                _publicControls.contains(node['label']))
              'label': node['label']
          }
      ]
    };

extension _HomeMcp on _HomePageState {
  void _resetMcp() {
    _mcpControls?.dispose();
    _mcpControls = null;
    _editors?.invalidateMcp();
    CrystalWindows.invalidateMcpPanels();
  }

  Future<Map<String, dynamic>> _mcpOperation(String action,
      Map<String, dynamic> params, bool Function() authorized) async {
    if (!mounted ||
        !_apiReady ||
        _exitWork != null ||
        (_setupOpen && action != 'ui' && action != 'status') ||
        !authorized()) {
      throw const McpIssue('工作台正在启动、退出或初始化。');
    }
    final children = [...?_editors?.mcpWindows, ...CrystalWindows.mcpPanels];
    switch (action) {
      case 'status':
        return {
          'state': 'connected',
          'busy': _commandContext().busy,
          'windows': [
            {'id': 'main', 'tool': 'workspace'},
            ...children
          ],
          'dialog': ModalRoute.isCurrentOf(context) != true,
        };
      case 'open':
        final id = params['id'];
        if (id is! String ||
            !commandRegistry
                .any((cmd) => cmd.id == id || cmd.steps.any((s) => s.id == id)))
          throw const McpIssue('未登记的命令。');
        final cmd = commandById(id);
        if (ModalRoute.isCurrentOf(context) != true) {
          throw const McpIssue('请先完成当前对话框中的操作。');
        }
        if (cmd.disabled(_commandContext(), english: _studio.en) != null) {
          throw const McpIssue('当前命令不可用，请确认前置条件、样品类型及任务状态。');
        }
        _resetMcp();
        // Do not await a modal route. The client must be able to inspect the
        // newly opened dialog and continue with a separate user gesture.
        unawaited(_studio.run(cmd.id));
        return {
          'submitted': true,
          'command': cmd.id,
          if (cmd.id != id) 'editorStep': id
        };
      case 'ui':
        final window = params['window'] ?? 'main';
        final gesture = Map<String, dynamic>.from(params)..remove('window');
        if (containsMcpCredential(gesture)) {
          throw const McpIssue('请在本机处理凭据。');
        }
        final details = gesture.remove('details') ?? false;
        final inspect = gesture['action'] == 'inspect';
        if (details is! bool || details && !inspect || window is! String) {
          throw const McpIssue('请核对窗口和查看方式。');
        }
        Map<String, dynamic> reply;
        try {
          if (window == 'main') {
            if (gesture['action'] == 'focus' && gesture.length == 1) {
              await _HomePageState._sessionChannel.invokeMethod<void>('focus');
              return {'submitted': true};
            }
            reply = await (_mcpControls ??= McpControls()).execute(gesture);
          } else if (_editors?.mcpWindows.any((w) => w['id'] == window) ==
              true) {
            reply = await _editors!.mcpAction(window, gesture);
          } else if (CrystalWindows.mcpPanels.any((w) => w['id'] == window)) {
            reply = await CrystalWindows.mcpPanelAction(window, gesture);
          } else {
            throw const McpIssue('窗口编号已失效。请重新列出窗口。');
          }
        } on FormatException catch (e) {
          throw McpIssue(e.message);
        }
        if (!inspect) return {'performed': true};
        if (!details) return publicMcpControls(reply);
        reply = shareableMcp(reply) as Map<String, dynamic>;
        if (!mounted ||
            !authorized() ||
            !await reviewMcpData(
                context, _mcp, '$window · inspect', reply, _studio.en,
                outgoing: true) ||
            !authorized()) {
          _resetMcp();
          throw const McpIssue('本次窗口内容未发送。');
        }
        return reply;
      case 'request':
        return _mcpRequest(params, authorized);
      default:
        throw const McpIssue('未登记的工作台操作。');
    }
  }

  Future<Map<String, dynamic>> _mcpRequest(
      Map<String, dynamic> params, bool Function() authorized) async {
    final verb = params['verb'], name = params['route'];
    final data = params['params'] ?? <String, dynamic>{};
    final send = params['reply'] ?? 'result';
    if (name is! String ||
        verb is! String ||
        !mcpRoutes.contains('$verb $name') ||
        data is! Map<String, dynamic> ||
        !const {'none', 'result'}.contains(send) ||
        params.keys.any(
            (k) => !const {'route', 'verb', 'params', 'reply'}.contains(k))) {
      throw const McpIssue('只可调用已登记的工作台接口。');
    }
    if (verb == 'GET' &&
        data.values.any((v) => v is! String && v is! num && v is! bool)) {
      throw const McpIssue('查询参数仅支持文本、数值和布尔值。');
    }
    if (containsMcpCredential(data)) {
      throw const McpIssue('请勿通过客户端提交凭据，请使用工作台的本机设置。');
    }
    // A relay cannot approve an outbound assistant send. Use the normal
    // assistant editor, which shows the actual payload to a person locally.
    if (name == 'assistant' && data['action'] == 'send') {
      throw const McpIssue('请从科研助手打开数据发送预览，由本人确认。');
    }
    if (name == 'data' && verb == 'POST') {
      throw const McpIssue('请用 data.root 命令通过设置切换工作目录。');
    }
    if (!mounted ||
        !authorized() ||
        !await reviewMcpData(context, _mcp, '$verb $name', data, _studio.en,
            outgoing: false) ||
        !authorized()) {
      throw const McpIssue('本次操作未执行。');
    }
    _resetMcp();
    final path =
        Uri(pathSegments: ['', 'api', 'desktop', ...name.split('/')]).path;
    Object? result;
    try {
      result = verb == 'GET'
          ? await api.getJson(Uri(
                  path: path,
                  queryParameters: data.isEmpty
                      ? null
                      : <String, String>{
                          for (final e in data.entries)
                            e.key: e.value.toString()
                        })
              .toString())
          : await api.postJson(path, data);
    } on ExportCancelled {
      return {'cancelled': true};
    } on ApiError catch (e) {
      final info = chartMessage(e.toString());
      if (mounted) _notify(info);
      throw const McpIssue('请求未完成，详情见工作台。请检查输入后再继续。');
    }
    if (!authorized() || !mounted) throw const McpIssue('本机操作已完成，连接已失效。');
    if (send == 'none') return {'completed': true, 'shared': false};
    final reviewed = shareableMcp(result);
    if (!await reviewMcpData(context, _mcp, '$verb $name', reviewed, _studio.en,
            outgoing: true) ||
        !authorized()) return {'completed': true, 'shared': false};
    return {'completed': true, 'shared': true, 'data': reviewed};
  }
}
