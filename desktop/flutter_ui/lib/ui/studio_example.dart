part of 'projects.dart';

/// The primary action is derived from the active document on every rebuild.
/// There is no separate calculation path for examples.
class _LessonStep {
  const _LessonStep(this.number, this.count, this.title, this.explanation,
      this.action, this.button);
  final int number, count;
  final String title, explanation, button;
  final String? action;

  // Point to the real control while the spectrum toolbar is visible.
  String? get toolbarAction => switch (action) {
    'spectrum.preview' || 'spectrum.apply' || 'spectrum.archive' ||
    'peaks' || 'spectrum.continuePeaks' || 'publication' => action,
    _ => null,
  };
}

extension StudioExamples on ProjectsState {
  _LessonStep _nextLesson(Map guide) {
    final kind = guide['kind'];
    final raman = kind == 'raman';
    final steps = raman ? 8 : 3;
    final doc = _scope;
    _LessonStep next(int i, String title, String text, String? action,
            [String? button]) =>
        _LessonStep(
            i,
            steps,
            title,
            text,
            action,
            button ??
                (action == null ? '' : commandById(action).label(_hub.en)));
    if (_assetId != guide['asset']) {
      return next(
          1,
          _t('定位教学原件', 'Locate the example'),
          _t('当前文档与示例不同。返回后只切换原件，保留其他文档的编辑。',
              'This is another document. Switching back preserves your other edits.'),
          'lesson.source',
          _t('回到示例', 'Open example'));
    }
    if (_result != null) {
      if (_result!['id'] == guide['result'] && guide['step'] == 2 && !raman) {
        return next(
            2,
            _t('复核合成结果', 'Review the reference result'),
            kind == 'xrd'
                ? _t('对照模拟谱与合成偏移谱，核对 2θ 单位及未匹配峰。',
                    'Compare the simulated and shifted scans. Check 2θ units and unmatched peaks.')
                : _t('对照三次相对密度读数，检查均值和离散程度。',
                    'Compare all three density observations, their mean and spread.'),
            'lesson.publish',
            _t('进入出版步骤', 'Next · publication'));
      }
      if (raman && _result!['operation'] == 'preprocess') {
        return next(
            4,
            _t('保留处理版本', 'Keep the processed version'),
            _t('在这个已归档版本上新建峰表，检查上游编号。',
                'Start a peak list from the frozen result. Check the parent version.'),
            'spectrum.continuePeaks');
      }
      if (_result!['id'] == guide['result'] ||
          raman && _result!['operation'] == 'peaks') {
        final reference = guide['result'] == _result!['id'];
        return next(
            steps,
            reference
                ? _t('已打开示例答案', 'Example answer open')
                : _t('已建立自己的峰表', 'Your peak table is archived'),
            _t('核对样品、版本、范围、单位和图注，再选择保存位置。可在导出历史中核验内部副本并返回这个版本。',
                'Check the sample, version, range, units and caption, then choose a destination. Exports can verify the saved copy and return to this version.'),
            'publication',
            _t('预览出版图', 'Preview figure'));
      }
      return next(
          1,
          _t('保留当前结果', 'Keep this result'),
          _t('已归档版本只读。回到示例原件可继续练习。',
              'Archived versions are read-only. Return to the example source to continue.'),
          'lesson.source',
          _t('回到原件', 'Return to source'));
    }
    if (!raman) {
      return next(
          1,
          kind == 'xrd'
              ? _t('检查晶胞与晶轴', 'Check the cell and axes')
              : _t('核对观察原件', 'Review the observations'),
          kind == 'xrd'
              ? _t('旋转三维晶胞，再对照合成的偏移谱。示例只演示模拟与对照。',
                  'Rotate the cell, then inspect the simulated pattern against a synthetic shifted scan.')
              : _t('在样品树中查看三个合成测次。比较测量条件与相对密度，示例不作鉴定。',
                  'Inspect the three synthetic runs and compare density under their measurement conditions.'),
          'lesson.answer',
          _t('查看示例结果', 'Review example'));
    }
    if (doc?.operation == 'fit') {
      return next(0, _t('分峰拟合中 · 引导已暂停', 'Peak fitting · guide paused'),
          _t('可继续拟合。切回预处理或找峰后，引导会自动继续。',
             'Continue fitting. Return to preprocessing or peak detection to resume the guide.'), null);
    }
    if (doc == null ||
        doc.original == null ||
        doc.running ||
        doc.recovery != null ||
        doc.invalid.isNotEmpty) {
      return next(
          1,
          _t('检查光谱状态', 'Review the spectrum'),
          _t('待读取完成后，在检查器中核对错误或草稿，再继续练习。',
              'Wait for the spectrum to load. Resolve any draft or parameter warnings in the inspector.'),
          'lesson.inspect',
          _t('检查器', 'Inspector'));
    }
    if (doc.operation == 'preprocess') {
      if (doc.canArchive) {
        if (doc.options['derivative'] != null &&
            doc.options['derivative'] != 0) {
          return next(
              2,
              _t('检查导数阶数', 'Check derivative order'),
              _t('本练习使用零阶谱。请在预处理参数里调整并重新预览。',
                  'This example uses order zero. Adjust preprocessing and preview again.'),
              'lesson.inspect',
              _t('检查器', 'Inspector'));
        }
        return next(
            4,
            _t('从处理谱继续', 'Continue from the draft'),
            _t('切换到找峰后，输入应为已应用的处理谱。核对实际谱段与输入单位。',
                'Find peaks on the applied signal. Check the actual interval and input unit.'),
            'peaks');
      }
      if (doc.canApply) {
        return next(
            3,
            _t('对比原谱与扣底谱', 'Compare the two traces'),
            _t('差值应对应移除的背景。若峰形被明显扭曲，请调整参数再试。应用只更新草稿。',
                'The difference shows what was removed. Recheck distorted peaks. Apply updates only the draft.'),
            'spectrum.apply');
      }
      return next(
          2,
          _t('试算基线', 'Preview the baseline'),
          _t('本例有缓慢抬升的背景，可从端点连线开始。预览时观察差值，暂不归档。',
              'This example has a rising background. Try a line between endpoints and inspect the difference.'),
          'spectrum.preview');
    }
    if (doc.operation == 'peaks' &&
        (doc.preparation != null ||
            doc.fromParent ||
            doc.inspectTool == 'peaks' ||
            doc.preview != null ||
            doc.hasDraft)) {
      if (doc.canArchive) {
        return next(
            7,
            _t('保存新版本', 'Freeze a version'),
            _t('归档会保留当前参数、处理来源与峰表，示例答案仍可单独查看。',
                'Archive the parameters, processing source and peak table. The example answer stays separate.'),
            'spectrum.archive');
      }
      if (doc.canApply) {
        final count = doc.preview!.rows.length;
        return next(
            6,
            _t('核对 $count 个峰', 'Check $count detected peaks'),
            _t('本例全谱设计峰位在 464 和 608 cm⁻¹ 附近。只选一段时请按选区核对。若不符，检查阈值和基线。',
                'The full example has peaks near 464 and 608 cm⁻¹. Check the selection, threshold and baseline before applying.'),
            'spectrum.apply');
      }
      return next(
          5,
          _t('试算峰表', 'Preview the peak list'),
          _t('先核对最小峰间距和阈值。预览后可点峰表定位原谱，不凭峰位直接鉴定。',
              'Check spacing and threshold. Select a peak row to locate it. A match alone cannot identify a sample.'),
          'spectrum.preview');
    }
    return next(
        1,
        _t('30 秒看图', '30 s · inspect the scan'),
        _t('先看横轴的拉曼位移和纵轴强度。完整示例有 801 点，范围 300–700 cm⁻¹。练习可从端点连线基线开始。',
            'Check Raman shift and signal units. This example has 801 points across 300–700 cm⁻¹. Begin by connecting the baseline endpoints.'),
        'spectrum.baseline',
        _t('设置端点基线', 'Set endpoint baseline'));
  }

