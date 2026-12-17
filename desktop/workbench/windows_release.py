"""Read a single HTTPS response with the Windows inbox curl and OS trust store."""
from contextlib import contextmanager, nullcontext
from http.client import parse_headers
from pathlib import Path
import os
import subprocess
from urllib.error import HTTPError
from urllib.parse import urljoin


def executable():
    return Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"/"curl.exe"


class Stream:
    def __init__(self,process,metadata=False):
        self.process=process
        self.metadata=metadata

    def read(self,n):
        # A package can be large and slow. Report progress on every available chunk.
        stdout=self.process.stdout
        block=stdout.read(n) if self.metadata else stdout.read1(n)
        if (not block or self.metadata and len(block)<n) and self.process.wait(timeout=5):
            raise OSError("HTTPS transfer interrupted")
        return block


@contextmanager
def response(url,check_redirect,limit,metadata,track=None):
    # No automatic redirects, shell, credentials or user curl configuration.
    for _ in range(4):
        if not url.isascii() or any(c in url for c in '"\\') or any(ord(c)<=32 for c in url):
            raise ValueError("发布地址异常。")
        args=[str(executable()),"-q","--globoff","--silent","--include","--suppress-connect-headers",
              "--proto","=https","--connect-timeout","10","--max-time","18" if metadata else "1800",
              "--speed-limit","128","--speed-time","20","--max-filesize",str(limit),
              "--user-agent","CrystalDataToolkit-Desktop","--config","-"]
        with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc, \
                (track(proc) if track else nullcontext()):
            try:
                # Keep temporary CDN URLs out of command lines and diagnostic logs.
                proc.stdin.write(('url = "'+url+'"\n').encode("ascii"))
                proc.stdin.close()
                line=proc.stdout.readline(4096).split()
                if len(line)<2 or not line[0].startswith(b"HTTP/") or not line[1].isdigit():
                    raise OSError("HTTPS connection failed")
                code=int(line[1])
                headers=parse_headers(proc.stdout)
                if code in (301,302,303,307,308):
                    dest=urljoin(url,headers.get("Location",""))
                    check_redirect(url,dest)
                    url=dest
                    continue
                if code!=200:
                    raise HTTPError(url,code,"Unexpected response",headers,None)
                yield Stream(proc,metadata)
                return
            finally:
                if proc.poll() is None:
                    proc.kill()
    raise ValueError("发布服务重定向次数过多。")
