import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import 'studio_controls.dart';

class ReferenceDialog extends StatefulWidget {
  const ReferenceDialog({super.key,required this.api,required this.project,required this.result,
    this.english=false,this.browse=false,this.source,this.range,this.sample,this.digest});
  final Api api;
  final String project;
  final String? result,sample,digest;
  final bool english,browse;
  final Map? source;
  final List<num>? range;
  @override
  State<ReferenceDialog> createState() => _ReferenceDialogState();
}

class _ReferenceDialogState extends State<ReferenceDialog> {
  final query = TextEditingController();
  final tolerance = TextEditingController(text: '3');
  Map? response;
  String error = '';
  String? queryIssue, toleranceIssue;
  bool busy = false;
  String t(String zh,String en)=>widget.english?en:zh;
  String get unknown=>t('未记录','Not recorded');

  @override
  void dispose() {
    query.dispose();
    tolerance.dispose();
    super.dispose();
  }

  void clear() => setState(() {
    response = null;
    error = '';
    queryIssue = toleranceIssue = null;
  });

  bool _verified(Map reply){
    final trace=reply['trace'];
    if(trace==null)return !widget.browse && widget.digest==null;
    if(trace is! Map || trace['source'] is! Map)return false;
    final src=trace['source'];
    if(src['project']!=widget.project || src['kind']!='raman'||src['x_unit']!='cm⁻¹'||
       trace['result']!=widget.result||reply['mode']!=(widget.browse?'browse':'match')||
       widget.digest!=null&&trace['output_sha256']!=widget.digest)return false;
    if(widget.source case final Map requested){
      for(final key in ['asset','sha256','channel','parent','parent_sha256','metadata_sha256']){
        if(requested[key]!=src[key])return false;
      }
    }
    if(widget.range case final List<num> requested){
      final limits=reply['window'];
      if(limits is! List || limits.length!=2 || limits.first!=requested.first||limits.last!=requested.last)return false;
    }
    return true;
  }

