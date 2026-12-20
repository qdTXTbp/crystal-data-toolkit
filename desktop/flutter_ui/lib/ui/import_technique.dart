import 'package:flutter/material.dart';

/// Only a single-file import may change technique. A change always requests a
/// fresh inspection of the original and discards the previous block selection.
class ImportTechnique extends StatelessWidget {
  const ImportTechnique({
    super.key,
    required this.kind,
    required this.english,
    required this.onChanged,
    this.allowXrd = false,
  });

  final String kind;
  final bool english, allowXrd;
  final ValueChanged<String>? onChanged;

  @override
  Widget build(BuildContext context) {
    final names = {
      'ir': english ? 'IR' : '红外',
      'raman': english ? 'Raman' : '拉曼',
      'uvvis': 'UV–Vis–NIR',
      if (allowXrd) 'xrd': 'XRD',
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: DropdownButtonFormField<String>(
        key: const ValueKey('import-technique'),
        initialValue: kind,
        isExpanded: true,
        decoration: InputDecoration(
          isDense: true,
          labelText: english ? 'Technique' : '测量技术',
          helperText: english
              ? 'Changing technique clears this selection and checks the file again.'
              : '切换后清空当前选择，重新核对原件与可用通道。',
          helperMaxLines: 2,
        ),
        items: [
          for (final e in names.entries)
            DropdownMenuItem(value: e.key, child: Text(e.value)),
        ],
        onChanged: onChanged == null
            ? null
            : (value) {
                if (value != null && value != kind) onChanged!(value);
              },
      ),
    );
  }
}

class TechniqueReview extends StatefulWidget {
  const TechniqueReview({
    super.key,
    required this.kind,
    required this.english,
    required this.load,
    required this.builder,
    this.allowXrd = false,
  });
  final String kind;
  final bool english, allowXrd;
  final Future<Map> Function(String kind) load;
  final Widget Function(Map data, String kind, Widget picker) builder;

  @override
  State<TechniqueReview> createState() => _TechniqueReviewState();
}

class _TechniqueReviewState extends State<TechniqueReview> {
  late String kind = widget.kind;
  late Future<Map> preview = inspect(kind);
  String? digest;

  Future<Map> inspect(String selected) async {
    final data = await widget.load(selected);
    final sha = (data['sha256'] as String).toLowerCase();
    if (digest != null && sha != digest) {
      throw FormatException(widget.english
          ? 'The original changed. Cancel and choose the file again.'
          : '原件已更改，请取消并重新选择文件。');
    }
    digest ??= sha;
    return data;
  }

  void reload(String selected) => setState(() {
        kind = selected;
        preview = inspect(selected);
      });

  @override
  Widget build(BuildContext context) => FutureBuilder<Map>(
        key: ObjectKey(preview),
        future: preview,
        builder: (context, snapshot) {
          final busy = snapshot.connectionState != ConnectionState.done;
          final picker = ImportTechnique(
            kind: kind,
            english: widget.english,
            onChanged: busy ? null : reload,
            allowXrd: widget.allowXrd,
          );
          if (!busy && snapshot.hasData) {
            return widget.builder(snapshot.requireData, kind, picker);
          }
          return AlertDialog(
            title: Text(widget.english ? 'Review file' : '核对导入文件'),
            content: SizedBox(
              width: 460,
              child: SingleChildScrollView(
                  child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  picker,
                  if (busy)
                    const LinearProgressIndicator()
                  else
                    SelectableText(snapshot.error.toString(),
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                ],
              )),
            ),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(context),
                  child: Text(widget.english ? 'Cancel' : '取消')),
              if (!busy)
                OutlinedButton(
                    onPressed: () => reload(kind),
                    child: Text(widget.english ? 'Retry' : '重试')),
            ],
          );
        },
      );
}
