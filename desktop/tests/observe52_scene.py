"""The opt-in test entry point compiled in an isolated copy of lib/.

The code under test is not patched. The injected Api replaces the OS dialogs
with package fixtures and the server's noninteractive export destination.
"""
DRIVER = r"""
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/main.dart' as app;
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';

final env = Platform.environment;
final clock = Stopwatch()..start();
File out(String name) => File(env['OBS_ROOT']! + '/' + name);
int active = 0;
void record(Map data) => out('events.jsonl').writeAsStringSync(
  jsonEncode({'ms':clock.elapsedMilliseconds,'step':active,...data}) + '\n',
  mode: FileMode.append, flush:true);

class Local extends Api {
  Local() : super('http://127.0.0.1:' + env['OBS_PORT']!, token:env['OBS_TOKEN']);
  int pending = 0;
  String? pick;

  // Real-time loopback requests must be outside the test clock. Responses
  // complete inside the caller's zone so transitions remain pumpable.
  Future<T> request<T>(String path, Future<T> Function() run, [Map? body]) {
    final uri = Uri.parse(path);
    final info = {
      'api':uri.path,
      for (final key in ['fmt','xmin','xmax','lo','hi','name','type','result','mode'])
        if (uri.queryParameters.containsKey(key)) key:uri.queryParameters[key],
      for (final key in ['action','operation','kind','output','result']) if(body?[key]!=null) key:body![key],
    };
    final result = Completer<T>();
    final tick = Stopwatch()..start();
    pending++;
    Zone.root.run(() async {
      try {
        final val = await run();
        record({...info,'elapsed_ms':tick.elapsedMilliseconds,
          if(val is Map) for(final k in ['points','window','range','x_unit','fmt','count','status'])
            if(val.containsKey(k)) k:val[k],
          if(val is Map && uri.path=='/api/desktop/figures/proof')...{
            'keys':val.keys.toList(),
            for(final key in ['project','revision','sha256','digest','output','format','kind','bytes','results','assets'])
              if(val[key] is String||val[key] is num||val[key] is List) key:val[key],
            if(val['path'] is String)'leaf':File(val['path']).uri.pathSegments.last,
          },
          if(val is Map && uri.path=='/api/desktop/spectroscopy/workspace')...{
            if (body?['format']!=null)'format':body!['format'],
            for(final key in ['result','version','review_sha256','params_sha256','options_sha256','output_sha256','output','sha256','peak_positions','sampled_range'])
              if(val.containsKey(key)) key:val[key],
            if(val['source'] is Map)'source':{
              for(final k in ['project','asset','channel','sha256','parent','x_unit']) k:val['source'][k],
            },
          },
          if(val is Map && val['peaks'] is List && ['/api/fit','/api/peaks'].contains(uri.path))
            'centers':[for(final p in val['peaks'])p['center']??p['x']],
          if(val is Map && uri.path=='/api/desktop/project/result') 'returned':val['id'],
          if(val is Map && val['path'] is String && val['fmt'] != null)
            'exported':File(val['path']).uri.pathSegments.last,
        });
        result.complete(val);
      } catch(error,stack) {
        record({...info,'error':error.runtimeType.toString()});
        result.completeError(error,stack);
      } finally {
        pending--;
      }
    });
    return result.future;
  }

  @override Future<dynamic> getJson(String path) => request<dynamic>(path, () async {
    final uri = Uri.parse(path);
    if(uri.path == '/api/pick'){
      final choice=pick;
      pick=null;
      if(choice==null) throw StateError('Unexpected file chooser');
      return <String,dynamic>{'paths':<String>[choice]};
    }
    if(const {'/api/export','/api/chart/export','/api/desktop/project/report',
      '/api/desktop/project/csv','/api/desktop/project/json',
      '/api/desktop/project/publication'}.contains(uri.path)){
      // Same URL as the button sent. Omit X-Crystal-Export: choose so the
      // service saves to its own temporary library without a system dialog.
      final client = HttpClient()..findProxy = (_)=>'DIRECT';
      try {
        final req = await client.getUrl(Uri.parse(base+path));
        req.headers.set('X-Crystal-Desktop',token!);
        final reply = await req.close();
        final payload = await reply.transform(utf8.decoder).join();
        if (reply.statusCode != 200) throw ApiError(payload,reply.statusCode);
        return jsonDecode(payload);
      } finally {
        client.close(force:true);
      }
    }
    return super.getJson(path);
  });
  @override Future<dynamic> postJson(String path,Map<String,dynamic> body)=>
      request(path, ()=>super.postJson(path,body),body);
  @override Future<Uint8List> getBytes(String path)=>request(path,()=>super.getBytes(path));
}

void main(){
  // Keep flutter_tester alive across asynchronous readback of the raster.
  final live=Timer.periodic(const Duration(milliseconds:200),(_){});
  tearDownAll(live.cancel);
  testWidgets('Observe teaching cases', (t) async {
    final boundary=GlobalKey();
    final dark=ValueNotifier(false);
    Future<void> resize(Size size) async {
      t.view.devicePixelRatio=1;
      t.view.physicalSize=size;
      await t.binding.setSurfaceSize(size);
    }
    final rows=jsonDecode(out('steps.json').readAsStringSync()) as List;
    final first=rows.first['action'] as List;
    await resize(first.length==3 ? Size(first[1].toDouble(),first[2].toDouble()) : const Size(1366,768));
    HttpOverrides.global=null;
    final api=Zone.root.run(()=>Local());
    final issues=<String>{};
    Future<void> settle([int minimum=7]) async {
      int quiet = 0;
      for(int i=0;i<430;i++){
        await t.pump(const Duration(milliseconds:90));
        await t.runAsync(()=>Future<void>.delayed(const Duration(milliseconds:35)));
        final error=t.takeException();
        if(error!=null) {
          final type=error.toString().split('\n').first;
          if(issues.add(type))record({'framework_issue':type});
        }
        quiet=api.pending==0 ? quiet+1 : 0;
        if(i+1>=minimum && quiet>=4)return;
      }
      throw StateError('HTTP did not settle');
    }
    Map<String,dynamic> viewDetails() {
      final extents=<String,dynamic>{};
      final viewport=Offset.zero & t.view.physicalSize;
      for(final name in ['spectrum-visible-range','spectrum-alerts','source-details-open']) {
        final f=find.byKey(Key(name));
        if(f.evaluate().length!=1)continue;
        final rect=t.getRect(f);
        final widget=t.widget<Widget>(f);
        final target=widget is Text?find.byKey(const Key('spectrum-range-open')):f;
        final state=<String,dynamic>{
          'hit':f.hitTestable().evaluate().length==1,
          'enabled':target.evaluate().length==1 && t.widget<InkWell>(target).onTap!=null,
          'inside':viewport.intersect(rect)==rect,
          'size':[rect.width,rect.height],
        };
        if(widget is Text) {
          state['value']=widget.data;
          state['elided']=t.renderObject<RenderParagraph>(f).didExceedMaxLines;
        } else if(name=='spectrum-alerts') {
          final message=find.descendant(of:f,matching:find.byType(Text));
          state['value']=t.widget<Text>(message).data;
        } else {
          final caption=find.descendant(of:f,matching:find.byKey(const Key('sample-context')));
          state['has_source']=t.widget<Text>(caption).data?.contains('demo.csv')==true;
          state['caption_elided']=t.renderObject<RenderParagraph>(caption).didExceedMaxLines;
        }
        extents[name]=state;
      }
      final canvas=find.byKey(const Key('studio-spectrum-canvas'));
      if(canvas.evaluate().length==1)extents['chart_height']=t.getSize(canvas).height;
      for(final key in ['scope-low','scope-high']) {
        final field=find.byKey(Key(key));
        if(field.evaluate().length!=1)continue;
        final rect=t.getRect(field);
        final edit=find.descendant(of:field,matching:find.byType(EditableText));
        final content=t.state<EditableTextState>(edit).renderEditable;
        final painter=TextPainter(text:content.text, textDirection:content.textDirection,
          maxLines:1,textScaler:content.textScaler)..layout();
        extents[key]={
          'value':t.widget<TextField>(field).controller!.text,
          'hit':field.hitTestable().evaluate().length==1,
          'inside':viewport.intersect(rect)==rect,
          'bounds':[rect.left,rect.top,rect.right,rect.bottom],
          'text_width':painter.width,
          'content_width':content.size.width,
        };
        painter.dispose();
      }
      return extents;
    }
    Future<Map<String,dynamic>> activeDocument() async {
      // Measure at the size just captured, without selecting, scrolling or closing.
      final close=find.byWidgetPredicate((w)=>w is IconButton &&
          w.tooltip=='关闭文档 (Ctrl+W)' && w.onPressed!=null);
      if(close.evaluate().isEmpty){
        final menu=find.byWidgetPredicate((w)=>w is PopupMenuButton &&
            (w.tooltip?.startsWith('全部文档')??false)).hitTestable();
        if(menu.evaluate().length!=1)return {'kind':'missing'};
        await t.tap(menu);
        await settle(5);
        final active=find.byWidgetPredicate((w)=>w is CheckedPopupMenuItem &&
            w.checked && w.child is Text && (w.child as Text).data=='demo.csv');
        final hasTitle=active.hitTestable().evaluate().length==1;
        final canClose=find.text('关闭文档 (Ctrl+W)').hitTestable().evaluate().isNotEmpty;
        await t.sendKeyEvent(LogicalKeyboardKey.escape);
        await settle(5);
        return {'kind':'menu','name':'demo.csv','title_hit':hasTitle,
          'close_hit':canClose,'returned':menu.evaluate().length==1};
      }
      final tab=find.ancestor(of:close,matching:find.byWidgetPredicate((w)=>
          w is Padding && w.key is ValueKey<String> &&
          (w.key as ValueKey<String>).value.startsWith('document-')));
      final strip=find.ancestor(of:tab,matching:find.byType(ReorderableListView));
      final label=find.descendant(of:tab,matching:find.text('demo.csv'));
      if(tab.evaluate().length!=1 || strip.evaluate().length!=1 || label.evaluate().length!=1){
        return {'kind':'ambiguous','tabs':tab.evaluate().length,
          'strips':strip.evaluate().length,'labels':label.evaluate().length};
      }
      final extent=t.getRect(tab);
      final viewport=t.getRect(strip);
      final title=t.renderObject<RenderParagraph>(label);
      return {
        'kind':'tab','name':'demo.csv','title_hit':label.hitTestable().evaluate().length==1,
        'close_hit':close.hitTestable().evaluate().length==1,
        'elided':title.didExceedMaxLines,
        'bounds':[extent.left,extent.top,extent.right,extent.bottom],
        'viewport':[viewport.left,viewport.top,viewport.right,viewport.bottom],
      };
    }
    Future<Map<String,dynamic>> toolbar(List a) async {
      final window=Offset.zero & t.view.physicalSize;
      final result=<String,dynamic>{
        'screen_px':[a[3],a[4]], 'scale_percent':a[5], 'logical_px':[a[1],a[2]],
        'details':viewDetails(),
        'active_document':await activeDocument(),
      };
      for (final key in ['run-spectrum.compare','spectrum-layers']) {
        final target=find.byKey(ValueKey<String>(key));
        final layers=key=='spectrum-layers';
        final hit=target.hitTestable().evaluate().length==1;
        final data=<String,dynamic>{'hit':hit};
        result[key]=data;
        if (!hit) continue;
        final title=layers?t.widget<PopupMenuButton<String>>(target).tooltip!:'叠加';
        final box=t.getRect(target);
        final text=find.descendant(of:target,matching:find.text(title));
        final caption=text.evaluate().isNotEmpty &&
          window.intersect(t.getRect(text.first))==t.getRect(text.first);
        data.addAll({'name':title, 'label_visible':caption,
          'size':[box.width,box.height], 'center':[box.center.dx,box.center.dy]});
        await t.tap(target);
        await settle(5);
        data['opened']=layers ?
          find.byWidgetPredicate((w)=>w is CheckedPopupMenuItem).evaluate().isNotEmpty :
          find.text('叠加对照谱').evaluate().isNotEmpty;
        if(layers&&title=='视图'){
          data['modes']=[for(final name in ['框选','缩放','平移','复位视野'])
            if(find.text(name).evaluate().isNotEmpty) name];
        }
        await t.sendKeyEvent(LogicalKeyboardKey.escape);
        await settle(5);
        data['returned']=target.hitTestable().evaluate().length==1;
      }
      return result;
    }
    Future<void> capture(String name) async {
      final render=boundary.currentContext!.findRenderObject() as RenderRepaintBoundary;
      await t.runAsync(() async {
        final image=await render.toImage(pixelRatio:1);
        try {
          final bytes=await image.toByteData(format:ui.ImageByteFormat.png);
          out('$name.png').writeAsBytesSync(bytes!.buffer.asUint8List());
        }finally{image.dispose();}
      });
      final labels=<String>[];
      for(final el in find.byWidgetPredicate((w)=>w is Text || w is SelectableText).evaluate()){
        final item=el.widget;
        final value=item is Text ? item.data : (item as SelectableText).data;
        final box=el.renderObject;
        if(value==null||value.isEmpty||box is! RenderBox||!box.attached||!box.hasSize)continue;
        final p=box.localToGlobal(box.size.center(Offset.zero));
        if(!p.isFinite||p.dx<0||p.dy<0||p.dx>t.view.physicalSize.width||p.dy>t.view.physicalSize.height)continue;
        labels.add(p.dx.round().toString()+','+p.dy.round().toString()+' '+value.replaceAll('\n',' '));
      }
      out('$name.txt').writeAsStringSync(labels.join('\n'));
    }
    await t.pumpWidget(RepaintBoundary(key:boundary,child:
      ValueListenableBuilder<bool>(valueListenable:dark,builder:(_,night,__){
        final tok=night?Tok.dark:Tok.light;
        return MaterialApp(debugShowCheckedModeBanner:false,
          locale:DesktopLocale.chinese, supportedLocales:DesktopLocale.supported,
          localizationsDelegates:DesktopLocale.delegates,
          theme:buildTheme(tok,night?Brightness.dark:Brightness.light),
          home:app.HomePage(tok:tok,onSetTheme:(v)=>dark.value=v,service:api));
      })));
    for(final row in rows){
      active++;
      issues.clear();
      final a=row['action'] as List;
      final id=active.toString().padLeft(2,'0')+'-'+row['frame'];
      final watch=Stopwatch()..start();
      record({'start':id,'action':a,'task':row['task']});
      Offset? where;
      final fixture=row['fixture'];
      if(fixture!=null){
        if(!['示例数据/demo.csv','docs/示例工程/JCAMP-三谱块.jdx'].contains(fixture)){
          throw StateError('Unknown teaching fixture');
        }
        api.pick=env['OBS_DIST']!+'/'+fixture;
      }
      try{
        switch(a[0]){
          case 'home': break;
          case 'expertMode':
            final entry=find.byWidgetPredicate((w)=>w is CheckedPopupMenuItem<String> && w.value=='expert');
            where=t.getCenter(entry);await t.tapAt(where);
          case 'scopeInput':
            final field=find.byKey(ValueKey<String>(a[1]));
            await t.ensureVisible(field);
            await settle();
            await t.enterText(field.hitTestable(),a[2]);
          case 'finishScope':
            await t.testTextInput.receiveAction(TextInputAction.done);
          case 'hint':
            final hint=find.byTooltip(a[1]).hitTestable();
            where=t.getCenter(hint.first);
            await t.tap(hint.first);
          case 'button':
            final item=find.widgetWithText(FilledButton,a[1]).hitTestable();
            where=t.getCenter(item.last);await t.tap(item.last);
          case 'key':
            final available=find.byKey(ValueKey<String>(a[1])).hitTestable();
            if(available.evaluate().isEmpty)throw StateError('Unreachable key: '+a[1]);
            where=t.getCenter(available.first);
            await t.tap(available.first);
          case 'contains':
          case 'tap':
            final matches=(a[0]=='contains' ? find.textContaining(a[1] as String)
                : find.text(a[1],findRichText:false)).hitTestable();
            if(matches.evaluate().isEmpty)throw StateError('Unreachable tap: '+a[1]);
            final target=a.length>2 ? matches.at(a[2]) : matches.first;
            where=t.getCenter(target);
            await t.tap(target);
          case 'point':
            where=Offset(a[1].toDouble(),a[2].toDouble());
            await t.tapAt(where);
          case 'drag':
            where=Offset(a[1].toDouble(),a[2].toDouble());
            await t.dragFrom(where,Offset(a[3].toDouble(),a[4].toDouble()));
          case 'input':
            final target=find.byWidgetPredicate((w)=>w is TextField &&
              (w.decoration?.labelText==a[1]||w.decoration?.hintText==a[1])).hitTestable();
            await t.enterText(target.last,a[2]);
          case 'size':
            await resize(Size(a[1].toDouble(),a[2].toDouble()));
          case 'escape':
            await t.sendKeyEvent(LogicalKeyboardKey.escape);
          case 'palette':
            await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
            await t.sendKeyEvent(LogicalKeyboardKey.keyK);
            await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
          default: throw StateError('Unknown action');
        }
        await settle(row['pumps']??(a[0]=='home'?18:7));
        watch.stop();
        await capture(id);
        final need=row['expect'];
        final matched=need==null || find.textContaining(need).evaluate().isNotEmpty;
        record({'frame':id,'elapsed_ms':watch.elapsedMilliseconds,
          if(where!=null)'at':[where.dx.round(),where.dy.round()],
          if(need!=null)'expected':need,'matched':matched,
          if(a[0]=='size')'hittable':[
            for(final name in ['导入数据','制图','拟合选区','科研工作台','绘图工作台','峰表','数据表','数据预览'])
              if(find.text(name).hitTestable().evaluate().isNotEmpty)name],
          if(a[0]=='size'&&a.length==6)'toolbar':await toolbar(a),
          if(a[0]=='size')'commands':[
            for(final command in ['run-preprocess','run-peaks','run-fit','run-spectrum.compare','spectrum-layers','run-spectrum.export','run-spectrum.preview','run-spectrum.archive'])
              if(find.byKey(ValueKey<String>(command)).hitTestable().evaluate().isNotEmpty)command],
          if(issues.isNotEmpty)'issues':issues.toList()});
        if(!matched)throw StateError('Expected text missing: '+need);
        if(api.pick!=null)throw StateError('Expected chooser did not open');
      }catch(e){
        record({'failed':id,'error':e.toString().split('\n').first});
        await capture('failed');
        rethrow;
      }
    }
    await t.pumpWidget(const SizedBox.shrink());
    await settle(10);
    t.view.resetDevicePixelRatio();
    t.view.resetPhysicalSize();
    await t.binding.setSurfaceSize(null);
    out('complete').writeAsStringSync(active.toString());
  },timeout:Timeout.none);
}
"""