  Future<void> search() async {
    if (busy) return;
    final value = double.tryParse(tolerance.text.trim());
    setState(() {
      response = null;
      error = '';
      queryIssue = query.text.trim().isEmpty || query.text.trim().length>120
        ? t('请输入矿物名或 RRUFF 编号（1–120 字符）。','Enter a mineral name or RRUFF ID (1–120 characters).') : null;
      toleranceIssue = !widget.browse && (value == null || !value.isFinite || value < .01 || value > 50)
          ? t('容差范围为 0.01–50 cm⁻¹。','Tolerance must be 0.01–50 cm⁻¹.') : null;
      busy = queryIssue == null && toleranceIssue == null;
    });
    if (!busy) return;
    try {
      final data = await widget.api.postJson('/api/desktop/project/reference', {
        'project': widget.project,
        if(widget.result!=null)'result':widget.result,
        if(widget.browse)'action':'browse',
        if(widget.result==null)...{'source':widget.source,'range':widget.range},
        'query': query.text.trim(),
        if(!widget.browse)'tolerance': value
      });
      if(data is! Map || !_verified(data)){
        throw FormatException(t('参考返回的样品、通道、选区或版本不符。请重新打开当前谱。',
          'The sample, channel, range or version has changed. Reopen the spectrum.'));
      }
      if (mounted) setState(() => response = data);
    } catch (e) {
      final message = e.toString();
      if (!mounted) return;
      setState(() {
        if (message.contains('缺少本地 RRUFF 拉曼数据包') || message.contains('尚未下载数据包')) {
          error = t('本机缺少 RRUFF 拉曼数据包，无法使用本地峰位索引。请在可选组件中导入已有的拉曼 ZIP 后重试。',
            'No local Raman pack. Import an existing RRUFF Raman ZIP in Optional components.');
        } else if (message.contains('RRUFF') && message.contains('索引') && (message.contains('缺少') || message.contains('不存在'))) {
          error = t('缺少本地 RRUFF 索引，请核对数据包并离线补建。','Missing RRUFF index. Check the local archive and rebuild its index.');
        } else {
          error = message;
        }
      });
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String numText(num v) => v.toStringAsFixed(3);
  String positions(List values)=>values.isEmpty?t('无','None'):values.cast<num>().map(numText).join(' · ');
  String describe(dynamic v)=>v==null||v==''?unknown:'$v';
  Future<void> copy(Map row)async{
    final data=response!;
    final clip={
      for(final k in ['trace','observed','algorithm','window','tolerance','mode','query','conditions','warnings'])
        if(data.containsKey(k))k:data[k],
      'candidate':row,'interpretation':'Reference peaks in the common range only. Not an identification.',
    };
    await Clipboard.setData(ClipboardData(text:const JsonEncoder.withIndent('  ').convert(clip)));
    if(mounted)ScaffoldMessenger.maybeOf(context)?.showSnackBar(
      SnackBar(content:Text(t('已复制本次来源、参数与参考峰依据。','Copied source, settings and reference evidence.'))));
  }

  Widget candidate(Map row) {
    final pairs = row['pairs'] as List;
    final other = row['unmatched'] as List;
    final wave = row['wavelength'] as String;
    final condition=widget.english?switch(row['condition']){'一致'=>'same','不同'=>'different',_=>'unknown'}:row['condition'];
    final phase=switch(row['phase']){'raw'=>t('原始扫描','raw'),'processed'=>t('处理谱','processed'),_=>t('处理状态未知','processing unknown')};
    final hits='${pairs.length}/${pairs.length + other.length}';
    final match=widget.browse?t('区间内 ${row['reference_count']} 个参考峰','${row['reference_count']} reference peaks in range'):
        t('命中 $hits 个实测峰','$hits observed peaks matched');
    final observed=(response!['observed'] as List? ?? []).cast<num>();
    return ExpansionTile(
        title: Text('${row["name"]} · ${row["id"]}   $match'),
        subtitle: Text(t('激光波长$condition · 参考 ${describe(wave)} · $phase',
          'Laser $condition · ${describe(wave)} · $phase')),
        expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
        childrenPadding: const EdgeInsets.fromLTRB(10,4,10,10),
        children: [
          if(row['overlap'] case final List limits)...[
            StudioValue(t('实际交集','Common interval'),'${limits.join(" – ")} cm⁻¹'),
            _PeakSticks(limits:limits,observed:observed,reference:(row['reference'] as List).cast<num>(),browse:widget.browse,english:widget.english),
            if(row['unit_basis']=='package')StudioNotice(t('文件未标明横轴单位，按 RRUFF 拉曼包约定显示 cm⁻¹，请核对原文件。',
              'No X unit in the file. Check the original before using the Raman package convention cm⁻¹.'),warning:true),
            if(row['outside'] case final List missing when missing.isNotEmpty)
              StudioValue(t('实测峰超出交集，未参与配对','Outside the common interval, excluded'),positions(missing)),
            StudioValue(t('参考谱覆盖','Reference coverage'),'${row['range'].join(" – ")} cm⁻¹ · ${row['points']} ${t("点","points")}'),
            StudioValue(t('谱型与方向','Type and orientation'),'Raman · ${describe(row['type'])} · ${describe(row['orientation'])}'),
            StudioValue(t('偏振与强度单位','Polarization and signal unit'),'${describe(row['polarization'])} · ${describe(row['y_unit'])}'),
            StudioValue(t('参考峰 / cm⁻¹','Reference / cm⁻¹'),positions(row['reference'])),
          ],
          if (pairs.isNotEmpty)
            SelectableText([
              t('实测 → 参考  (实测 − 参考) / cm⁻¹','Observed → reference  (observed − reference) / cm⁻¹'),
              for (final p in pairs)
                '${numText(p[0])} → ${numText(p[1])}  (${numText(p[0] - p[1])})'
            ].join('\n')),
          if(!widget.browse)...[
            SelectableText('${t("未解释峰","Unexplained peaks")} / cm⁻¹  ${positions(other)}'),
            if(row['error']!=null&&pairs.isNotEmpty)
              StudioValue(t('绝对偏差之和','Total absolute deviation'),'${numText(row['error'])} cm⁻¹'),
            if(row['unpaired_reference'] case final List miss)
              StudioValue(t('未配对的参考峰 / cm⁻¹','Unpaired references / cm⁻¹'),positions(miss)),
          ],
          const Divider(),
          SelectableText('${row["package"]} / ${row["entry"]}  ${row["type"]}'),
          if(row['citation']!=null)StudioValue(t('引用','Citation'),row['citation'],copy:true),
          if((row['url']??'')!='')StudioValue(t('资料链接','Source URL'),row['url'],copy:true),
          if(row['sha256']!=null)StudioValue('SHA-256',row['sha256'],copy:true),
          Align(alignment:Alignment.centerLeft,child:StudioAction(t('复制比对依据','Copy evidence'),Icons.copy,()=>copy(row),
            tip:t('包含原件标识、实验条件、摘要及参考峰，共享前请核对。','Includes source ID, conditions, digests and peak positions. Check before sharing.'))),
        ]);
  }

  @override
  Widget build(BuildContext context) {
    final data = response;
    final conditions = data?['conditions'] ?? {};
    final candidates = (data?['candidates'] as List? ?? const []).whereType<Map>();
    final noHits = !widget.browse && candidates.isNotEmpty &&
        candidates.every((row) => row['pairs'] is List && (row['pairs'] as List).isEmpty);
    final location=widget.source?['name']??data?['trace']?['source']?['name'];
    final range=widget.range;
    final narrow=MediaQuery.sizeOf(context).height<500;
    return AlertDialog(
      insetPadding:EdgeInsets.all(narrow?10:24),
      title:Text(widget.browse?t('按选区查 RRUFF','Browse RRUFF in range'):t('RRUFF 拉曼峰位证据','RRUFF Raman peak evidence')),
      content: SizedBox(width:720,height:540,child:ListView(children:[
        if(location!=null||widget.sample!=null)Padding(padding:const EdgeInsets.only(bottom:8),
          child:Text([if(widget.sample!=null)widget.sample!,if(location!=null)location,if(range!=null)'${range.join(' – ')} cm⁻¹'].join('   ›   '))),
        Wrap(spacing:12,runSpacing:8,crossAxisAlignment:WrapCrossAlignment.center,children:[
          SizedBox(width:245,child:TextField(
            controller:query,enabled:!busy,onChanged:(_)=>clear(),onSubmitted:(_)=>search(),
            decoration:InputDecoration(errorText:queryIssue,errorMaxLines:2,
              labelText:t('矿物名或 RRUFF 编号','Mineral name or RRUFF ID'),hintText:'Quartz'))),
          if(!widget.browse)SizedBox(width:145,child:TextField(
            controller:tolerance,enabled:!busy,onChanged:(_)=>clear(),onSubmitted:(_)=>search(),
            decoration:InputDecoration(errorText:toleranceIssue,errorMaxLines:3,labelText:t('容差 ± cm⁻¹','Tolerance ± cm⁻¹')))),
          FilledButton(onPressed:busy?null:search,child:Text(t('检索本地库','Search local library'))),
        ]),
        const SizedBox(height:10),
        Text(widget.browse?t('仅检索共同区间内的参考峰。未归档的强度或试算不参与匹配。请归档峰表或拟合后进行峰位配对。',
          'Reference positions in the common interval only. Archive a peak list or fit for matching. Drafts are excluded.'):
          t('按一对一命中数降序、总绝对偏差升序显示前 20 条。参考仅含主要峰，请复核波长、偏振与晶向，勿据此直接定名。',
            'Top 20 by one-to-one matches, then total absolute deviation. Check laser, orientation and polarization. Major peaks alone cannot identify a material.')),
        if (busy) ...[const LinearProgressIndicator(),Text(t('正在核对本机参考谱与区间。','Checking local scans and overlap.'))],
        if (error.isNotEmpty)StudioNotice(error,warning:true),
        if (data!=null) ...[
          const Divider(),
          Text(t('实测激光 ${conditions["laser_nm"] ?? "未知"} nm · 偏振 ${describe(conditions["polarization"])} · 方向 ${describe(conditions["direction"])}',
              'Laser ${conditions["laser_nm"]??"?"} nm · Polarization ${describe(conditions["polarization"])} · Orientation ${describe(conditions["direction"])}')),
          Text([t('区间 ${data["window"].join("–")} cm⁻¹','Interval ${data["window"].join("–")} cm⁻¹'),
            if(!widget.browse)t('容差 ±${data["tolerance"]} cm⁻¹','Tolerance ±${data["tolerance"]} cm⁻¹'),
            if(data['trace']?['version']!=null)'v${data['trace']['version']}',
            if(data['channel']!=null)t('通道 ${data['channel']+1}','Channel ${data['channel']+1}'),
            t('候选 ${data["total"]} 条','${data["total"]} candidates')
          ].join(' · ')),
          if(data['algorithm'] is Map)
            Text(t('参考按全谱 9 点平滑、7% 阈值、20 cm⁻¹ 名义间距取前 25 个主峰，然后保留交集。未命中不能排除矿物。',
              'References use 9-point smoothing, a 7% threshold and 20 cm⁻¹ nominal spacing. Only the strongest 25 peaks in the full scan are filtered to the overlap. Missing matches do not exclude a mineral.'),
              style:Theme.of(context).textTheme.bodySmall),
          if(data['excluded'] case final Map x when x['no_overlap']!=0||x['no_peaks']!=0)
            Text(t('无交集 ${x['no_overlap']} 条，交集内无参考峰 ${x['no_peaks']} 条。',
              'Disjoint scans ${x['no_overlap']} · No reference peaks in range ${x['no_peaks']}')),
          for(final warning in data['warnings'])StudioNotice(warning.toString(),warning:true),
          if(data['total']==0)
            Text(t('没有可比候选。请核对名称、编号和实测区间。仅凭这次查询无法确认索引是否完整。',
              'No comparable scans. Check name, ID, measured interval and index coverage.'))
          else if(noHits)
            Text(t('峰位零命中。已有可比参考峰，但当前容差内没有配对。请核对波数校准和测量条件。',
              'No pairs within tolerance. Review shift calibration, intervals and measurement conditions.')),
          for(final row in candidates)candidate(row),
        ]
      ])),
      actions:[TextButton(onPressed:()=>Navigator.pop(context),child:Text(t('关闭','Close')))]
    );
  }
}

/// Plot locations only. Line height is deliberately constant, since neither
/// an intensity scale nor a common instrument response is assumed.
class _PeakSticks extends StatelessWidget {
  const _PeakSticks({required this.limits,required this.observed,required this.reference,
    required this.browse,required this.english});
  final List limits;
  final List<num> observed,reference;
  final bool browse,english;
  @override Widget build(BuildContext context){
    final colors=Theme.of(context).colorScheme;
    return Padding(padding:const EdgeInsets.symmetric(vertical:8),
      child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text(browse?(english?'Reference positions only':'仅显示参考峰位'):
          (english?'Above · observed    Below · reference    Line height does not indicate intensity':
          '上方为实测峰位，下方为参考峰位。线高不表示强度。'),style:Theme.of(context).textTheme.bodySmall),
        SizedBox(height:browse?34:58,child:CustomPaint(painter:_SticksPainter(limits,
          observed,reference,colors.primary,colors.tertiary,colors.outline,browse))),
        Row(mainAxisAlignment:MainAxisAlignment.spaceBetween,children:[
          Flexible(child:Text('${limits.first}')),const Text('cm⁻¹'),Flexible(child:Text('${limits.last}'))
        ])
      ]));
  }
}

class _SticksPainter extends CustomPainter{
  _SticksPainter(this.limits,this.observed,this.reference,this.a,this.b,this.axis,this.browse);
  final List limits;
  final List<num> observed,reference;
  final Color a,b,axis;
  final bool browse;
  @override void paint(Canvas canvas,Size size){
    final lo=limits.first as num,hi=limits.last as num;
    if(!lo.isFinite||!hi.isFinite||hi<=lo||size.width<4)return;
    final y=browse?3.0:size.height/2;
    final paint=Paint()..color=axis;
    canvas.drawLine(Offset(0,y),Offset(size.width,y),paint);
    void draw(List<num> positions,Color ink,double end){
      paint..color=ink..strokeWidth=2;
      for(final x in positions){
        if(x>=lo&&x<=hi){
          final dx=1+(size.width-2)*(x-lo)/(hi-lo);
          canvas.drawLine(Offset(dx,y),Offset(dx,end),paint);
        }
      }
    }
    if(!browse)draw(observed,a,3);
    draw(reference,b,size.height-3);
  }
  @override bool shouldRepaint(_SticksPainter old)=>a!=old.a||b!=old.b||axis!=old.axis||
    observed!=old.observed||reference!=old.reference||limits!=old.limits||browse!=old.browse;
}
