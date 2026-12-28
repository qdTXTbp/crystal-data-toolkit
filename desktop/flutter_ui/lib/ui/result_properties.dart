import 'dart:convert';
import 'package:flutter/material.dart';
import 'studio_controls.dart';
import 'scientific_labels.dart';
import 'research_terms_en.dart';

/// Only the presentation is localized. Identities, units and stored conditions
/// are kept intact for recalculation and for the expandable data record.
class ResultProperties extends StatelessWidget {
  const ResultProperties({super.key, required this.conditions, required this.params,
      required this.conditionNames, required this.parameterNames, required this.english,
      this.operation,this.sourceKind,this.parameterDisplay=const {}});
  final Map conditions, params, parameterDisplay;
  final Map<String,String> conditionNames, parameterNames;
  final bool english;
  final String? operation, sourceKind;

  static const names = {
    'observer':'标准观察者','illuminant':'标准光源','range':'积分波段','path_mm':'光程 (mm)',
    'unit':'单位','confirmed':'条件已核对','references':'参考数据','mode':'模式','group':'分组依据',
    'metric':'指标','feature':'响应特征','field':'分组字段','facets':'分面显示','stack':'堆叠步长','offset':'显示偏移','step':'步长','source':'来源','reference_index':'参比序号','lower':'下限','upper':'上限','layout':'数据布局','space':'测点坐标单位','technique':'测量技术',
    'polarity':'峰方向','columns':'数据列','header':'首行为表头','palette':'色板','levels':'等高线级数',
    'azimuth':'方位角 (°)','elevation':'仰角 (°)','xReverse':'反向显示 X 轴','yReverse':'反向显示 Y 轴',
    'items':'输入记录','secondary':'对照窗','title':'表题','note':'表注','digits':'有效数字位数',
    'labels':'标签','sources':'来源','source_projects':'来源样品','fields':'字段','direction':'观察方向',
    'camera':'视角参数','phases':'物相','cutoff':'相对强度下限 (%)','display_scale':'显示比例',
    'instrument':'仪器参数','initial_peaks':'初始峰','share_width':'共享峰宽','share_eta':'共享混合系数',
    'analyte':'待测物','signal':'输入信号','samples':'样品','tolerance_pct':'质控回收率容差 (±%)',
    'normalize':'归一化','normalization':'归一化','linkage':'聚类连接方法','clusters':'聚类数',
    'cluster_count':'聚类数','window':'计算区间','threshold_pct':'阈值 (%)','units':'单位',
    'source_asset':'源文件标识','source_sha256':'源文件 SHA-256','workspace':'工作谱设置',
    'method':'方法','reference':'参比','full':'全谱','orientation':'取向','treatment':'处理状态',
  };
  static const choices = {
    'mode':{'polar':'偏振极坐标','pca':'主成分分析与聚类','heatmap':'热力图','surface':'三维曲面',
      'contour':'等高线图','bracket':'括号不确定度','plain':'独立列','methods':'方法对照','waterfall':'瀑布图'},
    'palette':{'viridis':'Viridis（紫至黄）','cividis':'Cividis（蓝至黄）','accessible':'色盲友好','mono':'黑白'},
    'group':{'project':'样品','point':'测点','direction':'测量方向','temperature_c':'温度','treatment':'处理状态','run':'测次'},
    'metric':{'height':'峰高','area':'积分面积','center':'峰位','position':'峰位','fwhm':'半高全宽',
      'height_ratio':'双窗峰高比','area_ratio':'双窗面积比'},
    'feature':{'height':'峰高','area':'积分面积'},
    'technique':{'raman':'拉曼','ir':'红外','uvvis':'紫外–可见–近红外','xrd':'粉末 XRD'},
    'polarity':{'positive':'正峰','negative':'负峰'},
    'layout':{'long':'长表','wide':'宽表'},
    'baseline':{'linear':'两端连线','none':'不扣基线','snip':'SNIP','asls':'AsLS'},
    'background':{'linear':'线性','none':'无','const':'常数','exponential':'指数'},
    'shape':{'gaussian':'高斯峰','lorentzian':'洛伦兹峰','pseudo_voigt':'伪 Voigt','voigt':'Voigt 卷积'},
  };
  String tr(String zh, String en) => english ? en : zh;
  String localized(String zh) => english ? researchTermsEn[zh] ?? zh : zh;
  String label(String key, bool original) {
    final title = parameterDisplay[key]?['title'];
    if (!original && title is String) return localized(title);
    if (english) return key.replaceAll('_',' ');
    if (original) return conditionNames[key] ?? key;
    final diffraction = const {'multiphase','simulate','compare','cell_refinement'}.contains(operation);
    if (diffraction && (key == 'lo' || key == 'hi')) return key == 'lo' ? '2θ 起点 (°)' : '2θ 终点 (°)';
    if (key == 'channel') return '信号通道';
    if (key == 'field' && sourceKind=='gem') return '统计指标';
    if (key == 'unit') return operation == 'colorimetry' ? '透过率单位' : operation == 'quantitation' ? '浓度单位' : '信号单位';
    if (operation == 'spectral_map' && key == 'space') return '测点坐标单位';
    return parameterNames[key] ?? names[key] ?? key;
  }

