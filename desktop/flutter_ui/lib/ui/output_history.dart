import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';

const outputPath = '/api/desktop/project/outputs';

class OutputHistory extends StatefulWidget {
  const OutputHistory(
      {super.key,
      required this.api,
      required this.project,
      required this.items,
      required this.methods,
      this.allowSource=false,this.english = false});
  final Api api;
  final bool english,allowSource;
  final String project;
  final List items;
  final Map<String, String> methods;
  @override
  State<OutputHistory> createState() => _OutputHistoryState();
}

class _OutputHistoryState extends State<OutputHistory> {
  bool busy = false;
  static const kinds = {
    'gsas_xye': 'GSAS-II 交换文件',
    'jcamp_block': 'JCAMP-DX 单谱块（ZIP）',
    'text_signals': '仪器文本已选信号（ZIP）',
    'jws_signals': 'JWS 全通道（ZIP）',
    'publication': '图表包',
    'panels': '多子图',
    'batch': '批次图表包',
    'report': '样品报告',
    'spectrum_csv': '光谱选区（CSV）',
    'spectrum_svg': '光谱选区（SVG 矢量图）',
    'csv': 'CSV',
    'json': 'JSON'
  };

  Future<void> verify(Map item, [String? result,bool locate=false]) async {
    if (busy) return;
    setState(() => busy = true);
    try {
      final data = await widget.api.postJson(outputPath, {
        'action': 'verify',
        'project': widget.project,
        'output': item['id'],
        if (result != null) 'result': result
      });
      if (!mounted) return;
      if(locate && widget.allowSource && data['status']=='verified' && data['spectrum'] is Map &&
          data['spectrum']['source']?['project']==widget.project && data['spectrum']['result']==null){
        Navigator.pop(context,Map<String,dynamic>.from(data['spectrum']));
        return;
      }
      const messages = {
        'verified': '文件校验一致',
        'changed': '文件内容已变更，未加载预览',
        'missing': '当前数据目录找不到该文件'
      };
      await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
                  title: Text(messages[data['status']] ?? '未核验'),
                  content: SizedBox(
                      width: 680,
                      child: SingleChildScrollView(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                            if (data['image'] != null)
                              SizedBox(
                                  height: 360,
                                  child: InteractiveViewer(
                                      maxScale: 6,
                                      child: Image.memory(
                                          base64Decode(data['image']),
                                          fit: BoxFit.contain))),
                            if(data['spectrum'] case final Map item)...[
                              SelectableText("${item['source']['name']} · ${widget.english?'Channel':'通道'} ${item['source']['channel']+1}"),
                              SelectableText("${item['range'].join(' – ')} ${item['source']['x_unit']} · ${item['points']} ${widget.english?'points':'点'}"),
                              const Divider()
                            ],
                            Text(widget.english?'Project copy':'项目归档副本'),
                            SelectableText(data['path']),
                            const SizedBox(height: 10),
                            Text(switch(data['external_status']){
                              'present'=>'外部副本仍在原位置，文件标识、大小和修改时间未变。',
                              'changed'=>'外部副本可能已变更，请重新核对。下方校验值仅针对项目副本。',
                              'missing'=>'外部副本已移动或删除。可从来源结果重新另存。',
                              'unavailable'=>'暂时无法访问外部副本，请检查目录权限或连接。',
                              _=>'本次会话没有外部位置记录。请自行核对另存副本。'
                            }),
                            const SizedBox(height: 10),
                            SelectableText('导出时 SHA-256\n${item["sha256"]}'),
                            if (data['status'] == 'changed')
                              SelectableText('当前 SHA-256\n${data["actual"]}')
                          ]))),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('关闭'))
                  ]));
    } catch (e) {
      if (mounted)
        await showDialog<void>(
            context: context,
            builder: (ctx) => AlertDialog(
                    title: const Text('无法核验文件'),
                    content: SelectableText(e.toString()),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(ctx),
                          child: const Text('关闭'))
                    ]));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget entry(Map item) {
    final graph = ['publication', 'batch', 'panels'].contains(item['kind']);
    final jcamp = item['kind'] == 'jcamp_block';
    final signals = item['kind'] == 'text_signals';
    final jws = item['kind'] == 'jws_signals';
    final raw=const {'spectrum_csv','spectrum_svg'}.contains(item['kind'])&&item['results'].isEmpty;
    final label = item['kind'] == 'spectrum_csv' && widget.english ? 'Spectrum selection (CSV)'
        : item['kind'] == 'spectrum_svg' && widget.english ? 'Spectrum selection (vector SVG)'
        : jws && widget.english ? 'JWS all channels (ZIP)'
        : signals && widget.english ? 'Mapped text signals (ZIP)'
        : jcamp && widget.english ? 'JCAMP-DX single block (ZIP)' : kinds[item['kind']] ?? item['kind'];
    return ExpansionTile(
        title: Text('$label · ${item["created"]}'),
        subtitle: Text(raw
            ? '${item["filename"]} · ${widget.english?"Original selection":"原件选区"}'
            :jws
            ? '${item["filename"]} · ${widget.english ? "Native scan order, JDX per channel and CSV" : "原始扫描方向、逐通道 JDX 和完整 CSV"}'
            : signals
            ? '${item["filename"]} · ${widget.english ? "JDX per signal and CSV with source lines" : "逐通道 JDX 与原始行号 CSV"}'
            : jcamp
            ? '${item["filename"]} · ${widget.english ? "Selected block only" : "仅所选块"}'
            : '${item["filename"]} · ${item["results"].length} 条记录'),
        children: [
          Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                  onPressed: busy ? null : () => verify(item),
                  icon: const Icon(Icons.fact_check_outlined),
                  label: const Text('核验文件与路径'))),
          if(raw&&widget.allowSource)Align(alignment:Alignment.centerLeft,
            child:TextButton.icon(key:ValueKey('output-source-${item["id"]}'),
              onPressed:busy?null:()=>verify(item,null,true),icon:const Icon(Icons.my_location_outlined),
              label:Text(widget.english?'Verify and locate original range':'核验并定位原件选区'))),
          for (final link in item['results'])
            ListTile(
                title: Text(
                    '${widget.methods[link["operation"]] ?? link["operation"]} · v${link["version"] ?? "?"} · ${link["source"]}'),
                subtitle: Text('查看分析结果 · ${link["result"]}'),
                onTap:
                    busy ? null : () => Navigator.pop(context, link['result']),
                trailing: graph
                    ? TextButton(
                        onPressed:
                            busy ? null : () => verify(item, link['result']),
                        child: const Text('核验并看原图'))
                    : null)
        ]);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('导出历史与来源'),
          content: SizedBox(
              width: 720,
              height: 480,
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('核验与预览使用项目副本。外部另存位置仅在本次运行中检查，不随项目迁移。'),
                    if (busy && ModalRoute.isCurrentOf(context)!=false) const LinearProgressIndicator(),
                    if (widget.items.isEmpty) const Text('当前样品尚无导出记录。'),
                    Expanded(
                        child: ListView.builder(
                            itemCount: widget.items.length,
                            itemBuilder: (_, i) => entry(widget.items[i])))
                  ])),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('关闭'))
          ]);
}
