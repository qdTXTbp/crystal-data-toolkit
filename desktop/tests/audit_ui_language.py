#!/usr/bin/env python3
"""Offline text inventory for the desktop app, Python 3.15 and fontTools.

From desktop run python3.15 -B -P tests/audit_ui_language.py --json --csv
The optional reports go into a fresh flutter_ui/build/zh522/language-* directory.
No app code is executed. No system fonts, workspaces, user files, or network
resources are examined. All source paths and line numbers refer to the checkout.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys
import tokenize
import unicodedata

from fontTools.ttLib import TTFont

DESKTOP = Path(__file__).resolve().parents[1]
REPO = DESKTOP.parent
FONT_DIR = DESKTOP / 'flutter_ui/assets/fonts'
FONTS = ('CrystalSansSC-Regular.ttf', 'CrystalSansSC-SemiBold.ttf',
         'CrystalSansSC-Bold.ttf', 'CrystalSerifSC-Regular.ttf', 'CrystalSerifSC-Bold.ttf')
# Only the actual application frontend, including its two web entry points.
WEB = ('webui/app.js', 'webui/app-v5-live.js', 'webui/index.html',
       'webui/index-legacy.html', 'workbench/app.js', 'workbench/index.html',
       'workbench/style.css')
# No repository-wide glob, and no recursive traversal outside lib. These are
# desktop modules, not tools, smoke tests or the generated structure_data table.
MODULES = """
audit batchqueue charts cheminfo crystal3d crystalwalk elements ewald html3d
irlib jws2csv launcher listkit moledit mollib mplcharts polyrender report rsapi
server_main speclib structedit structure_db structure_import structurelib svgkit
svgpreview tablekit units webapp webhost xrdlib
""".split()
PY_ROOTS = ('core', 'workbench', 'server')
EXCLUDE = {'assets', 'build', 'cache', 'doc', 'docs', 'generated', 'node_modules',
           'test', 'tests', 'testing', 'fixtures', 'third_party', 'third-party',
           'vendor', 'vendored', 'vendors', 'external', 'examples', 'tmp', 'temp'}
HAN = re.compile('[\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff'
                 '\U00020000-\U0002efff\U0002f800-\U0002fa1f\U00030000-\U0003347f]')
ESCAPE = re.compile(r'\\(\\|u\{[0-9A-Fa-f]{1,6}\}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|x[0-9A-Fa-f]{2})')
SLOT = re.compile(r'\$(?:\{|[a-zA-Z_])|(?<!\{)\{(?:[\w.]+(?::[^{}]{0,40})?)?\}(?!\})'
                  r'|(?<!%)%(?:\(\w+\))?[-+#0 ]?[\d*]*(?:\.\d+)?[diouxXeEfgGcrs](?![A-Za-z])')
CORRUPT = re.compile(r'\ufffd|锟斤拷|烫烫烫|屯屯屯|ï»¿|â(?:€[™œ“”¦]|†’)|Ã[©¨¤¼¶]'
                     r'|[\u0080-\u009f]|\ufeff')
PLACEHOLDER = re.compile(r'(\?{3,}|？{3,}|□{2,}|◻{2,})')
VOCAB = (
    ('手写仪器', '手动填写的仪器型号'), ('四位年、月、日', '年份须为四位数'),
    ('双空取消统计', '起点和终点均留空时取消统计'), ('按全部合并', '全部合并（不分组）'),
    ('顶部五个任务入口', '按当前顶部栏的实际入口说明操作'),
    ('连接扣底与寻峰', '连接基线校正与寻峰'),
    ('预览和导出使用相同的图型', '预览和导出使用相同的图表类型'),
    ('两座峰', '两个峰'), ('化学记量学', '化学计量学'), ('化学计量学学', '化学计量学'),
    ('衍射射', '衍射'), ('衍谢', '衍射'), ('折射率率', '折射率'),
    ('重置置', '重置'), ('阀值', '阈值'),
)
# A category gives a likely entry condition, never a claim of an observed action.
TRIGGER = {
    '工具栏': '进入工作区或打开对应工具', '菜单': '展开菜单或下拉选项',
    '命令': '打开导航或搜索命令', '命令步骤': '查看命令操作说明',
    '提示': '悬停、长按或聚焦控件', '字段': '显示或编辑表单',
    '按钮': '显示所在操作区', '对话框': '打开对话框', '页签': '打开或切换页面',
    '状态提示': '操作完成、失败或状态变化', '校验消息': '输入校验或操作异常',
    '界面文字': '显示对应视图', '网页控件': '打开网页或触发网页事件',
    '图表与报告': '预览、绘图或生成报告', '手册与教学': '打开手册或学习内容',
    '本地化词条': '调用翻译或显示本地化名称', '动态引用': '运行时取值，须实机核对',
    '键或检索别名': '仅识别到数据键、匹配条件或检索别名',
    '代码注释': '无界面触发', '文档字符串': '无直接界面触发',
    '待判定文本': '无法从静态上下文判定', '未解析文本': '须检查提取边界',
    '编码异常': '须核对源文件编码', '元素表标签': '查看元素表或化学元素名称',
}
NON_RENDER = {'代码注释', '文档字符串'}
UNCERTAIN = {'待判定文本', '未解析文本', '编码异常'}
KEY = '键或检索别名'
SITE = '动态引用'


def relative(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def safe(path: Path) -> bool:
    # Do not follow a checkout link into external directories, even on Windows.
    item = path
    while item != DESKTOP:
        if item == item.parent or item.is_symlink() or item.is_junction():
            return False
        item = item.parent
    return True


def sources():
    def flutter(folder: Path):
        if not safe(folder):
            return
        for item in sorted(folder.iterdir()):
            name = item.name.lower()
            if name.startswith('.') or name in EXCLUDE or not safe(item):
                continue
            if item.is_dir():
                yield from flutter(item)
            elif (item.is_file() and name.endswith('.dart') and
                  not name.endswith(('.g.dart', '.freezed.dart', '.min.dart'))
                  and (name == 'hit_test.dart' or not name.endswith('_test.dart'))
                  and not name.startswith(('generated_', 'test_'))):
                yield item

    yield from flutter(DESKTOP / 'flutter_ui/lib')
    for folder in PY_ROOTS:
        root = DESKTOP / folder
        if safe(root):
            # vendor_comparison etc. are first-party instrument adapters.
            for item in sorted(root.glob('*.py')):
                if (safe(item) and item.is_file() and
                        not item.name.startswith(('.', 'test_', 'tools_', 'generated_')) and
                        not item.name.endswith(('_test.py', '.min.py', '_generated.py'))):
                    yield item
    for name in [*(m + '.py' for m in MODULES), *WEB]:
        path = DESKTOP / name
        if safe(path) and path.is_file():
            yield path


@dataclass
class Piece:
    start: int
    end: int
    text: str
    kind: str = ''
    dynamic: bool = False
    raw: bool = False
    tag: str = ''


def offsets(source):
    return [0] + [m.end() for m in re.finditer('\n', source)]


def unescape(text):
    def replace(m):
        value = m[1]
        if value == '\\':
            return '\\'
        number = int(value[1:].strip('{}'), 16)
        if number > 0x10ffff or 0xd800 <= number <= 0xdfff:
            return m[0]
        return chr(number)
    return ESCAPE.sub(replace, text)


def python_pieces(source, starts, issues):
    """Tokenize without importing application modules. Keep f-strings intact."""
    def at(point):
        line, column = point
        return starts[line - 1] + column

    docs = set()
    try:
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.body and ast.get_docstring(node, clean=False) is not None:
                    doc = node.body[0]
                    docs.update(range(doc.lineno, doc.end_lineno + 1))
    except SyntaxError as exc:
        issues.append({'line': exc.lineno, 'problem': 'Python AST 不完整，文档字符串需复核'})
    depth = 0
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            tag = tokenize.tok_name[token.type]
            if tag in ('FSTRING_START', 'TSTRING_START'):
                if not depth:
                    first, prefix = at(token.start), token.string
                depth += 1
            elif tag in ('FSTRING_END', 'TSTRING_END'):
                depth -= 1
                if not depth:
                    end = at(token.end)
                    yield Piece(first, end, source[first + len(prefix):at(token.start)],
                                dynamic=True, raw='r' in prefix.lower())
            elif not depth and tag == 'NAME' and HAN.search(token.string):
                # Chinese keyword arguments are often table column keys.
                yield Piece(at(token.start), at(token.end), token.string, KEY)
            elif not depth and tag == 'COMMENT':
                yield Piece(at(token.start), at(token.end), token.string, '代码注释', raw=True)
            elif not depth and tag == 'STRING':
                text = token.string
                head = re.match(r"""([A-Za-z]*)(['"]{3}|['"])""", text)
                if head:
                    if 'b' in head[1].lower():
                        # Bytes such as the UTF-8 BOM are not Unicode UI text.
                        yield Piece(at(token.start), at(token.end), '', raw=True)
                        continue
                    kind = '文档字符串' if token.start[0] in docs else ''
                    yield Piece(at(token.start), at(token.end),
                                text[head.end():-len(head[2])], kind, raw='r' in head[1].lower())
    except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
        issues.append({'line': getattr(exc, 'lineno', 0), 'problem': 'Python 词法分析未完成'})


# A small literal lexer. Nested Dart interpolation can reuse the surrounding
# quote. A simple quoted-string regex silently loses such Chinese messages.
START = re.compile(r"""//|/\*|['"\x60]""")
BOUNDARY = re.compile(r"""\\|\$\{|['"\x60\n]""")
EXPR = re.compile(r"""//|/\*|['"\x60{}]""")


def lex_code(text, language, issues, base=0, first_line=1):
    dart = language == '.dart'
    css = language == '.css'
    size = len(text)

    def skip_comment(pos):
        if text.startswith('//', pos):
            stop = text.find('\n', pos + 2)
            return size if stop < 0 else stop
        stop = text.find('*/', pos + 2)
        return size if stop < 0 else stop + 2

    def close_quote(pos, depth=0):
        char = text[pos]
        quote = char * 3 if dart and text.startswith(char * 3, pos) else char
        raw = dart and pos > 0 and text[pos - 1] == 'r' and (pos < 2 or not text[pos - 2].isalnum())
        templated = not raw and (dart or char == chr(96))
        i = pos + len(quote)
        while found := BOUNDARY.search(text, i):
            i = found.end()
            marker = found[0]
            if marker == '\\' and not raw:
                i += 1
            elif marker == '$' + '{' and templated and depth < 24:
                nesting = 1
                while nesting and (part := EXPR.search(text, i)):
                    i = part.end()
                    if part[0] == '{':
                        nesting += 1
                    elif part[0] == '}':
                        nesting -= 1
                    elif part[0].startswith('/'):
                        i = skip_comment(part.start())
                    else:
                        i = close_quote(part.start(), depth + 1)[0]
            elif marker == char and text.startswith(quote, found.start()):
                return found.start() + len(quote), quote, raw
            elif marker == '\n' and len(quote) == 1 and char != chr(96):
                break
        issues.append({'line': first_line + text.count('\n', 0, pos),
                       'problem': '引号或正则边界待复核'})
        return min(size, i), quote, raw

    pos = 0
    while match := START.search(text, pos):
        pos = match.start()
        if match[0].startswith('/'):
            if (css and match[0] == '//') or (pos and text[pos - 1] == '\\'):
                pos += 2
                continue
            end = skip_comment(pos)
            yield Piece(base + pos, base + end, text[pos:end], '代码注释', raw=True)
        else:
            end, quote, raw = close_quote(pos)
            body = text[pos + len(quote):end - len(quote)]
            yield Piece(base + pos, base + end, body, raw=raw)
        pos = max(pos + 1, end)


class Markup(HTMLParser):
    """Separate HTML copy, attributes, inline client scripts and comments."""
    def __init__(self, source, starts, issues):
        super().__init__(convert_charrefs=True)
        self.source, self.starts, self.issues = source, starts, issues
        self.parts = []
        self.tag = ''

    def here(self):
        line, column = self.getpos()
        return self.starts[line - 1] + column

    def handle_starttag(self, tag, attrs):
        self.tag = tag
        start = self.here()
        markup = self.get_starttag_text()
        search_from = 0
        for name, value in attrs:
            if value:
                index = markup.find(value, search_from)
                if index < 0:
                    continue
                search_from = index + len(value)
                kind = {'title': '提示', 'aria-label': '字段', 'alt': '字段',
                        'placeholder': '字段', 'value': '字段'}.get(name, '网页控件')
                self.parts.append(Piece(start + index, start + search_from, value, kind,
                                        tag=f'{tag}@{name}'))

    def handle_endtag(self, tag):
        self.tag = ''

    def handle_comment(self, data):
        start = self.here()
        self.parts.append(Piece(start, start + len(data) + 7, data, '代码注释', raw=True))

    def handle_data(self, data):
        start = self.here()
        if self.tag in ('script', 'style'):
            lang = '.js' if self.tag == 'script' else '.css'
            self.parts.extend(lex_code(data, lang, self.issues, start, self.getpos()[0]))
        else:
            kind = {'button': '按钮', 'option': '菜单', 'label': '字段',
                    'title': '页签', 'a': '菜单'}.get(self.tag, '网页控件')
            self.parts.append(Piece(start, start + len(data), data, kind, tag=self.tag))


SCOPES = re.compile(
    r'(?m)^[ \t]*(?:(?:(?:abstract|final|base|sealed|mixin)\s+)*'
    r'(?:class|enum|extension|mixin)\s+|(?:async\s+)?(?:def|function)\s+'
    r'|(?:Future(?:<[^\n]+?>)?|Widget|void|String|bool)\s+(?:get\s+)?)([\w$]+)')
CALL = re.compile(r'(?:(\b[\w.]+)(?:<[\w., ?]+>)?\s*)?([()\[\]{}])')
ROUTE = re.compile(r"""(?:ResearchCommand\._|CommandStep)\(\s*['"]([\w.:-]+)['"]""")
WIDGET = re.compile(r'(?:\b(Text|SelectableText)\s*\(\s*|'
                    r'\b(tooltip|hintText|labelText|semanticsLabel)\s*:\s*)'
                    r'(?:_?tr?\(\s*)?(?!null\b)([A-Za-z_][\w.]*)'
                    r'(?=\s*(?:[),!\[]|\?\[))')
UI_STACK = (
    ('提示', re.compile(r'Tooltip|HelpTrigger')),
    ('菜单', re.compile(r'Menu|Dropdown|ComboBox|SelectItem')),
    ('工具栏', re.compile(r'Tool[bB]ar|ToolButton|AppBar|ActionBar|TopBar|CommandBar|Ribbon|DesktopTaskBar|ActionDef')),
    ('页签', re.compile(r'^(?:Tab|TabBar|NavigationDestination|NavigationRailDestination)$')),
    ('状态提示', re.compile(r'SnackBar|Notice|showWarning|showError|_notify|showMessage|Toast')),
    ('字段', re.compile(r'InputDecoration|FormField|TextField|_field|_number|_select')),
    ('按钮', re.compile(r'Button|Chip|ActionTile')),
    ('校验消息', re.compile(r'Error|Exception|assert|invalid|reject|raise_|fail')),
    ('命令步骤', re.compile(r'CommandStep')),
    ('命令', re.compile(r'ResearchCommand|CommandEntry')),
    ('对话框', re.compile(r'Dialog|BottomSheet|Modal')),
    ('界面文字', re.compile(r'^(?:Text|SelectableText|TextSpan|ListTile|CheckboxListTile|'
                           r'RadioListTile|SwitchListTile|ExpansionTile|StudioValue|StudioHeading|'
                           r'Label|StringVar|T|tr|t|title|header|_section|_label)$')),
)
NAMED = re.compile(r'\b(tooltip|hintText|labelText|helperText|semanticsLabel|errorText|'
                   r'error|warning|issue|status|keywords|aliases|message)\s*[:=]\s*(?:\[[^\]]*)?'
                   r'(?:_?tr?\(\s*)?$')
GUIDES = {'handbook', 'first_run', 'learning_docs', 'learning', 'lessons', 'tutorial',
          'algorithm_guide', 'learning_center', 'lesson_models', 'learning_experiments'}
TEMPLATES = re.compile(r'report|output|artwork|publication|_plot|charts|_tables|html3d|figure|tex_')


def classify(path, piece, source, stack):
    if piece.kind:
        return piece.kind
    left = source[max(0, piece.start - 160):piece.start]
    right = source[piece.end:piece.end + 20]
    if named := NAMED.search(left):
        key = named[1]
        if key in ('keywords', 'aliases'):
            return KEY
        if key == 'tooltip':
            return '提示'
        if key in ('hintText', 'labelText', 'helperText', 'semanticsLabel'):
            return '字段'
        return '状态提示'
    calls = [name for name, _ in stack[-12:] if name]
    if (re.search(r'(?:==|!=|(?<!\w)case\s*)\s*$', left) or
            (re.search(r'\[\s*$', left) and re.match(r'\s*\]', right))):
        return KEY
    if path.name == 'action_bar.dart' and '=>' in source[piece.end:piece.end + 150].split('\n')[0]:
        return KEY
    if any(not name and re.search(r'\bALIASES\s*=\s*$', source[max(0, start-50):start])
           for name, start in stack[-3:]):
        return KEY
    if path.name in ('elements.py', 'element_table.dart'):
        return '元素表标签'
    if path.name == 'desktop_language.dart':
        return '本地化词条'
    if path.name == 'command_registry.dart' and any('ResearchCommand' in c for c in calls):
        if any('CommandStep' in c for c in calls):
            return '命令步骤'
        return '命令'
    if path.stem in GUIDES:
        return '手册与教学'
    if path.suffix in ('.html', '.js', '.css'):
        return '网页控件'
    if path.name == 'scientific_labels.dart':
        return KEY if re.match(r'\s*=>', right) else '本地化词条'
    if re.search(r'\b(?:raise|throw)\s+[\w.]+\(\s*$', left):
        return '校验消息'
    if 'DesktopAction' in calls:
        if 'DesktopHeader' in calls:
            start = next(i for c, i in reversed(stack) if c == 'DesktopHeader')
            if re.search(r'\bmenu\s*:\s*\[', source[start:piece.start]):
                return '菜单'
        return '工具栏'
    if path.name == 'desktop_shell.dart' and '操作' in piece.text:
        return '工具栏'
    if calls:
        context = ' '.join(calls)
        for role, rx in UI_STACK:
            if rx.search(context) or (role in ('页签', '界面文字') and any(rx.search(c) for c in calls)):
                return role
    if TEMPLATES.search(path.stem):
        return '图表与报告'
    if path.name == 'command_registry.dart':
        return '命令'
    if re.match(r'\s*:', right) and re.search(r'[{,]\s*$', left):
        return KEY
    return '待判定文本'


def flags_for(text, role, context):
    flags = []
    if CORRUPT.search(text):
        flags.append('疑似乱码或替换字符')
    if HAN.search(text) and PLACEHOLDER.search(text):
        flags.append('疑似占位符残留')
    if role not in NON_RENDER | {KEY, SITE}:
        for mistake, hint in VOCAB:
            if mistake in text:
                flags.append(f'术语核对 {mistake} → {hint}')
        # Avoid flagging historical keys, valid search aliases or cautions such as
        # “FWHM cannot be replaced by HWHM”. Only a direct contradictory gloss is flagged.
        if re.search(r'(?i)(?<![a-z])FWHM\s*[=:：（(]\s*半高半宽|半高半宽\s*[（(]\s*FWHM\b', text):
            flags.append('术语核对 FWHM 表示半高全宽')
        if re.search(r'(?i)(?<![a-z])HWHM\s*[=:：（(]\s*半高全宽|半高全宽\s*[（(]\s*HWHM\b', text):
            flags.append('术语核对 HWHM 表示半高半宽')
        # 化学计量 can correctly refer to stoichiometry outside this specific menu.
        if text.strip() == '化学计量' and 'chemometrics(' in context:
            flags.append('统计菜单术语核对 化学计量学')
        if text.strip() in ('XRD 衍射', 'XRD衍射') and 'xrd(' in context:
            flags.append('导航标题核对 X 射线衍射')
    return flags


def classify_status(role):
    if role in NON_RENDER:
        return '非界面来源'
    if role == KEY:
        return '键或别名，未证实显示'
    if role == SITE:
        return '运行时取值待核实'
    if role in UNCERTAIN:
        return '用途未核实'
    if role in ('本地化词条', '手册与教学', '图表与报告', '元素表标签'):
        return '间接文案候选'
    return '界面文案候选'


DART_CONTAINER = re.compile(r'(?m)^(?:(?:abstract|final|sealed|base|interface)\s+)*'
                            r'(?:(?:class|enum|mixin|extension)\s+(\w+)|\}[; \t]*$)')


def command_paths(source):
    """Match literal IDs to declared command areas, sections and prerequisites."""
    areas = dict(re.findall(r"(?m)^  '(\w+)':\s*\('([^']+)'", source))
    sections = {name: (areas.get(area, area), label) for name, area, label in re.findall(
        r"(?m)^  (\w+)\('(\w+)',\s*'([^']+)'", source.partition('enum _Section')[2].partition('enum _Input')[0])}
    inputs = dict(re.findall(r"(?m)^  (\w+)\(\s*'([^']+)'", source.partition('enum _Input')[2]))
    entries = {}
    for match in re.finditer(r"ResearchCommand\._\(\s*'([\w.:-]+)',\s*_Section\.(\w+),"
                             r"\s*_Input\.(\w+),\s*'([^']+)'", source):
        action, section, requirement, title = match.groups()
        parts = [*sections.get(section, (section,)), title]
        entries[action] = (' → '.join(dict.fromkeys(parts)), inputs.get(requirement, requirement))
    return entries


def locate(path, source, issues):
    starts = offsets(source)
    if path.suffix == '.py':
        pieces = list(python_pieces(source, starts, issues))
    elif path.suffix == '.html':
        parser = Markup(source, starts, issues)
        parser.feed(source)
        parser.close()
        pieces = parser.parts
    else:
        pieces = list(lex_code(source, path.suffix, issues))
    # Mask literals/comments before locating scopes and variable-only UI bindings.
    # Preserve every offset. A code example inside a string must not become a widget.
    chars = list(source)
    for part in pieces:
        chars[part.start:part.end] = re.sub(r'[^\n]', ' ', source[part.start:part.end])
    code = ''.join(chars)
    del chars
    scopes = [(0, path.stem)]
    containers = [(0, '')]
    if path.suffix == '.dart':
        containers.extend((m.start(), m[1] or '') for m in DART_CONTAINER.finditer(code))
    positions = [p for p, _ in containers]
    for match in SCOPES.finditer(code):
        owner = containers[bisect.bisect_right(positions, match.start()) - 1][1]
        title = match[1]
        if owner and owner != title:
            title = owner + '.' + title
        scopes.append((match.start(), title))
    navigation = command_paths(source) if path.name == 'command_registry.dart' else {}
    points = [s[0] for s in scopes]
    rows, seen_lines = [], set()
    stack, last = [], 0

    def emit(pos, text, role, dynamic=False, tag='', command=''):
        line = bisect.bisect_right(starts, pos)
        col = pos - starts[line - 1] + 1
        text = text.strip()
        han = bool(HAN.search(text))
        flags = flags_for(text, role, source[max(0, pos-90):pos])
        if han:
            seen_lines.add(line)
        if not han and not flags and role != SITE and text.isascii():
            return
        if not text:
            return
        symbol = not han and not flags and role != SITE
        if symbol and (role in NON_RENDER or not any(ord(c) > 127 and not c.isspace() for c in text)):
            return
        nearby = scopes[bisect.bisect_right(points, pos) - 1][1]
        route, requirement = '', ''
        if navigation:
            if command:
                nearby = 'CommandStep' if role == '命令步骤' else 'ResearchCommand'
            elif nearby == 'CommandContext' and pos > source.find('const commandAreas'):
                nearby = 'commandAreas'
            for name, start in reversed(stack):
                if name == 'ResearchCommand._' and (found := ROUTE.match(source, start)):
                    route, requirement = navigation.get(found[1], ('', ''))
                    break
        elif role == '菜单' and any(c == 'DesktopHeader' for c, _ in stack):
            route = '顶部栏 → 工具与设置'
        elif role == '工具栏' and any(c == 'DesktopHeader' for c, _ in stack):
            route = '顶部栏'
        rows.append(dict(entry_path=relative(path), line=line, column=col,
                         window_type=tag or nearby, category=role, trigger_hint=TRIGGER[role],
                         navigation_hint=route, required_input_hint=requirement,
                         command_id=command, status=classify_status(role),
                         content='含汉字' if han else '动态绑定' if role == SITE else
                         '非 ASCII 符号' if symbol else '编码待核实',
                         dynamic=bool(dynamic), flags=flags, text=text))

    for part in pieces:
        if path.suffix != '.html':
            for opening in CALL.finditer(code, last, part.start):
                if opening[2] in '([{':
                    stack.append((opening[1], opening.start()))
                elif stack:
                    stack.pop()
        last = part.end
        if part.text.isascii() and not re.search(r'\\[uUx]', part.text):
            continue
        role = classify(path, part, source, stack)
        route = ''
        if path.name == 'command_registry.dart':
            for name, start in reversed(stack):
                if name in ('ResearchCommand._', 'CommandStep'):
                    command = ROUTE.match(source, start)
                    if command:
                        route = command[1]
                        break
        # Split long localized tables and embedded template strings on physical
        # source lines. The line number stays useful for duplicated messages.
        body_start = source.find(part.text, part.start, part.end)
        pos = body_start if body_start >= 0 else part.start
        for row in part.text.split('\n'):
            body, kind = row, role
            if path.name == 'i18n_data.py' and role not in NON_RENDER:
                if row.lstrip().startswith('#'):
                    kind = '代码注释'
                elif '||' in row:
                    body = row.partition('||')[0]
                    kind = '本地化词条'
            if not part.raw and '\\' in body:
                body = unescape(body)
            if body == '\ufeff' and row.lower() == r'\ufeff':
                # Explicit BOM stripping/serialization is not visible UI text.
                pos += len(row) + 1
                continue
            if body.strip():
                dynamic = role not in NON_RENDER and (part.dynamic or (not part.raw and SLOT.search(body)))
                emit(pos + len(row) - len(row.lstrip()), body, kind, dynamic, part.tag, route)
            pos += len(row) + 1

    stack.clear()
    if path.suffix == '.dart':
        for match in WIDGET.finditer(code):
            # A masked string before the next token is an existing literal.
            prefix = source[match.start():match.start(3)]
            if re.search(r"""['"\n]""", prefix):
                continue
            element = match[1] or match[2]
            emit(match.start(), f'{element} ← {match[3]}', SITE, True)
    han_lines = {n for n, row in enumerate(source.split('\n'), 1) if HAN.search(row)}
    missed = han_lines - seen_lines
    for number in sorted(missed):
        a = starts[number - 1]
        end = starts[number] if number < len(starts) else len(source)
        emit(a, source[a:end], '未解析文本')
    rows.sort(key=lambda r: (r['line'], r['column']))
    return rows, len(han_lines), len(missed)


def count_rows(rows):
    zh = [r for r in rows if r['content'] == '含汉字']
    status = Counter(r['status'] for r in zh)
    return dict(chinese_locations=len(zh),
                distinct_chinese_texts=len({r['text'] for r in zh}),
                direct_candidates=status['界面文案候选'],
                indirect_candidates=status['间接文案候选'],
                uncertain=status['用途未核实'], keys_aliases=status['键或别名，未证实显示'],
                comments_docstrings=status['非界面来源'],
                dynamic_chinese=sum(r['dynamic'] for r in zh),
                dynamic_bindings=sum(r['category'] == SITE for r in rows),
                symbol_only_locations=sum(r['content'] == '非 ASCII 符号' for r in rows),
                flagged_locations=sum(bool(r['flags']) for r in rows))


def coverage(rows, raw_han):
    sets = {'han_ui': set(), 'han_uncertain': set(), 'han_keys': set(),
            'han_comments': set(), 'symbols': set(), 'han_source': raw_han}
    examples = defaultdict(list)
    for r in rows:
        kind = r['category']
        if kind == SITE:
            continue
        group = ('han_comments' if kind in NON_RENDER else 'han_keys' if kind == KEY else
                 'han_uncertain' if kind in UNCERTAIN else 'han_ui')
        for char in sorted(set(r['text'])):
            if char.isascii() or char.isspace():
                continue
            if HAN.fullmatch(char):
                sets[group].add(char)
            elif group in ('han_ui', 'han_uncertain'):
                sets['symbols'].add(char)
            else:
                continue
            if len(examples[char]) < 3:
                examples[char].append(f"{r['entry_path']}:{r['line']}")
    sets['han_possible'] = sets['han_ui'] | sets['han_uncertain']
    sets['han_all'] = set.union(*(s for k, s in sets.items() if k != 'symbols'))
    sets['han_basic'] = {c for c in sets['han_all'] if 0x4e00 <= ord(c) <= 0x9fff}
    summaries, failures = [], defaultdict(list)
    for name in FONTS:
        path = FONT_DIR / name
        if not safe(path) or not path.is_file():
            raise FileNotFoundError(f'缺少应用字体 {name}')
        with TTFont(path, lazy=True) as font:
            cmap = font.getBestCmap()
            if not cmap:
                raise ValueError(f'缺少 Unicode cmap {name}')
            points = {cp for cp, glyph in cmap.items() if glyph and glyph != '.notdef'}
        missing = {}
        for key, chars in sets.items():
            absent = sorted(c for c in chars if ord(c) not in points)
            missing[key] = dict(seen=len(chars), covered=len(chars) - len(absent),
                                missing=len(absent), characters=''.join(absent))
            if key in ('han_all', 'symbols'):
                for char in absent:
                    failures[char].append(name)
        summaries.append(dict(font=relative(path), unicode_cmap_size=len(points),
                              coverage=missing))
    gaps = [dict(character=c, codepoint=f'U+{ord(c):04X}',
                 name=unicodedata.name(c, '未命名'), buckets=[k for k, chars in sets.items() if c in chars],
                 missing_fonts=failures[c], examples=examples[c])
            for c in sorted(failures)]
    return {'observed_distinct': {name: len(chars) for name, chars in sets.items()},
            'fonts': summaries, 'missing': gaps,
            'han_missing_in_any_sc': len(sets['han_all'].intersection(failures)),
            'basic_han_missing_in_any_sc': len(sets['han_basic'].intersection(failures)),
            'han_missing_in_all_sc': sum(len(failures.get(c, [])) == len(FONTS)
                                         for c in sets['han_all']),
            'possible_han_missing_in_any_sc': len(sets['han_possible'].intersection(failures)),
            'symbols_missing_in_any_sc': len(sets['symbols'].intersection(failures)),
            'symbols_missing_in_all_sc': sum(len(failures.get(c, [])) == len(FONTS)
                                             for c in sets['symbols'])}


def audit():
    rows, files, issues = [], [], []
    source_han = set()
    for path in sorted(sources()):
        raw = path.read_bytes()
        problems = []
        try:
            text = raw.decode('utf-8-sig')
            encoding = 'utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8'
        except UnicodeDecodeError as exc:
            problems.append({'line': 1 + raw[:exc.start].count(b'\n'),
                             'problem': f'非 UTF-8 字节，偏移 {exc.start}，仅做替换解码'})
            encoding = 'invalid-utf8'
            text = raw.decode('utf-8-sig', errors='replace')
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        source_han.update(HAN.findall(text))
        extracted, physical, missed = locate(path, text, problems)
        flagged = {r['line'] for r in extracted if r['flags']}
        for line, row in enumerate(text.split('\n'), 1):
            if line not in flagged and ('\0' in row or CORRUPT.search(row)):
                problems.append({'line': line, 'problem': '字面量外可疑编码或控制符'})
        files.append(dict(entry_path=relative(path), encoding=encoding, source_han_lines=physical,
                          unparsed_han_lines=missed, source_warnings=len(problems),
                          **count_rows(extracted)))
        rows.extend(extracted)
        issues.extend({'entry_path': relative(path), **item} for item in problems)
    chinese = [r for r in rows if r['content'] == '含汉字']
    stats = dict(files_scanned=len(files),
                 files_with_chinese=sum(bool(f['chinese_locations']) for f in files),
                 source_han_lines=sum(f['source_han_lines'] for f in files),
                 unparsed_han_lines=sum(f['unparsed_han_lines'] for f in files),
                 file_warnings=len(issues), **count_rows(rows))
    return {
        'scope': {
            'method': '只读静态近似清单。未执行应用、触发控件、渲染文本或进行人工逐条审校。',
            'paths': ['desktop/flutter_ui/lib/**/*.dart', 'desktop/{core,workbench,server}/*.py',
                      'desktop 根目录应用模块白名单', *('desktop/' + n for n in WEB)],
            'excluded': '测试、生成数据、构建结果、依赖库、用户或研究文件、系统字体和外部资源。',
            'locations': '按字面量及物理行记录，行列从 1 开始。重复文案保留多处。按提取文本去重，不合并相邻表达式。',
            'entries': 'entry_path 为仓库相对路径。navigation_hint 与 required_input_hint 来自匹配的命令注册或顶部栏声明，未识别时留空。',
            'text': '保留动态占位和原始代码结构，识别 Unicode 转义。CSV 对公式前缀加保护单引号，JSON 保留提取值。',
            'status': '类别、窗口和触发条件由相邻声明、控件、命令标识与文件用途推断。映射键可能被复用为界面文案。',
            'dynamic': '动态中文含显式插值或占位。动态绑定仅识别部分 Dart 控件，不代表运行时文案总数。',
            'boundaries': '未解析行是含汉字且未定位到中文片段的源码行。命中一段不保证同一行全部文本均已解析。',
            'review': '候选、键名、注释、编码及术语提示分别统计。术语规则只提示核对，不自动改字。',
            'glyphs': '以五个字体的最佳 Unicode cmap 为准。仅说明存在映射，不能证明字形地区、布局或实际回退正确。',
            'groups': 'han_ui 为界面及间接候选，han_possible 加用途未核实文本，han_all 含源码、键和注释。各集合可重叠。',
            'symbols': 'symbols 为候选与未判定文本中非 ASCII、非汉字、非空白的字符。符号允许回退，未计作汉字缺失。',
            'basic': 'han_basic 仅指扫描到的 U+4E00–U+9FFF，不代表任一外部常用字标准全集。',
        },
        'counts': stats,
        'files_by_type': dict(Counter(Path(f['entry_path']).suffix for f in files)),
        'chinese_by_category': dict(Counter(r['category'] for r in chinese).most_common()),
        'chinese_by_status': dict(Counter(r['status'] for r in chinese).most_common()),
        'glyphs': coverage(rows, source_han), 'source_warnings': issues, 'files': files,
        'flagged': [r for r in rows if r['flags']],
    }, rows


def output_dir():
    parent = DESKTOP / 'flutter_ui/build/zh522'
    if not safe(parent):
        raise ValueError('输出目录不能是链接')
    parent.mkdir(parents=True, exist_ok=True)
    folder = parent / datetime.now(timezone.utc).strftime('language-%Y%m%dT%H%M%S%fZ')
    folder.mkdir(exist_ok=False)
    return folder


def write_csv(path, rows, fields):
    def cell(value):
        if isinstance(value, list):
            value = ' | '.join(value)
        # CSV is for spreadsheet review. The JSON output keeps the original text.
        if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
            return "'" + value
        return value
    with path.open('x', encoding='utf-8-sig', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(fields)
        writer.writerows([cell(row[key]) for key in fields] for row in rows)


def save(folder, summary, rows, args):
    if args.json:
        for name, data in [('summary', summary), ('locations', rows)]:
            with (folder / (name + '.json')).open('x', encoding='utf-8') as output:
                json.dump(data, output, ensure_ascii=False, indent=2 if name == 'summary' else None)
                output.write('\n')
    if args.csv:
        for name, data in [('locations', rows), ('flagged', summary['flagged']),
                           ('files', summary['files'])]:
            fields = list(summary['files'][0] if name == 'files' else rows[0])
            write_csv(folder / (name + '.csv'), data, fields)
        write_csv(folder / 'glyphs.csv', summary['glyphs']['missing'],
                  ['character', 'codepoint', 'name', 'buckets', 'missing_fonts', 'examples'])
        write_csv(folder / 'source_warnings.csv', summary['source_warnings'],
                  ['entry_path', 'line', 'problem'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='Write summary.json and locations.json')
    parser.add_argument('--csv', action='store_true', help='Write UTF-8 CSV review tables')
    parser.add_argument('--strict-han', action='store_true',
                        help='Return a nonzero status for a candidate Han missing in any SC font')
    args = parser.parse_args()
    if not sys.dont_write_bytecode:
        parser.error('Use -B to avoid writing bytecode into the checkout.')
    if not (DESKTOP / 'flutter_ui/lib').is_dir() or not (DESKTOP / 'core').is_dir():
        parser.error('Expected the desktop source tree.')
    summary, rows = audit()
    print('离线静态检查，界面显示与触发条件未实机核实。')
    print(json.dumps(summary['counts'], ensure_ascii=False))
    for font in summary['glyphs']['fonts']:
        cov = font['coverage']
        print(Path(font['font']).name,
              '汉字缺失', cov['han_all']['missing'], '候选汉字缺失', cov['han_possible']['missing'],
              '其他字符缺失', cov['symbols']['missing'])
    print(json.dumps(summary['glyphs']['observed_distinct'], ensure_ascii=False))
    print('汉字在全部字体中均缺失', summary['glyphs']['han_missing_in_all_sc'],
          '非汉字符号需额外回退', summary['glyphs']['symbols_missing_in_all_sc'])
    if args.json or args.csv:
        folder = output_dir()
        save(folder, summary, rows, args)
        print('reports:', relative(folder))
    # Review flags and possible symbol fallback are not automatic failures.
    return int(bool(summary['source_warnings'] or summary['counts']['unparsed_han_lines'] or
                    summary['glyphs']['han_missing_in_all_sc'] or
                    (args.strict_han and summary['glyphs']['possible_han_missing_in_any_sc'])))


if __name__ == '__main__':
    raise SystemExit(main())
