import 'package:flutter/material.dart';

/// A decision applies to one immutable sample, task and method instance.
/// Neither the checkbox nor its token is ever written to a reusable template.
Future<Map<String,dynamic>?> confirmResearchConditions(
    BuildContext context, Map pending, {
      required String sample,
      required String node,
      required String? sourceHash,
      required bool english,
    }) async {
  String t(String zh,String en)=>english?en:zh;
  final digest=pending['source_sha256'];
  final token=pending['token'];
  final terms=pending['terms'];
  final columns=pending['columns'];
  if(digest is! String || digest.length!=64 || sourceHash!=digest ||
      token is! String || token.isEmpty || terms is! List || terms.isEmpty ||
      columns is! List || columns.isEmpty){
    throw FormatException(t('当前原件或复核条件已变化，请重新打开任务。',
        'The source or review details changed. Reopen this task.'));
  }
  var checked=false;
  return showDialog<Map<String,dynamic>>(
    context:context,barrierDismissible:false,
    builder:(dialog)=>StatefulBuilder(builder:(ctx,refresh)=>AlertDialog(
      scrollable:true,
      title:Text(t('复核当前样品','Review this sample')),
      content:SizedBox(width:520,child:Column(
        mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,
        children:[
          Text(node,style:Theme.of(ctx).textTheme.titleMedium),
          SelectableText(sample),
          SelectableText('SHA-256  '+digest,style:Theme.of(ctx).textTheme.bodySmall),
          const Divider(height:24),
          for(final line in terms)Padding(
            padding:const EdgeInsets.only(bottom:8),child:Text('• '+line.toString())),
          Text(t('数据列','Input columns'),style:Theme.of(ctx).textTheme.labelLarge),
          for(final line in columns)Text(line.toString()),
          const SizedBox(height:12),
          CheckboxListTile(
            key:const ValueKey('workflow-research-check'),
            contentPadding:EdgeInsets.zero,
            value:checked,controlAffinity:ListTileControlAffinity.leading,
            title:Text(t('已核对本样品的实验条件和数据列','I verified the conditions and columns for this sample')),
            onChanged:(v)=>refresh(()=>checked=v==true)),
        ])),
      actions:[
        TextButton(onPressed:()=>Navigator.pop(dialog),child:Text(t('暂不计算','Review later'))),
        FilledButton(
          key:const ValueKey('workflow-research-confirm'),
          onPressed:checked?()=>Navigator.pop(dialog,<String,dynamic>{
            'confirmed':true,'token':token}):null,
          child:Text(t('确认并计算','Confirm and run'))),
      ],
    )));
}