  Future<void> _lessonAction(Map guide, String? action) async {
    if (!mounted ||
        action == null ||
        _busy ||
        _project?['tutorial']?['result'] != guide['result']) return;
    switch (action) {
      case 'lesson.stop':
        _studioChanged(() => _guiding = false);
        return;
      case 'lesson.start':
        _studioChanged(() => _guiding = true);
        return;
      case 'lesson.new':
        return _work(() => _tutorial(guide['kind'], fresh: true));
      case 'lesson.source':
        return _work(() => _guideStep(1));
      case 'lesson.answer':
        return _work(() => _guideStep(2));
      case 'lesson.publish':
        return _work(() => _guideStep(3));
      case 'lesson.inspect':
        _frame.currentState?.showInfo();
        return;
      case 'learn':
        return _hub.run('learn');
    }
    final step = _nextLesson(guide);
    if (step.action != action) {
      _studioChanged(() => _notice = _t('文档已变化，请查看当前示例步骤。',
          'The document changed. Review the current step.'));
      return;
    }
    _studioChanged(() => _guiding = true);
    await _hub.run(action);
  }

  IconData _lessonIcon(String action) => switch (action) {
        'lesson.source' => commandIcon('source'),
        'lesson.answer' => Icons.assignment_turned_in_outlined,
        'lesson.inspect' => commandIcon('doc.info'),
        'lesson.publish' => Icons.next_plan_outlined,
        _ => commandIcon(action),
      };

