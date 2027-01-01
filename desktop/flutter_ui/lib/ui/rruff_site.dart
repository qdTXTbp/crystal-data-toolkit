import 'dart:convert';

/// Only published form fields and download anchors on the current public page.
/// No cookies, web messages, authentication input, arbitrary URLs or disk paths.
String rruffPageScript({
  required String dataset,
  required String term,
  bool advanced = false,
  String operation = 'inspect',
  int index = -1,
  String filename = '',
  int offset = 0,
  int? revision,
}) {
  final options = jsonEncode({
    'dataset': dataset,
    'term': term,
    'advanced': advanced,
    'op': operation,
    'index': index,
    'filename': filename,
    'offset': offset,
    'revision': revision,
  });
  return '((options)=>{' +
      r'''
    if (location.protocol !== 'https:' || location.port || location.username || location.password ||
        !['www.rruff.net','rruff.net','rruff.info','www.rruff.info'].includes(location.hostname))
      return {blocked:true};
    if (/confirm you are human|verification required|just a moment|are you human|verify you are (?:a )?human|captcha challenge/i.test(document.title + ' ' + (document.body?.innerText ?? '').slice(0,640)))
      return {verification:true};
    const visible = el => !!el && el.getClientRects().length>0 &&
       getComputedStyle(el).visibility !== 'hidden';
    if (document.querySelector('input[type=password]') ||
        Array.from(document.querySelectorAll('iframe')).some(el=>
         visible(el) && /captcha|challenges\.cloudflare/.test(el.src))) return {verification:true};
    const relativeFile = u => {
      try {
        const url=new URL(u,location.href);
        if (url.origin!==location.origin || url.username || url.password) return '';
        return decodeURIComponent(url.pathname.split('/').at(-1));
      } catch {return ''}
    };
    const supported = s => /\.(?:amc|cif|dif|xy|dat|txt|tsv|csv|asc|jdx|dx|xls|xlsx|jpe?g|png|pdf|zip)$/i.test(s);
    const leaf = s => typeof s==='string' && !/[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]/.test(s) && s.length<=240 && supported(s);
    const links = document.querySelectorAll('a[href]');
    const files = [];
    const listing=options.op==='files', collecting=options.op==='collect';
    const slot=Symbol.for('crystal.rruff.selection');
    // Keep the live attachment target in its own page. Flutter only receives
    // an ordinal and public descriptors. The same filename can be reused for
    // several directions, and scripts may reorder the DOM during a popup.
    if (listing && !options.offset) {
      document[slot]={seen:new Set(), choices:new Map(), revision:(document[slot]?.revision||0)+1};
    }
    const memo=document[slot];
    if ((collecting || listing && options.offset) &&
        (!memo || options.revision!==memo.revision)) return {changed:true};
    const seen=listing ? memo.seen : new Set();
    let next=null;
    const start=collecting ? Math.max(0,options.index) : options.offset || 0;
    for(let i=start;i<links.length && (!collecting || i===start);i++){
      const a=links[i];
      if (!visible(a) || a.origin!==location.origin || a.protocol!=='https:' ||
          a.username || a.password || a.getAttribute('href').startsWith('#')) continue;
      const name = [relativeFile(a.href),a.download,(a.innerText??'').trim()].find(leaf);
      const identity = name && name+'\n'+a.href;
      if (name && !seen.has(identity)) {
        seen.add(identity);
        const variant=[...new URL(a.href).searchParams].filter(([k,v])=>
          /^(id|file|file_id|record|record_id|version|kind|stage|type|processing|direction|wavelength|format|variant)$/i.test(k) &&
          /^[A-Za-z0-9_.-]{1,96}$/.test(v)).map(([k,v])=>k+'='+v).join(' · ').slice(0,240);
        files.push({index:i,name,variant});
        if (listing) memo.choices.set(i,identity);
        if (files.length>=64) {
          if (i+1<links.length) next=i+1;
          break;
        }
      }
    }
    const current = relativeFile(location.href);
    const inline = !/html/i.test(document.contentType) && leaf(current);
    if(inline && !options.offset) {
      files.unshift({index:-2,name:current});
      if (listing) memo.choices.set(-2,current+'\n'+location.href);
    }
    if (collecting) {
      const chosen=files.find(f=>f.index===options.index && f.name===options.filename);
      if (!chosen) return {changed:true};
      const href=chosen.index===-2 ? location.href : links[chosen.index].href;
      if (memo.choices.get(chosen.index)!==chosen.name+'\n'+href) return {changed:true};
      const a=document.createElement('a');
      a.href=href;
      a.download=chosen.name;
      a.rel='noopener';document.body.appendChild(a);a.click();a.remove();
      return {requested:true};
    }
    const empty = files.length===0 && Array.from(document.querySelectorAll(
        '[role=status],.no-results,.no-records,.dataTables_empty,.dt-empty,main p,main td'))
        .some(el=>visible(el) && /^(?:no (?:matching )?(?:records?|results?|samples?|minerals?)(?: (?:were )?found)?|0 (?:records?|results?|matches))\s*[.!]?$/i.test((el.innerText??'').trim()));
    if (options.op==='fill' && options.term && !empty) {
      const id=/^[RX]\d{6}(?:-\d+)?$/i.test(options.term);
      const code=/^\d{7}$/.test(options.term);
      const expected=code ? /^(?:amcsd(?: (?:code|id|number|#|database code))?|database code amcsd)$/i :
          id ? /^rruff ?(?:id|number|#)$/i : /^(?:mineral (?:ascii )?name|name of mineral|mineral)$/i;
      const labels = el => [
       ...Array.from(el.labels||[]).map(l=>l.innerText),
       el.getAttribute('aria-label'),el.getAttribute('placeholder'),
       el.previousElementSibling?.innerText, el.parentElement?.previousElementSibling?.innerText,
       el.closest('tr')?.querySelector('th,td')?.innerText,
       el.closest('label')?.innerText, el.parentElement?.querySelector('label')?.innerText
      ].filter(Boolean).map(t=>t.trim().replace(/[:：]\s*$/,'').replace(/[_\s]+/g,' ').trim());
      const fields=Array.from(document.querySelectorAll(
        'input[type=search],input[type=text],input:not([type])')).filter(
       el=>visible(el) && !el.readOnly && !el.disabled && !el.value &&
         !/password|username|one-time-code|email/i.test(el.autocomplete||'') &&
         (!el.form || new URL(el.form.action || location.href,location.href).origin===location.origin));
      const exact=fields.filter(el=>labels(el).some(l=>expected.test(l)));
      const inputs=exact.length || code || id ? exact :
        fields.filter(el=>labels(el).some(l=>/^search$/i.test(l)));
      if (inputs.length===1) {
        const input=inputs[0];
        input.value=options.term;
        for (const ev of ['input','change']) input.dispatchEvent(new Event(ev,{bubbles:true}));
        input.focus();
        const controls=Array.from((input.form||document).querySelectorAll(
         'button,input[type=submit],input[type=button]')).filter(el=>
            visible(el) && !el.disabled && el.form===input.form &&
            (!el.hasAttribute('formaction') || new URL(el.formAction,location.href).origin===location.origin) &&
            /^search$/i.test((el.value||el.innerText||'').trim()));
        if (!options.advanced && exact.length===1 && controls.length===1 &&
            input.value===options.term && options.dataset!=='ima') {
          controls[0].click(); return {submitted:true};
        }
        return {filled:true};
      }
      return {manual:true};
    }
    return {files,inline,empty,next,revision:memo?.revision};
  }''' +
      ')($options)';
}
