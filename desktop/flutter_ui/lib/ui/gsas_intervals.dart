part of 'gsas_exchange.dart';

/// A temporary editor over the selected original XRD channel. Both exchange
/// and refinement use the same parser and the server checks the full grid.
Future<String?> chooseGsasIntervals(BuildContext context, Api api, String project,
    Map asset, int channel, String text, {bool english = false}) =>
    showDialog<String>(context: context, builder: (_) => _Intervals(
      api, project, asset, channel, text, english));

class _Intervals extends StatefulWidget {
  const _Intervals(this.api,this.project,this.asset,this.channel,this.text,this.english);
  final Api api;
  final String project,text;
  final Map asset;
  final int channel;
  final bool english;
  @override
  State<_Intervals> createState()=>_IntervalsState();
}

class _IntervalsState extends State<_Intervals> {
  late final text = TextEditingController(text:widget.text);
  final history=<String>[];
  SpectrumDocument? source;
  SpectrumTask? task;
  List<num>? x,y;
  String? failure, issue;
  List<PlotInterval> ranges = [];
  bool get large => widget.asset['metadata']?['large']==true;
  String t(String zh,String en)=> widget.english?en:zh;
  @override
  void initState(){
    super.initState();
    _load();
  }
  @override
  void dispose(){
    task?.cancel();
    source?.dispose();
    text.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final sha=widget.asset['sha256'];
    try {
      if (widget.asset['kind']!='xrd'||sha is! String || sha.isEmpty) {
        throw FormatException(t('请先打开实测 XRD 原件。','Select an original XRD scan.'));
      }
      if(large) {
        final job=task=SpectrumTask(widget.api, widget.project,asset:widget.asset['id']);
        final result=await job.run(spectrumWindowPath,{
          'action':'preview','sha256':sha,'channel':widget.channel,'budget':3600,
        });
        if(!mounted)return;
        if (result['sha256']!=sha||result['channel']!=widget.channel ||
            (result['x_unit']!=null && result['x_unit']!='°')) {
          throw FormatException(t('通道或单位不符。','Channel or unit mismatch.'));
        }
        x=(result['x'] as List).cast<num>();
        y=(result['y'] as List).cast<num>();
      }else {
        final doc=source=SpectrumDocument(api:widget.api,project:widget.project,
            asset:widget.asset);
        await doc.open(channelIndex:widget.channel,restoreDraft:false,rememberChange:false);
        if(!mounted)return;
        if(doc.original==null || doc.xUnit!='°'||doc.original!.source['sha256']!=sha){
          throw FormatException(doc.error??t('核对 2θ 单位。','Check the 2θ unit.'));
        }
        x=doc.input.x;
        y=doc.input.y;
      }
      if (x!.length<2 || x!.length!=y!.length || !(x!.first<x!.last) ||
          x!.first<=0 || x!.last>=180) {
        throw FormatException(t('请检查 2θ 角度范围。','Check the 2θ domain.'));
      }
      _validate();
    }catch(e){
      if (mounted) failure=e.toString();
    }
    if(mounted)setState((){});
  }

  void _validate() {
    try {
      final pairs=parseGsasExcludedRanges(text.text);
      if (x!=null && x!.isNotEmpty) {
        for (final (i,pair) in pairs.indexed) {
          final points=spectrumRows(x!,pair.first,pair.last);
          if ((!large && points.$1==points.$2) ||
              pair.first>x!.last || pair.last<x!.first) {
            throw FormatException(t('第 ${i+1} 段没有实测点。','No measured points in interval ${i+1}.'));
          }
        }
      }
      ranges=[for(final pair in pairs) (pair.first,pair.last)];
      issue=null;
    }on FormatException catch(e) {
      ranges=[];
      issue=e.message;
    }
  }

  void _add(PlotInterval interval) {
    if(issue!=null || x==null)return;
    final next=[...ranges,interval]..sort((a,b)=>a.$1.compareTo(b.$1));
    final value=next.map((r)=>'${r.$1}, ${r.$2}').join('\n');
    history.add(text.text);
    text.text=value;
    _validate();
    // An overlap remains editable and can be undone. No adjacent closed
    // intervals are merged or adjusted without the researcher's approval.
    setState((){});
  }

  @override
  Widget build(BuildContext context) {
    final axis=x;
    final ready=axis!=null && failure==null;
    return AlertDialog(
      scrollable:true,
      title:Text(t('在实测谱上选择排除区','Select exclusions on measured data')),
      content:SizedBox(width:760,child:Column(mainAxisSize:MainAxisSize.min,
          crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('${widget.asset["name"]}  ·  ${t("通道","Channel")} ${widget.channel+1}'),
        if(failure!=null) Text(failure!,style:TextStyle(color:Theme.of(context).colorScheme.error))
        else if(!ready) const LinearProgressIndicator()
        else ...[
          SizedBox(height:235, width:760, child:AnalysisPlot(key:const Key('gsas-exclusion-plot'),
            domain:(axis.first.toDouble(),axis.last.toDouble()),
            height:235,xTitle:'2θ (°)',yTitle:t('实测强度','Observed intensity'),
            lines:[ReviewLine(axis,y!,Theme.of(context).colorScheme.primary)],
            bandIdentity:(widget.project,widget.asset['id'],widget.channel,text.text),
            excluded:ranges,onRange:_add)),
          Text(t('横向拖选或逐行输入起点,终点。Esc 取消拖动。','Drag a band or enter start,end per line. Esc cancels the drag.')),
          if(large) Text(t('显示抽稀曲线，按完整原始网格核对。','Reduced preview. The full grid is checked on submission.')),
          TextField(key:const Key('gsas-exclusion-exact'), controller:text,
            minLines:2,maxLines:5, onChanged:(_)=>setState((){history.clear();_validate();}),
            decoration:InputDecoration(labelText:'2θ (°)',errorText:issue,errorMaxLines:3)),
        ]
      ])),
      actions:[
        if(history.isNotEmpty)IconButton(tooltip:t('撤销框选','Undo band'),icon:const Icon(Icons.undo),
          onPressed:()=>setState((){text.text=history.removeLast();_validate();})),
        TextButton(onPressed:()=>Navigator.pop(context),child:Text(t('取消','Cancel'))),
        FilledButton(key:const Key('gsas-use-exclusions'),
            onPressed:!ready || issue!=null?null:()=>Navigator.pop(context,text.text),
            child:Text(t('应用排除区','Apply ranges'))),
      ]);
  }
}
