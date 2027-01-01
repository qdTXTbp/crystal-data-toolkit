part of 'sheet_editor.dart';

typedef _SortInput = ({List<int> ids,List<String> keys,bool descending});

/// One comparison per cell conversion. Stable ties refer to the canonical row
/// and missing readings stay at the end for either direction.
List<int> _sortedRows(_SortInput input) {
  final numbers = <double?>[];
  const missing = {'','—','--','na','n/a','nan','?','.'};
  final absent = <bool>[];
  bool numeric = true;
  for (final key in input.keys) {
    final value=key.trim();
    final empty=missing.contains(value.toLowerCase());
    absent.add(empty);
    final v=empty?null:double.tryParse(value);
    if (!empty && (v==null || !v.isFinite)) numeric=false;
    numbers.add(v);
  }
  final order=List<int>.generate(input.ids.length,(i)=>i);
  order.sort((i,j){
    if(absent[i]!=absent[j])return absent[i]?1:-1;
    final rank = absent[i]?0:numeric
        ? numbers[i]!.compareTo(numbers[j]!)
        : input.keys[i].compareTo(input.keys[j]);
    return rank==0?input.ids[i].compareTo(input.ids[j]):input.descending?-rank:rank;
  });
  return [for (final index in order) input.ids[index]];
}

extension _SheetView on _SheetEditorState {
  int get _count => _order?.length ?? rows.length;
  int _sourceRow(int display) => _order?[display] ?? display;
  int _position(int source) => _positions?[source] ?? source;
  SheetRange get _displaySelection => (_position(r),c,_position(endR),endC);
  int get _firstVisible => math.min(_position(r),_position(endR));
  int get _lastVisible => math.max(_position(r),_position(endR));
  List<int> get _chosenIds => [
    for(int i=_firstVisible;i<=_lastVisible;i++) _sourceRow(i),
  ];
  SheetRows get _gridRows => _order==null?rows:[for (final id in _order!) rows[id]];
  void _selectVisible(SheetRange v, {bool reveal=false}) =>
      selectRange((_sourceRow(v.$1),v.$2,_sourceRow(v.$3),v.$4),reveal:reveal);

  void _originalOrder() {
    _order=null;
    _positions=null;
    _sortBy=null;
    _descending=false;
    _filters.clear();
    _viewRevision++;
  }

  void _expose(int id) {
    if (_positions != null && _position(id)<0) _originalOrder();
  }

  Future<void> _arrange({int? sort, bool descending=false,
      Map<int,String> filters=const {}, bool reveal=true}) async {
    final source=rows;
    final indices=<int>[
      for(int i=header?1:0;i<source.length;i++)
        if (filters.entries.every((v)=>source[i][v.key].toLowerCase().contains(v.value.toLowerCase()))) i
    ];
    if(indices.isEmpty && filters.isNotEmpty) throw const FormatException('当前条件没有匹配行，已保留原视图。');
    List<int> order=indices;
    if(sort!=null){
      final input=(ids:indices,keys:[for(final i in indices) source[i][sort]],descending:descending);
      order=indices.length>=20000 ? await compute(_sortedRows,input) : _sortedRows(input);
    }
    if(!mounted || !identical(source,rows) || finished)return;
    if(header)order.insert(0,0);
    final reverse=List<int>.filled(rows.length,-1);
    for(int i=0;i<order.length;i++)reverse[order[i]]=i;
    _order=order;
    _positions=reverse;
    _sortBy=sort;
    _descending=descending;
    _filters..clear()..addAll(filters);
    _viewRevision++;
    _dropReview();
    if(_position(r)<0 || _position(endR)<0){
      final id=_sourceRow(header && order.length>1 ? 1 : 0);
      selection=(id,c,id,c);
    }
    if(reveal) {
      status = widget.english
          ? 'View only · ${order.length} / ${rows.length} rows · Right-click the column heading for more'
          : '仅调整显示 · ${order.length} / ${rows.length} 行 · 右键列头可还原或生成子表';
      revealAfterLayout(endR,endC);
      queueView();
    }
  }

  Future<void> _columnMenu(int column,Offset global) async {
    if(busy || finished || !mounted)return;
    String t(String zh,String en)=>widget.english?en:zh;
    final screen=Overlay.of(context).context.findRenderObject() as RenderBox;
    final start=screen.globalToLocal(global);
    final owner=(widget.asset['id'],hash,transfer.revision,_viewRevision);
    final option=await showMenu<String>(context:context,
      position:RelativeRect.fromRect(start&Size.zero,Offset.zero&screen.size),
      items:[
        for(final (key,icon,title) in [
          ('升序',Icons.arrow_upward,t('升序','Ascending')),
          ('降序',Icons.arrow_downward,t('降序','Descending')),
          ('筛选保留',Icons.filter_alt_outlined,t('筛选显示','Filter view')),
          if(_order!=null)('还原行序',Icons.filter_alt_off_outlined,t('清除排序与筛选','Clear sort and filters')),
          if(_order!=null)('视图子表',Icons.copy_all_outlined,t('按显示顺序生成草稿','Create draft from visible rows')),
          ('冻结列',Icons.view_column_outlined,_pinned>0?t('取消冻结列','Unfreeze columns'):t('冻结至 C${column+1}','Freeze through C${column+1}')),
          ('冻结行',Icons.table_rows_outlined,_freezeFirst?t('取消冻结首行','Unfreeze first row'):t('冻结首行','Freeze first row')),
          ('列宽',Icons.width_normal_outlined,t('设置列宽','Column width')),
        ]) PopupMenuItem(value:key,child:Row(children:[
          Icon(icon,size:18),const SizedBox(width:10),Flexible(child:Text(title))])),
      ]);
    if(!mounted || option==null || busy || finished ||
        owner!=(widget.asset['id'],hash,transfer.revision,_viewRevision))return;
    if(c!=column) selectRange((endR,column,endR,column));
    if(option=='冻结列'||option=='冻结行'){
      _sheetChange((){
        if(option=='冻结列'){
          _pinned=_pinned>0?0:column+1;
        }else {
          _freezeFirst=!_freezeFirst;
        }
        _viewRevision++;
      });
      queueView();
      gridFocus.requestFocus();
      return;
    }
    await run(option);
  }

  void _changeWidth(int column, double width){
    if(!mounted || busy || finished || column>=columns.length)return;
    final sized=width.clamp(60,640).roundToDouble();
    _sheetChange((){
      _widths={..._widths,column:sized};
      if(sized==SheetGrid.cellWidth)_widths.remove(column);
      _viewRevision++;
    });
    queueView();
  }

  double _columnStart(int index) {
    double x=0;
    for(int i=0;i<index;i++)x+=_widths[i]??SheetGrid.cellWidth;
    return x;
  }

  int _columnAt(double offset){
    double x=0;
    for(int i=0;i<columns.length;i++){
      if(offset<=x)return i;
      x+=_widths[i]??SheetGrid.cellWidth;
    }
    return columns.length-1;
  }

  Map<String,dynamic> get _preferences => {
    if(_sortBy!=null)'order':[_sortBy,_descending],
    if(_pinned>0)'pinned':_pinned,
    if(_freezeFirst)'first':true,
    if(_widths.isNotEmpty)'widths':{for(final e in _widths.entries)'${e.key}':e.value.round()},
  };
}
