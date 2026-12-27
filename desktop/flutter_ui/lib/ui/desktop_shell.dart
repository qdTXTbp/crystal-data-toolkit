import 'package:flutter/material.dart';
import '../theme.dart';
import 'desktop_language.dart';
import 'studio_controls.dart';

class DesktopAction {
  const DesktopAction(this.label, this.icon, this.run, {this.shortcut,this.id,this.blocked,this.hint});
  final String label;
  final IconData icon;
  final VoidCallback run;
  final String? shortcut,id,blocked,hint;
}

class DesktopHeader extends StatelessWidget {
  final bool english;
  String tr(String s)=>navigationLabel(s,english);
  const DesktopHeader({this.english=false,
    super.key, required this.tok, required this.subtitle, required this.compact,
    required this.importFiles, required this.commands, required this.menu,this.controls,
  });
  final Tok tok;
  final String subtitle;
  final bool compact;
  final DesktopAction importFiles;
  final DesktopAction commands;
  final List<DesktopAction> menu;
  final Widget? controls;

  @override
  Widget build(BuildContext context) => DecoratedBox(
        decoration: BoxDecoration(
          color: tok.panel, border: Border(bottom: BorderSide(color: tok.line)),
        ),
        child: Padding(
          padding: EdgeInsets.symmetric(horizontal: compact ? 10 : 20, vertical: 7),
          child: Row(children: [
            Container(
              width: compact ? 30 : 34, height: compact ? 30 : 34,
              padding: const EdgeInsets.all(2),
              decoration: BoxDecoration(
                color: Colors.white, borderRadius: BorderRadius.circular(8),
                border: Border.all(color: tok.line)),
              child: Image.asset('assets/logo.png', key: const Key('header-logo'),
                  fit: BoxFit.contain, semanticLabel: '晶体数据处理工具标志'),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min,
                children: [
                  Text(tr('晶体数据处理工具'), overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: compact ? 13 : 16, color: tok.text, fontWeight: FontWeight.w700)),
                  if (!compact)
                    Text(subtitle, maxLines: 1, overflow: TextOverflow.ellipsis,
                        style: TextStyle(fontSize: 12, color: tok.dim)),
                ],
              ),
            ),
            if(controls!=null)controls!,
            if (compact)
              IconButton(tooltip: tr(importFiles.label) + ' · Ctrl+O',
                onPressed: importFiles.run, icon: Icon(importFiles.icon, color: tok.accent))
            else
              FilledButton.icon(onPressed: importFiles.run, icon: Icon(importFiles.icon, size: 17),
                label: Text(tr(importFiles.label))),
            if (MediaQuery.sizeOf(context).width>=1080 && controls!=null)
              Padding(padding:const EdgeInsets.only(left:10),child:OutlinedButton.icon(
                onPressed:commands.run,icon:Icon(commands.icon,size:18),
                label:Text(tr(commands.label)+'   Ctrl+K')))
            else IconButton(tooltip: tr(commands.label) + ' · Ctrl+K',
              onPressed: commands.run, icon: Icon(commands.icon, size: 21)),
            PopupMenuButton<DesktopAction>(
              tooltip: tr('工具与设置'),
              onSelected: (action) => action.run(),
              itemBuilder: (_) => [
                for (final action in menu)
                  PopupMenuItem(value: action, child: Row(children: [
                    Icon(action.icon, size: 17), const SizedBox(width: 10), Expanded(child:Text(tr(action.label))),
                  ])),
              ],
            ),
          ]),
        ),
      );
}

class DesktopTaskBar extends StatelessWidget {
  final bool english;
  String tr(String s)=>navigationLabel(s,english);
  const DesktopTaskBar({this.english=false,super.key, required this.tok, required this.actions});
  final Tok tok;
  final List<DesktopAction> actions;


