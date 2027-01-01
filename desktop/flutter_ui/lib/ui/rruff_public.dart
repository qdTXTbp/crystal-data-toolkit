import 'dart:convert';

/// Only public database fields and attachment identities are shared with the
/// Flutter desk. Original link targets and page state stay with the website.
String rruffPublicScript({
  required String dataset,
  required String term,
  bool advanced = false,
  String op = 'read',
  int offset = 0,
  int? revision,
  int? index,
  String? name,
}) {
  final args = jsonEncode({
    'dataset': dataset,
    'term': term,
    'op': op,
    'offset': offset,
    'revision': revision,
    'advanced': advanced,
    'index': index,
    'name': name,
  });
  return '((options)=>{' +
      r'''
  const host=location.hostname;
  if (location.protocol!=='https:' || location.port || location.username || location.password ||
      !['rruff.net','www.rruff.net','rruff.info','www.rruff.info'].includes(host))
    return {state:'blocked'};
  const all=(s,base=document)=>Array.from(base.querySelectorAll(s));
  const visible=e=>!!e && e.getClientRects().length>0 && getComputedStyle(e).visibility!=='hidden';
  const clean=(s,len=270)=>String(s||'').replace(/[\x00-\x1f\u007f\u202a-\u202e\u2066-\u2069]/g,' ')
      .replace(/\s+/g,' ').trim().slice(0,len);
  const notice=clean(document.title+' '+(document.body?.innerText||'').slice(0,800),960);
  if (/confirm you are human|verification required|just a moment|are you human|verify (?:that )?you are (?:a )?human|captcha challenge|checking your browser|人机验证|真人验证/i.test(notice)
      ||all('iframe').some(f=>visible(f)&&/captcha|challenges\.cloudflare/.test(f.src)))
    return {state:'verification'};
  if (document.querySelector('input[type=password]') || /\/(?:wp-admin|wp-login|login|logout|account|profile|admin|edit)(?:[/.]|$)/i.test(location.pathname))
    return {state:'blocked'};
  const odr=/^\/odr(?:\/|$)/i.test(location.pathname);
  const allowed={samples:['rruff_sample'],amcsd:['amcsd'],references:['rruff_reference'],cells:['rruff_cellparams'],ima:['ima','ima_list']};
  if (odr && !allowed[options.dataset]?.includes(location.pathname.split('/')[2]))
    return {state:'manual'};
  const sample=/^[RX]\d{6}(?:-\d+)?$/i;
  const samplePart=/(?:^|[^a-z0-9])([RX]\d{6}(?:-\d+)?)(?![a-z0-9-])/i;
  const code=/^\d{7}$/;
  const baseId=s=>s.toUpperCase().split('-')[0];
  const term=String(options.term||'').trim();
  const prefix=sample.test(term) ? baseId(term) : '';
  const exact=prefix && term.includes('-') ? term.toUpperCase() : '';
  const fileName=s=>typeof s==='string'&&s.length>4&&s.length<=240&&
    !/[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]/.test(s)&&
    !/^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])\./i.test(s)&&
    /\.(?:amc|cif|dif|xy|dat|txt|tsv|csv|asc|jdx|dx|xls|xlsx|jpe?g|png|pdf|zip)$/i.test(s);
  const linkData=a=>{
    if (!a || a.isConnected===false || a.closest('form[method=post] input,[aria-disabled=true],.fa-muted') || a.hasAttribute('disabled'))return null;
    if (odr && a.classList.contains('ODRFileDownload')) {
      // ODR public file widgets use rel, not href. Collapsed spectrum panels
      // contain valid files for every wavelength and measurement orientation.
      const n=a.getAttribute('rel')||'';
      if(!/^[1-9]\d{0,12}$/.test(n) || !a.closest('.ODRFileDatafield,.ODRDataField') ||
          a.hasAttribute('href') && !['','#'].includes(a.getAttribute('href'))) return null;
      const name=[a.title?.trim(),a.textContent?.trim()].find(fileName);
      if(!name) return null;
      return {name,kind:'odr',number:n,identity:'file:'+n};
    }
    if (a.protocol!=='https:'||a.origin!==location.origin||a.username||a.password||
        !a.hasAttribute('href') ||a.getAttribute('href').startsWith('#')|| !visible(a))return null;
    let leaf='';
    try{leaf=decodeURIComponent(a.pathname.split('/').at(-1))}catch{return null}
    const img=a.querySelector('img');
    const name=[leaf,a.download,a.title?.trim(),a.innerText?.trim(),img?.alt?.trim(),img?.title?.trim()].find(fileName);
    if(!name)return null;
    const image=a.pathname.match(/^\/odr\/view\/downloadimage\/([1-9]\d{0,12})\/?$/);
    if(!image && !fileName(leaf) && !fileName(a.download) && !/^\/odr\/view\/downloadfile\/\d+/.test(a.pathname))return null;
    return {name,kind:image?'image':'link',number:image?.[1]||'',identity:a.href};
  };
  const slot=Symbol.for('crystal.rruff.public.catalogue');
  const choices=()=>all('a.ODRFileDownload,a[href]');
  const memo=document[slot];
  if (options.op==='choose') {
    if (!memo || memo.version!==options.revision || memo.href!==location.href) return {state:'changed'};
    const entry=memo.files[options.index];
    if(!entry || entry.name!==options.name || !entry.el.isConnected) return {state:'changed'};
    const now=linkData(entry.el);
    if(!now||now.identity!==entry.identity||now.name!==entry.name||
       choices()[entry.position]!==entry.el || (memo.record&&memo.owner&&memo.owner.value.trim().toUpperCase()!==memo.record))
      return {state:'changed'};
    // Let the official handler prepare this one file. The desktop verifies
    // the resulting URI, filename, size and content before accepting it.
    if(now.kind==='odr') entry.el.click();
    else {
      const link=document.createElement('a');
      link.href=entry.el.href;link.download=entry.name;link.rel='noopener';
      document.body.appendChild(link);link.click();link.remove();
    }
    return {state:'requested'};
  }
  if(options.op!=='read')return {state:'blocked'};
  const page=(m)=>{
    const start=options.offset||0;
    if(m.href!==location.href || start<0 || !Number.isInteger(start) || start>m.files.length) return {state:'changed'};
    const files=m.files.slice(start,start+64).map(({name,kind,number},i)=>({index:start+i,name,kind,number}));
    return {state:'ready',revision:m.version,records:start?[]:m.records,moreRecords:m.more,
      files,next:start+files.length<m.files.length?start+files.length:null,
      record:m.record,complete:m.complete,detail:m.detail};
  };
  if(options.offset) return memo&&memo.version===options.revision?page(memo):{state:'changed'};
  const records=[];
  const list=new Map();
  let owner=null,record='',mineral='',formula='',pendingMineral=null;
  const keys=new Map([
    ['mineral name','mineral'],['ideal ima formula','formula'],['rruff id','record'],
    ['sample locality','locality'],['sample description','description'],['sample source','source'],
    ['source sample id','sourceId'],['amcsd code','amcsd'],['amcsd id','amcsd'],
    ['crystal system','system'],['space group','spaceGroup'],['space group symbol','spaceGroup'],
    ['chemical formula','formula'],['title','title'],['year','year'],['journal','journal'],
    ['doi','doi'],['publication year','year'],['database code','amcsd'],
  ]);
  const fields=all('label.ODRFieldLabel');
  const byId=new Map();
  for(const label of fields) {
    const key=keys.get(clean(label.textContent).replace(/:$/,'').toLowerCase());
    if(!key)continue;
    const w=label.parentElement?.querySelector('.ODRFieldWrapper');
    if(!w)continue;
    const m=/^Input_(\d+)_(\d+)$/.exec(w.id);
    if(!m)continue;
    const control=w.querySelector('input:not([type=hidden]),textarea,select');
    if(control&&(!/^(?:ShortVarchar|MediumVarchar|LongVarchar|LongText|Integer|Decimal)Form_\d+_\d+$/.test(control.id) ||
       !control.id.endsWith('_'+m[1]+'_'+m[2])||/password|email|file|hidden/.test(control.type))) continue;
    const field=control?.value||w.querySelector('.ODRRenderPluginField')?.textContent||w.textContent;
    const value=clean(field,key==='description'?440:200);
    if(!value)continue;
    if(!byId.has(m[1]))byId.set(m[1],{});
    const group=byId.get(m[1]);
    if(!group[key])group[key]=value;
    if(key==='mineral') {mineral=value;formula='';pendingMineral=m[1];}
    if(key==='formula'&&pendingMineral===m[1])formula=value;
    if(key==='record'&&sample.test(value)) {
      const id=value.toUpperCase();
      if(!list.has(id)){
        // The mineral (linked datum) and sample have different ODR ids.
        // Only the preceding mineral block belongs to this record.
        if(pendingMineral){group.mineral=mineral;group.formula=formula;}
        group.record=id; list.set(id,group);
        if(!owner && (!prefix||prefix===baseId(id))) {owner=control;record=id;}
      }
      pendingMineral=null;
    }
  }
  if(options.dataset==='samples') {
    for(const [id,item] of list)if(!prefix||prefix===baseId(id))records.push(item);
    if(prefix && list.size && !records.length)return {state:'mismatch'};
  }else{
    for(const item of byId.values()) {
      if(options.dataset==='amcsd' && item.amcsd && /^\d{1,7}$/.test(item.amcsd)){
        item.amcsd=item.amcsd.padStart(7,'0');
        if(!code.test(term)||item.amcsd===term)records.push(item);
      }else if(options.dataset==='references'&&item.title)records.push(item);
      else if(options.dataset==='cells'&&item.spaceGroup)records.push(item);
    }
  }
  const files=[], seen=new Set();
  const multi=options.dataset==='samples'&&list.size>1;
  if(!multi){
    const links=choices();
    for(let i=0;i<links.length;++i){
      const el=links[i],data=linkData(el);
      if(!data||seen.has(data.identity))continue;
      const id=samplePart.exec(data.name)?.[1]?.toUpperCase()||'';
      if(options.dataset==='samples'){
        if((record||prefix) && id && baseId(id)!==baseId(record||prefix))continue;
        if(!record && (!id||!prefix))continue;
        if(exact&&id!==exact)continue;
        // Linked article attachments are separate publications, not the sample.
        if(!id && !/\.(?:jpe?g|png)$/i.test(data.name))continue;
      }else if(options.dataset==='amcsd' && code.test(term)){
        const v=data.name.match(/(?:^|[^a-z0-9]|amcsd)(\d{7})(?![a-z0-9])/i)?.[1];
        if((v && v!==term)||(!v&&!records.length))continue;
      }else if(options.dataset==='packs'&&!/\.zip$/i.test(data.name))continue;
      seen.add(data.identity);
      files.push({...data,position:i,el});
    }
  }
  const empty=all('[role=status],.no-results,.no-records,.dataTables_empty,.dt-empty,main p,main td')
    .some(e=>visible(e)&&/^(?:no (?:matching )?(?:records?|results?|samples?|minerals?)(?: (?:were )?found)?|0 (?:records?|results?|matches))\s*[.!]?$/i.test(clean(e.textContent)));
  if(!records.length&&!files.length) return {state:empty?'empty':'waiting'};
  if(options.dataset==='samples' && !prefix && records.length && !options.advanced && term &&
     !records.some(e=>(e.mineral||'').toLowerCase()===term.toLowerCase()))return {state:'mismatch'};
  const detail=!!(options.dataset==='samples' && !multi && (prefix || files.length) && records.length===1);
  const publicRows=records.slice(0,64).map(r=>{
    const shown={};
    const attrs=options.dataset==='samples'?['record','mineral','formula','locality','description','source','sourceId']:
      ['record','mineral','formula','title','year','journal','doi','amcsd','system','spaceGroup'];
    for(const k of attrs)if(r[k])shown[k]=r[k];
    return shown;
  });
  const pending=all('.ODRLoading,.ODRAjaxLoading,[aria-busy="true"]').some(visible);
  const stash={version:Math.max(Date.now()%1000000000,(memo?.version||0)+1),href:location.href,
    records:publicRows,more:records.length>publicRows.length,owner,record:multi?'':record,
    files,detail,complete:!pending&&(!detail||files.length>0||empty)};
  document[slot]=stash;
  return page(stash);
}''' +
      ')($args)';
}
