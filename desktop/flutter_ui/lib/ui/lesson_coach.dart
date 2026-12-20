import 'package:flutter/material.dart';

/// Keeps instructions in sight while the actual tool holds keyboard focus.
class LessonCoach extends StatefulWidget {
  const LessonCoach({super.key, required this.lesson, required this.child});
  final Map lesson;
  final Widget child;
  @override
  State<LessonCoach> createState() => _LessonCoachState();
}

class _LessonCoachState extends State<LessonCoach> {
  // The first Raman exercise asks the learner to open this dialog in step 1.
  // Advancing the hint does not count as completing the exercise.
  late int current = widget.lesson['key'] == 'twins' &&
          widget.lesson['method'] == 'peaks' &&
          (widget.lesson['steps'] as List).length > 1
      ? 1
      : 0;
  bool open = true;
  @override
  Widget build(BuildContext context) {
    final lab = widget.lesson;
    final steps = [...List<String>.from(lab['steps']), '完成后核对　${lab["goal"]}'];
    final theme = Theme.of(context).colorScheme;
    return Column(children: [
      ConstrainedBox(
          constraints: BoxConstraints(
              maxWidth: 940,
              maxHeight: MediaQuery.sizeOf(context).height * .24),
          child: Material(
              color: theme.surface,
              elevation: 5,
              borderRadius: BorderRadius.circular(14),
              clipBehavior: Clip.antiAlias,
              child: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                Row(children: [
                  IconButton(
                      tooltip: open ? '隐藏提示' : '显示提示',
                      onPressed: () => setState(() => open = !open),
                      icon: Icon(open
                          ? Icons.keyboard_arrow_up
                          : Icons.keyboard_arrow_down)),
                  Expanded(
                      child: Text(
                          '跟着做　${current + 1}/${steps.length}　${lab["title"]}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                              color: theme.primary,
                              fontWeight: FontWeight.bold))),
                  IconButton(
                      tooltip: '上条提示',
                      onPressed: current == 0
                          ? null
                          : () => setState(() {
                                current--;
                                open = true;
                              }),
                      icon: const Icon(Icons.chevron_left)),
                  IconButton(
                      tooltip: '下条提示',
                      onPressed: current + 1 == steps.length
                          ? null
                          : () => setState(() {
                                current++;
                                open = true;
                              }),
                      icon: const Icon(Icons.chevron_right))
                ]),
                if (open)
                  Padding(
                      padding: const EdgeInsets.fromLTRB(18, 0, 18, 12),
                      child: Semantics(
                          liveRegion: true,
                          child: Text(steps[current],
                              style: const TextStyle(height: 1.5)))),
                LinearProgressIndicator(value: (current + 1) / steps.length)
              ])))),
      Expanded(child: widget.child)
    ]);
  }
}
