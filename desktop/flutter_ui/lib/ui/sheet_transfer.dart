import 'sheet_offset.dart';

/// Framed table requests. Page offsets are absolute row numbers, including a header.
class SheetTransfer {
  SheetTransfer(this.send, this.progress);
  final Future<dynamic> Function(String, Map<String, dynamic>) send;
  final void Function(double?) progress;
  String hash = '';
  String? revision;
  int size = 0;
  List<List<String>> base = const [];

  Future<Map> open() async {
    final response = await send('open', {'paged': true});
    hash = response['sha256'];
    revision = response['revision'];
    size = response['pageSize'] ?? 0;
    if (size < 0 || size > 150001 || size != 0 && revision == null)
      throw const FormatException('分块参数无效。');
    response['rows'] = await read(response);
    if (response['draft'] case final Map saved) {
      saved['rows'] = await read(saved);
    }
    return response;
  }

  Future<List<List<String>>> read(Map part) async {
    final data = <List<String>>[];
    final count = part['count'] ?? (part['rows'] as List).length;
    if (count is! int || count < 0 || count > 150001)
      throw const FormatException('分块总行数无效。');
    void append(List rows) {
      if (rows.isEmpty ||
          data.length + rows.length > count ||
          (data.length + rows.length < count && rows.length != size)) {
        throw const FormatException('分块不完整，已停止读取。');
      }
      for (final row in rows) data.add(List<String>.from(row));
    }

    if (count > 0) append(part['rows']);
    while (data.length < count) {
      progress(data.length / count);
      final page = await send('page', {
        'sha256': hash,
        'offset': data.length,
        'ticket': part['ticket'],
        'release': data.length + size >= count
      });
      if (page['offset'] != data.length)
        throw const FormatException('分块位置不一致。');
      append(page['rows']);
    }
    progress(null);
    return data;
  }

  Future<void> discard(List<List<String>> original,
      {bool closing = false}) async {
    await send('discard', {
      'sha256': hash,
      'closing': closing,
      if (revision != null) 'revision': revision
    });
    if (revision != null) revision = '';
    base = original;
  }

  Future<Map> write(String action, List<List<String>> rows,
      List<Map<String, dynamic>> columns, bool header) async {
    final body = <String, dynamic>{
      'sha256': hash,
      'columns': [
        for (final column in columns)
          if (!column.containsKey('yOffset'))
            column
          else if (seriesOffset(column) == 0)
            {...column}..remove('yOffset')
          else
            {...column, 'yOffset': seriesOffset(column)}
      ],
      'header': header,
      if (revision != null) 'revision': revision
    };
    if (size > 0 && (rows.length > size || base.length > size)) {
      final changed = <int>[];
      String? ticket;
      bool same(int i) {
        if (i >= base.length || base[i].length != rows[i].length) return false;
        if (identical(rows[i], base[i])) return true;
        for (int j = 0; j < columns.length; j++) {
          if (columns[j]['live'] == true && (!header || i != 0)) continue;
          if (rows[i][j] != base[i][j]) return false;
        }
        return true;
      }

      for (int offset = 0; offset < rows.length; offset += size) {
        final end = (offset + size).clamp(0, rows.length).toInt();
        int i = offset;
        while (i < end && same(i)) i++;
        if (i == end) continue;
        progress(offset / rows.length);
        final reply = await send('stage', {
          'sha256': hash,
          'offset': offset,
          if (ticket != null) 'ticket': ticket,
          'rows': rows.sublist(offset, end)
        });
        if (reply['offset'] != offset ||
            reply['ticket'] is! String ||
            ticket != null && ticket != reply['ticket']) {
          throw const FormatException('上传分块未能确认，草稿未更改。');
        }
        ticket = reply['ticket'];
        changed.add(offset);
      }
      body.addAll({
        'count': rows.length,
        'changes': changed,
        if (ticket != null) 'ticket': ticket
      });
    } else {
      body['rows'] = rows;
    }
    progress(null);
    final reply = await send(action, body);
    if (action == 'draft') {
      if (revision != null) revision = reply['revision'] as String;
      base = const [];
      if (reply['computed'] case final Map computed) {
        final values = await read(computed);
        final keys = computed['keys'] as List;
        reply['updates'] = {
          for (int j = 0; j < keys.length; j++)
            keys[j]: [for (final row in values) row[j]]
        };
      }
    }
    return reply;
  }
}
