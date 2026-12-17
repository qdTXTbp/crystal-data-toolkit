import 'package:flutter/material.dart';
import '../theme.dart';
import 'desktop_language.dart';

class DesktopAction {
  const DesktopAction(this.label, this.icon, this.run, {this.shortcut});
  final String label;
  final IconData icon;
  final VoidCallback run;
  final String? shortcut;
}

class DesktopHeader extends StatelessWidget {
  final bool english;
  String tr(String s)=>navigationLabel(s,english);
  const DesktopHeader({this.english=false,
    super.key, required this.tok, required this.subtitle, required this.compact,
    required this.importFiles, required this.commands, required this.menu,
  });
  final Tok tok;
  final String subtitle;
  final bool compact;
  final DesktopAction importFiles;
  final DesktopAction commands;
  final List<DesktopAction> menu;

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
                        style: TextStyle(fontSize: 11, color: tok.dim)),
                ],
              ),
            ),
            if (compact)
              IconButton(tooltip: tr(importFiles.label) + ' · Ctrl+O',
                onPressed: importFiles.run, icon: Icon(importFiles.icon, color: tok.accent))
            else
              FilledButton.icon(onPressed: importFiles.run, icon: Icon(importFiles.icon, size: 17),
                label: Text(tr(importFiles.label))),
            IconButton(tooltip: tr(commands.label) + ' · Ctrl+K',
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
  Widget build(BuildContext context) => Container(
        height: 39,
        width: double.infinity,
        decoration: BoxDecoration(color: tok.panel2, border: Border(bottom: BorderSide(color: tok.line))),
        child: LayoutBuilder(builder: (context, limits) {
          final visible = limits.maxWidth < 400 ? 3 : limits.maxWidth < 780 ? 4 : actions.length;
          return Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8),
            child: Row(children: [
              Expanded(
                child: SingleChildScrollView(scrollDirection: Axis.horizontal,
                  child: Row(children: [
                    for (final action in actions.take(visible))
                      TextButton.icon(
                        onPressed: action.run, icon: Icon(action.icon, size: 16), label: Text(tr(action.label)),
                        style: TextButton.styleFrom(foregroundColor: tok.text,
                          visualDensity: VisualDensity.compact, textStyle: const TextStyle(fontSize: 12)),
                      ),
                  ]),
                ),
              ),
              if (actions.length > visible)
                PopupMenuButton<DesktopAction>(
                  tooltip: tr('更多操作'),
                  icon: Icon(Icons.more_horiz, color: tok.dim),
                  onSelected: (action) => action.run(),
                  itemBuilder: (_) => [
                    for (final action in actions.skip(visible))
                      PopupMenuItem(value: action, child: Row(children: [
                        Icon(action.icon, size: 16), const SizedBox(width: 8), Expanded(child:Text(tr(action.label))),
                      ])),
                  ],
                ),
            ]),
          );
        }),
      );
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
