"""Run the local human-trial sheet in an isolated headless Edge profile.

Uses the installed browser and synthetic observations only. No background
downloads or network data are needed. Not part of the human study.
"""
from pathlib import Path
import os
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "flutter_ui" / "build"
PAGE = ROOT / "docs" / "试用记录-v5.2.0.html"
CHECK = r"""
<script>
(async () => {
  let n=0;
  const verify=(value,message)=>{if(!value)throw Error(message);n++};
  const invalid=(change)=>{
    const other=structuredClone(data);
    change(other);
    let refused=false;
    try{inspect(other)}catch{refused=true}
    verify(refused,'invalid import '+n);
  };
  const done=(version,clicks,seconds,overrides={})=>({
    task:0,version,clicks,seconds,outcome:'done',first:'yes',graph:null,
    back:0,wrongMenu:0,wrongData:0,helped:0,rating:null,critical:'none',firstExport:null,
    ...overrides
  });
  try{
    verify(document.documentElement.scrollWidth<=innerWidth,'content overflow '+innerWidth);
    verify(document.querySelector('form :invalid')!==null,'initial required fields');
    verify(by('taskNav').childElementCount===8&&by('metrics').rows.length===10,'table structure');
    verify(!by('metrics').rows[1].cells[2].textContent.includes('%'),'empty first score');
    by('start').click();verify(by('record').disabled,'timing cannot be recorded');
    by('mark').click();by('stop').click();
    verify(Number(by('graph').value)>0&&Number(by('seconds').value)>=Number(by('graph').value),'lap and total');
    by('outcome').value='done';by('first').value='yes';by('seconds').value='100';
    by('clicks').value='9';by('clicks').nextElementSibling.click();
    verify(by('clicks').value==='10','counter');
    by('record').click();
    verify(person().attempts.length===1&&current().clicks===10,'first save');
    by('next').click();verify(task===0&&ver===1,'next version');
    by('seconds').value='80';by('graph').value='81';by('outcome').value='done';
    by('first').value='yes';by('clicks').value='7';by('record').click();
    verify(!current()&&by('notice').className==='bad','invalid lap');
    by('graph').value='';by('record').click();
    verify(pairsFor(data.people).n===1,'paired');
    verify(by('metrics').rows[2].cells[3].textContent==='30.0%','click gain');
    verify(by('metrics').rows[3].cells[3].textContent==='20.0%','time gain');
    by('add').click();
    verify(person().role==='experienced'&&ver===1&&user===1,'counterbalance');
    person().attempts.push(done(versions[0],2,10),done(versions[1],3,60,{outcome:'stopped',first:'no',critical:'units',helped:1}));
    person().attempts.push(done(versions[1],4,80,{task:7,firstExport:'no'}));
    inspect(data);draw();
    verify(by('metrics').rows[1].cells[2].textContent==='66.7%','attempts');
    verify(by('metrics').rows[8].cells[2].textContent==='0.0%','first export denominator');
    verify(pairsFor(data.people).n===1&&!by('alert').hidden,'stop excluded from pair retained for risk');
    verify(rate(0,0)===null&&rate(null,100)===null,'missing denominator');
    const imported=inspect(JSON.parse(JSON.stringify(data)));
    verify(csvText(imported).trim().split('\n').length===6,'csv export');
    verify(pairsFor(imported.people,0).clicks.join(',')==='10,7','filter user and task');
    invalid(d=>d.people[0].attempts.push(d.people[0].attempts[0]));
    invalid(d=>d.people[0].attempts[0].clicks=-1);
    invalid(d=>d.people[0].attempts[0].seconds=NaN);
    invalid(d=>d.people[0].attempts[0].helped=0.1);
    invalid(d=>d.people[0].attempts[0].critical='source');
    invalid(d=>d.people[0].attempts[0].firstExport='yes');
    invalid(d=>d.people[0].attempts[0].task=8);
    invalid(d=>d.people[0].attempts[0].other='invalid');
    invalid(d=>d.people[1].attempts[2].firstExport='absent');
    invalid(d=>d.schema='another');
    invalid(d=>d.people[1].role='constructor');
    window.showSaveFilePicker=async()=>{throw new DOMException('cancel','AbortError')};
    await send(true);verify(changed&&by('notice').textContent.includes('已取消'),'cancel');
    let saved=null;
    window.showSaveFilePicker=async()=>({createWritable:async()=>({
      write:async text=>{saved=text},close:async()=>{},abort:async()=>{}
    })});
    await send(true);verify(!changed&&inspect(JSON.parse(saved)).people.length===2,'manual save');
    window.confirm=()=>true;
    const blob=new File([saved],'audit.json',{type:'application/json'});
    data.people.pop();user=0;draw();
    await by('intake').onchange({target:{files:[blob]}});
    verify(data.people.length===2&&pairsFor(data.people).n===1,'restore');
    await by('intake').onchange({target:{files:[new File(['{'],'bad.json')]}});
    verify(data.people.length===2&&by('notice').className==='bad','malformed file');
    verify(document.documentElement.scrollWidth<=innerWidth,'filled width '+innerWidth);
    verify(!document.querySelector('a[href^=http]')&&!performance.getEntriesByType('resource').some(x=>x.name.startsWith('http')),'offline');
    document.body.dataset.verified='PASS-'+n;
  }catch(err){document.body.dataset.verified='FAIL-'+String(err)}
})();
</script>
"""


def run():
    if Path.cwd().resolve() != ROOT or not PAGE.is_file():
        raise RuntimeError("Run from desktop")
    edge = next((Path(os.environ.get(p, "")) / "Microsoft/Edge/Application/msedge.exe"
                 for p in ("ProgramFiles(x86)", "ProgramFiles")
                 if (Path(os.environ.get(p, "")) / "Microsoft/Edge/Application/msedge.exe").is_file()), None)
    if not edge:
        raise RuntimeError("Installed Edge is required for this optional UI check")
    BUILD.mkdir(parents=True, exist_ok=True)
    page = PAGE.read_text(encoding="utf8")
    assert page.count("</body>") == 1 and "default-src 'none'" in page
    with tempfile.TemporaryDirectory(prefix="trial-sheet-", dir=BUILD) as tmp:
        stage = Path(tmp)
        test = stage / "check.html"
        test.write_text(page.replace("</body>", CHECK + "</body>"), encoding="utf8")
        for width, height in ((1366, 768), (683, 384), (360, 800)):
            args = [str(edge), "--headless", "--disable-background-networking", "--disable-component-update",
                    "--disable-sync", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                    f"--user-data-dir={stage / str(width)}", "--hide-scrollbars", f"--window-size={width},{height}",
                    "--virtual-time-budget=3000", "--dump-dom", test.as_uri()]
            result = subprocess.run(args, cwd=stage, capture_output=True, timeout=45, check=True)
            dom = result.stdout.decode("utf-8", "replace")
            message = dom.split('<body data-verified="')[-1].split('"', 1)[0][:150]
            if not message.startswith("PASS-"):
                raise AssertionError(f"{width}x{height}: {message}")
            print(f"{width}x{height}", message, flush=True)
        # Windows releases the isolated browser profile shortly after process exit.
        time.sleep(0.5)


if __name__ == "__main__":
    run()