  String value(String key, dynamic x, {bool original=false}) {
    if (x is bool) return x ? tr('是','Yes') : tr('否','No');
    if (key=='stack' && x is Map && x['step']!=null) return x['step'].toString();
    if (x is List || x is Map) return tr('${x.length} 项','${x.length} entries');
    if (!original && parameterDisplay.containsKey(key)) {
      final choice = parameterDisplay[key]?['choices']?[x];
      if (choice is String) return localized(choice);
      // Research header values are user data, including names like 'project'.
      if (x is String) return x;
    }
    if (key == 'channel' && x is int) return tr('第 ${x+1} 通道','Channel ${x+1}');
    if (key == 'intensity_unit' || key == 'unit' && operation != 'quantitation' || key == 'signal') {
      return signalUnitLabel(x.toString(), english);
    }
    if (original) return x.toString();
    if (operation == 'colorimetry') {
      if (key == 'observer') return x.toString() == '2' ? 'CIE 1931 · 2°' : x.toString() == '10' ? 'CIE 1964 · 10°' : x.toString();
      if (key == 'range' && x == 'full') return '360–830 nm';
      if (key == 'range' && x == 'visible') return '380–780 nm · ${tr('截断估算','truncated')}';
    }
    if (key == 'direction' && operation == 'crystal_view' && RegExp(r'^[01]{3}$').hasMatch('$x')) return '[$x]';
    if (x is double && x.isFinite && x.abs() < 1e8 && x.toString().length > 11) return x.toStringAsPrecision(7);
    return english ? x.toString() : choices[key]?[x] ?? x.toString();
  }
  @override
  Widget build(BuildContext context) {
    bool present(dynamic value) => value != null && value != '' &&
        (value is! List || value.isNotEmpty) && (value is! Map || value.isNotEmpty);
    final acquisition = conditions.entries.where((e) => present(e.value)).toList();
    final settings = params.entries.where((e) => e.key != 'provenance' && present(e.value) &&
        !(operation=='contrast' && e.key=='field' && sourceKind!='gem')).toList();
    final scalar = settings.where((e) => e.value is! List && e.value is! Map);
    final nested = settings.where((e) => e.value is List || e.value is Map);
    Widget details(MapEntry e, bool original) => StudioValue(label(e.key, original),
        value(e.key, e.value,original:original), copy:true);
    return Column(crossAxisAlignment:CrossAxisAlignment.stretch, children:[
      if (settings.isNotEmpty) ...[
        StudioHeading(tr('计算条件','Calculation'), icon: Icons.tune),
        for(final e in scalar) if(!const {'source_sha256','source_asset'}.contains(e.key)) details(e, false),
        for(final e in nested) details(e, false),
        const Divider(),
      ],
      StudioHeading(tr('原件测量条件','Recorded conditions'), icon: Icons.science_outlined),
      if(acquisition.isEmpty) Text(tr('未记录','Not recorded')),
      for(final e in acquisition) details(e,true),
      if(conditions.length > acquisition.length)
        Text(tr('其余 ${conditions.length-acquisition.length} 项未记录','${conditions.length-acquisition.length} fields not recorded'),
          style:Theme.of(context).textTheme.bodySmall),
      if(settings.isNotEmpty) ExpansionTile(tilePadding: EdgeInsets.zero,
        title:Text(tr('完整参数记录','Full parameter record')),
        children:[SelectableText(const JsonEncoder.withIndent('  ').convert({
            for(final e in params.entries) if(e.key != 'provenance') e.key:e.value}),
          style:Theme.of(context).textTheme.bodySmall)]),
    ]);
  }
}