  Widget _exampleBar(Map guide) {
    final step = _nextLesson(guide);
    final c = Theme.of(context).colorScheme;
    final target = _guideTarget(guide, step);
    final below = target != null && target.startsWith('spectrum.') && target != 'spectrum.continuePeaks';
    final label = switch (target) {
      'publication' => _t('排版出图', 'Publish'),
      'spectrum.continuePeaks' => _t('接着找峰', 'Find peaks'),
      _ => step.button,
    };
    return Material(
        color: c.primaryContainer.withValues(alpha: .35),
        child: Row(children: [
          const SizedBox(width: 8),
          if (step.number == 0)
            Icon(Icons.pause_circle_outline, size: 18, color: c.primary)
          else
            Text('${step.number} / ${step.count}',
                style: TextStyle(color: c.primary, fontWeight: FontWeight.w600)),
          const SizedBox(width: 8),
          Expanded(
              child: Tooltip(message: step.explanation,
                    child: Text(step.title, maxLines: 1, overflow: TextOverflow.ellipsis))),
          if (target != null)
            Flexible(child: Tooltip(message: step.explanation, child: Row(
              key: const Key('example-target'),
              mainAxisSize: MainAxisSize.min, children: [
                Icon(_lessonIcon(target), size: 17, color: c.primary),
                const SizedBox(width: 5),
                Flexible(child: Text(below ? _t('底栏 · $label', 'Bottom bar · $label')
                      : _t('工具栏 · $label', 'Toolbar · $label'),
                    style: TextStyle(color: c.primary, fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis)),
                const SizedBox(width: 5),
              ])))
          else if (step.action != null)
            Flexible(
                child: StudioAction(step.button, _lessonIcon(step.action!),
                    _busy || _scope?.running == true
                        ? null
                        : () => _lessonAction(guide, step.action),
                    key: const Key('example-next'),
                    tip: step.explanation)),
          StudioAction(_t('退出引导', 'End guide'), Icons.close,
              () => _lessonAction(guide, 'lesson.stop'), iconOnly: true),
        ]));
  }

  String? _guideTarget(Map guide, _LessonStep step) =>
      _guiding && !_hub.recipe && guide['kind'] == 'raman' && _scope?.original != null
        ? step.toolbarAction : null;

  Future<void> _guidePopup(Map guide) async {
    final step = _nextLesson(guide);
    final active = layout.active;
    final scope = _scope;
    final edit = scope?.editVersion;
    final result = _result?['id'];
    final selected = await showDialog<String>(
        context: context,
        builder: (ctx) {
          void pick(String id) => Navigator.pop(ctx, id);
          return AlertDialog(
              insetPadding: const EdgeInsets.all(16),
              scrollable: true,
              title: Text(_t('教学示例', 'Guided example')),
              content: SizedBox(
                  width: 510,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(sampleTitle ?? '',
                            style: Theme.of(ctx).textTheme.titleMedium),
                        const SizedBox(height: 10),
                        if (step.number > 0) LinearProgressIndicator(
                            value: (step.number - 1) / step.count),
                        const SizedBox(height: 10),
                        Text(step.number == 0 ? step.title : '${step.number} / ${step.count}   ${step.title}',
                            style: const TextStyle(
                                fontSize: 16, fontWeight: FontWeight.w700)),
                        const SizedBox(height: 6),
                        Text(step.explanation),
                        const SizedBox(height: 8),
                        if (step.action != null)
                          Align(
                              alignment: Alignment.centerLeft,
                              child: StudioAction(
                                  step.button,
                                  _lessonIcon(step.action!),
                                  _busy || scope?.running == true
                                      ? null
                                      : () => pick(step.action!),
                                  primary: true,
                                  key: const Key('lesson-continue'))),
                        const Divider(height: 24),
                        if (guide['kind'] == 'raman')
                          Text(_t(
                              '5 分钟练习 · 端点基线 → 预览并应用 → 找峰 → 复核峰表 → 归档 → 出版。',
                              '5 min · baseline → preview and apply → peaks → review → archive → figure.')),
                        Text(_t('示例答案由建档时生成，练习保留独立版本。可随时关闭提示。',
                            'The example answer and your practice results are separate versions. Dismiss tips at any time.')),
                        Wrap(spacing: 6, runSpacing: 4, children: [
                          if (step.action != 'lesson.source')
                            StudioAction(
                                _t('教学原件', 'Example source'),
                                _lessonIcon('lesson.source'),
                                () => pick('lesson.source')),
                          if (step.action != 'lesson.answer')
                            StudioAction(
                                _t('查看示例答案', 'Example answer'),
                                _lessonIcon('lesson.answer'),
                                () => pick('lesson.answer')),
                          StudioAction(
                              _t('深入学习 · 34 课', 'More practice · 34 lessons'),
                              commandIcon('learn'),
                              () => pick('learn')),
                          StudioAction(_t('新建同类示例', 'Fresh example'),
                              Icons.add_box_outlined, () => pick('lesson.new')),
                        ]),
                      ])),
              actions: [
                TextButton.icon(
                    onPressed: () =>
                        pick(_guiding ? 'lesson.stop' : 'lesson.start'),
                    icon: Icon(
                        _guiding ? Icons.close : Icons.play_arrow_outlined),
                    label: Text(_guiding
                        ? _t('退出引导', 'End guide')
                        : _t('显示步骤', 'Show steps'))),
                TextButton.icon(
                    onPressed: () => Navigator.pop(ctx),
                    icon: const Icon(Icons.arrow_back),
                    label: Text(_t('返回工作台', 'Back')))
              ]);
        });
    if (!mounted ||
        active != layout.active ||
        scope != _scope ||
        edit != scope?.editVersion ||
        result != _result?['id']) return;
    await _lessonAction(guide, selected);
  }
}