  @override
  Widget build(BuildContext context) => Material(
    color:tok.panel,
    child:DecoratedBox(decoration:BoxDecoration(border:Border(bottom:BorderSide(color:tok.line))),
      child:Padding(padding:const EdgeInsets.symmetric(horizontal:8,vertical:4),
        child:LayoutBuilder(builder:(context,box) {
          double measure(DesktopAction a)=>studioBarSpace(context,[tr(a.label)]);
          final all=english?'All actions':'全部操作';
          final more=english?'More actions':'更多操作';
          var occupied=0.0;
          final widths=actions.map(measure).toList();
          final overflow=widths.fold(0.0,(n,v)=>n+v)>box.maxWidth;
          final menuWidth=overflow?studioBarSpace(context,[more])+6:0.0;
          final showMenuLabel=box.maxWidth>210 && menuWidth<=box.maxWidth;
          final rest=overflow?(showMenuLabel?menuWidth:34.0):0.0;
          final count=actions.length.clamp(0,3);
          final small=overflow && widths.take(count).fold(0.0,(a,b)=>a+b)+rest>box.maxWidth;
          final visible=<DesktopAction>[];
          for(final action in actions){
            final w=small&&visible.length<4?34.0:widths[visible.length];
            if(occupied+w+rest>box.maxWidth)break;
            occupied+=w;
            visible.add(action);
          }
          // Keep labels accessible when the compact bar shows glyphs alone.
          final menuLabel=small?all:more;
          final menuActions=small?actions:actions.skip(visible.length);
          return Row(children:[
            for(final (index,a) in visible.indexed)StudioAction(tr(a.label),a.icon,
              a.blocked==null?a.run:null,iconOnly:small&&index<4,
              key:a.id==null?null:ValueKey('quick-bar-${a.id}'),
              tip:a.blocked??a.hint??tr(a.label)),
            if(actions.length>visible.length)...[
              const Spacer(),
              PopupMenuButton<DesktopAction>(tooltip:menuLabel,
                onSelected:(a)=>a.run(),itemBuilder:(_)=>[
                  for(final a in menuActions)PopupMenuItem(value:a,enabled:a.blocked==null,
                    key:a.id==null?null:ValueKey('quick-overflow-${a.id}'),
                    child:Row(children:[Icon(a.icon,size:17),const SizedBox(width:8),
                      Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                        Text(tr(a.label)),
                        if(a.blocked!=null)Text(a.blocked!,style:const TextStyle(fontSize:12))
                      ]))
                    ])),
                ],child:Padding(padding:const EdgeInsets.symmetric(horizontal:8),
                  child:Row(mainAxisSize:MainAxisSize.min,children:[const Icon(Icons.more_horiz,size:17),
                    if(showMenuLabel)...[const SizedBox(width:6),Text(menuLabel,style:studioActionText)]])))
            ]
          ]);
        }))));
}

class DesktopWelcome extends StatelessWidget {
  final bool english;
  String tr(String s)=>navigationLabel(s,english);
  const DesktopWelcome({this.english=false,super.key, required this.tok, required this.actions, this.tutorials = const []});
  final List<DesktopAction> tutorials;
  final Tok tok;
  final List<DesktopAction> actions;

  @override
  Widget build(BuildContext context) => Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(22),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 590),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Image.asset('assets/logo.png', key: const Key('welcome-logo'),
                  width: 80, height: 80, fit: BoxFit.contain,
                  semanticLabel: '晶体数据处理工具标志'),
              const SizedBox(height: 12),
              Text(tr('科研工作台'), style: TextStyle(fontSize: 25, fontWeight: FontWeight.w700, color: tok.text)),
              const SizedBox(height: 6),
              Text(tr('打开谱图、晶体结构或数据表，开始处理和制图。'), style: TextStyle(fontSize: 13, color: tok.dim)),
              const SizedBox(height: 16),
              Wrap(spacing: 9, runSpacing: 9, children: [
                for (final action in actions)
                  OutlinedButton.icon(onPressed: action.run, icon: Icon(action.icon, size: 17),
                    label: Text(tr(action.label))),
              ]),
              const SizedBox(height: 14),
              if (tutorials.isNotEmpty) ...[
                Text(tr('合成数据教学 · 开始或继续'), style: TextStyle(fontSize: 13, color: tok.dim)),
                Wrap(spacing: 8, children: [
                  for (final tutorial in tutorials)
                    TextButton.icon(onPressed: tutorial.run, icon: Icon(tutorial.icon, size: 16),
                        label: Text(tr(tutorial.label))),
                ]),
                const SizedBox(height: 8),
              ],
              Text(tr('Ctrl+O 导入文件　·　Ctrl+K 搜索工具'), style: TextStyle(fontSize: 11, color: tok.dim)),
            ]),
          ),
        ),
      );
}
