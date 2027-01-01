"""Exercise the same WebView page adapter against synthetic ODR-like elements."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'This page-adapter test requires Node.js')
class PublicPage(unittest.TestCase):
    def test_snapshot_and_single_use_selection_conditions(self):
        source=(Path(__file__).resolve().parents[1]/'flutter_ui/lib/ui/rruff_public.dart').read_text('utf8')
        script=source.split("r'''",1)[1].split("}'''",1)[0]
        program=r"""
const assert=require('node:assert/strict');
const probe=(options)=>{SCRIPT};
let fields=[],links=[],credential=false,clicks=[];
const location=new URL('https://www.rruff.net/odr/rruff_sample/test');
const document={
  title:'Sample',body:{innerText:''},
  querySelector(s){return s==='input[type=password]'&&credential?{}:null;},
  querySelectorAll(s){
    if(s==='label.ODRFieldLabel')return fields;
    if(s==='a.ODRFileDownload,a[href]')return links;
    return [];
  }
};
function label(text,id,field,value){
  const w={id:'Input_'+id+'_'+field,querySelector:s=>s.includes('input')?
      {id:'ShortVarcharForm_'+id+'_'+field,value,type:'text'}:null};
  return {textContent:text,parentElement:{querySelector:s=>w}};
}
function file(n,title){
  return {isConnected:true,title,n,hasAttribute:()=>false,getAttribute(k){return k=='rel'?String(this.n):null},
    classList:{contains:x=>x==='ODRFileDownload'},closest:s=>s.startsWith('.ODRFile')?{}:null,
    click(){clicks.push(this.n)}};
}
const target={dataset:'samples',op:'read',term:'Cordierite',offset:0};
const name='Cordierite__R040081-3__Raman__514__45-000__ccw__Raman_Data_Processed__SYN.txt';
const a=file(11,name),b=file(12,name);
links=[a,b,file(12,name),file(13,name.replace('-3','-30')),file(17,name.replace('081','082'))];
fields=[label('Mineral Name',1,10,'Cordierite'),label('Ideal IMA Formula',1,11,'synthetic'),
        label('RRUFF ID',5,12,'R040081'),label('Contact',5,17,'ignored')];
credential=true;
assert.equal(probe(target).state,'blocked');
credential=false;
document.title='Checking your browser';
assert.equal(probe(target).state,'verification');
document.title='Sample';
location.hostname='example.org';
assert.equal(probe(target).state,'blocked');
location.hostname='www.rruff.net';
assert.equal(probe({...target,term:'R040082'}).state,'mismatch');
const page=probe(target);
assert.equal(page.state,'ready');
assert.equal(page.detail,true);
assert.deepEqual(page.records,[{record:'R040081',mineral:'Cordierite',formula:'synthetic'}]);
assert.deepEqual(page.files.map(v=>v.number),['11','12','13']);
assert.equal(JSON.stringify(page).includes('https://'),false);
const choice={...target,op:'choose',revision:page.revision,index:1,name};
assert.equal(probe(choice).state,'requested');
assert.deepEqual(clicks,[12]);
b.n=99;
assert.equal(probe(choice).state,'changed');
b.n=12;links.reverse();
assert.equal(probe(choice).state,'changed');
links.reverse();
assert.equal(probe({...target,term:'R040081-3'}).files.length,2);
assert.equal(probe(choice).state,'changed');
assert.deepEqual(clicks,[12]);
links=Array.from({length:97},(_,i)=>file(i+1,name));
const bulk=probe(target);
assert.equal(bulk.next,64);
assert.equal(probe({...target,offset:64,revision:bulk.revision}).files.length,33);
assert.equal(probe({...target,offset:64,revision:bulk.revision+1}).state,'changed');
fields.push(label('Mineral Name',6,10,'Cordierite'),label('RRUFF ID',7,12,'R040082'));
const list=probe(target);
assert.equal(list.detail,false);
assert.equal(list.records.length,2);
assert.equal(list.files.length,0);
console.log(JSON.stringify({ok:true}));
"""
        result=subprocess.run([shutil.which('node'),'-'],input=program.replace('SCRIPT',script,1),
            text=True,encoding='utf-8',capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr[:1400])
        self.assertEqual(json.loads(result.stdout),{'ok':True})
