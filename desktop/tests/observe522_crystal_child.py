"""Walk the regular HomePage -> separate crystal ToolHost -> file picker.

python3.15.exe -B tests/observe522_crystal_child.py [--live | --case xrd]

The default exercises the standalone measurement editor. The cell, sites,
simulate and xrd cases reuse the paper paths with the separate editor receipt.

Use the same restricted fixture and destination picker as observe522_papers.
The Flutter tester cannot open a Win32 process window. Substitute a second
MaterialApp connected by framed pipes without patching the source under test.
"""
import json
import sys

import observe522_papers as papers

original = papers.driver


def driver():
    case = papers.ROOT / 'tests/crystal_child_path522.json'
    if '--case' in sys.argv:
        name = sys.argv[sys.argv.index('--case') + 1]
        if name not in {'coordination', 'xrd', 'cell', 'sites', 'simulate'}:
            raise ValueError('Not a crystal editor case')
        if name != 'coordination':
            case = papers.ROOT / 'tests/paper_paths522' / f'{name}.json'
    transport = (papers.ROOT / 'flutter_ui/test/isolated_tool_transport522.dart').read_text('utf8')
    code = original()
    # Keep the transport and every action in the harness hash in origin.json.
    parts = transport.split('/// Substitute the process pipes', 1)
    if len(parts) != 2:
        raise ValueError("Unknown transport")
    imports = "\n".join(line for line in parts[0].splitlines()
                        if line.startswith('import ') and line not in code)
    code = imports + "\n" + code + "\n/// Substitute the process pipes" + parts[1]
    edits = {
        "final boundary=GlobalKey();": """
    final tools=IsolatedToolTransport();
    final messenger=TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    const channel=MethodChannel('crystal/workspace');
    messenger.setMockMethodCallHandler(channel,(call) async {
      if(call.method!='title' && call.method!='focus') throw MissingPluginException();
      return null;
    });
    addTearDown(()=>messenger.setMockMethodCallHandler(channel,null));
    final boundary=GlobalKey();""",
        "RepaintBoundary(key:boundary,child:": "RepaintBoundary(key:boundary,child:tools.stack(",
        "service:api));\n      })));": "service:api,toolWindows:tools.windows));\n      }))));",
        "if(!viewport.contains(pt))": "if(!(Offset.zero & t.view.physicalSize).contains(pt))",
        "await settle(row['pumps']??(x.first=='home'?30:9));": """
        await settle(row['pumps']??(x.first=='home'?30:9));
        // The default Win32 editor is 1120 x 700 including its borders.
        // Reserve 16 x 39 logical pixels for a typical title bar and frame.
        final target=tools.child.value==null ? viewport.size : const Size(1104,661);
        if(t.view.physicalSize!=target) {
          await resize(target);
          await settle(5);
        }""",
    }
    if "--live" not in sys.argv:
        rows = json.loads(case.read_text("utf8"))
        if case.stem == 'xrd':
            before_caption = next(i for i, item in enumerate(rows)
                                  if item['action'][:2] == ['input', '图注补充 / 表注'])
            rows.insert(before_caption, {'action': ['wheel', 964, 518, 282]})
        if rows[-1].get('expect') == '图表包已保存到':
            rows[-1]['expect'] = '已导出至'
        edits["final rows=jsonDecode(out('steps.json').readAsStringSync()) as List;"] = (
            "out('steps.json').writeAsStringSync(r'''"
            + json.dumps(rows, ensure_ascii=False)
            + "''');\n    final rows=jsonDecode(out('steps.json').readAsStringSync()) as List;")
    for before, after in edits.items():
        if code.count(before) != 1:
            raise ValueError(f"Unexpected harness anchor {before!r}")
        code = code.replace(before, after)
    return code


if __name__ == '__main__':
    papers.driver = driver
    papers.main()
