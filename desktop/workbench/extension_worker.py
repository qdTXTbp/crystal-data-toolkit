"""Single-request worker. No command shell, WASI context, callback imports or project access."""
import base64
import bisect
import csv
import io
import json
import math
from pathlib import Path
import struct
import sys

from .extension_contract import MAX_POINTS, ensure, validate, formula
from .formula_engine import _formula


def wasm(blob,points):
    if not getattr(sys,"frozen",False):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/".extension-runtime"))
    try:
        import wasmtime as w
    except (ImportError,OSError):
        raise ValueError("未安装可选的 WebAssembly 运行库。") from None
    config=w.Config()
    config.consume_fuel=True
    config.wasm_threads=False
    config.wasm_memory64=False
    config.wasm_multi_memory=False
    config.parallel_compilation=False
    config.max_wasm_stack=256*1024
    engine=w.Engine(config)
    module=w.Module(engine,base64.b64decode(blob,validate=True))
    ensure(not module.imports,"扩展模块不能导入外部接口。")
    exports={e.name:e.type for e in module.exports}
    fn=exports.get("transform")
    ensure(isinstance(exports.get("memory"),w.MemoryType) and isinstance(fn,w.FuncType)
           and [str(t) for t in fn.params]==["i32"] and not fn.results,
           "扩展需导出 memory 和 transform(i32)。")
    store=w.Store(engine)
    store.set_limits(memory_size=8*1024*1024,table_elements=4096,instances=1,tables=1,memories=1)
    store.set_fuel(30000000)
    instance=w.Instance(store,module,[])
    memory=instance.exports(store)["memory"]
    n=len(points)
    size=16*n
    if memory.data_len(store)<size:
        memory.grow(store,(size-memory.data_len(store)+65535)//65536)
    buf=bytearray(size)
    for i,(x,y) in enumerate(points):
        struct.pack_into("<dd",buf,16*i,x,y)
    memory.write(store,buf,0)
    instance.exports(store)["transform"](store,n)
    return [y for _,y in struct.iter_unpack("<dd",memory.read(store,0,size))]


def instrument(c,raw):
    sep=c["separator"]
    lines=raw.splitlines()[c["skip"]:]
    rows=(line.split() for line in lines) if sep=="space" else csv.reader(lines,delimiter=sep,strict=True)
    result=[]
    for i,row in enumerate(rows,c["skip"]+1):
        if not row or (len(row)==1 and not row[0].strip()):
            continue
        try:
            pair=[]
            for k in ("x","y"):
                text=row[c[k]-1].strip()
                if c["decimal"]==",":
                    if "." in text:
                        raise ValueError()
                    text=text.replace(",",".")
                v=float(text)
                if not math.isfinite(v):
                    raise ValueError()
                pair.append(v)
        except (ValueError,IndexError):
            raise ValueError(f"仪器表第 {i} 条记录缺列或含无效数值。") from None
        result.append(pair)
        ensure(len(result)<=MAX_POINTS,"仪器表超出单曲线点数限制。")
    return result


def compare(c,points):
    maxima=[i for i in range(1,len(points)-1)
            if points[i-1][1]<points[i][1]>points[i+1][1]]
    coords=[points[i][0] for i in maxima]
    tol=c["tolerance"]
    rows=[]
    for pos,title in c["lines"]:
        lo=bisect.bisect_left(coords,pos-tol)
        hi=bisect.bisect_right(coords,pos+tol)
        x=coords[lo] if hi-lo==1 else None
        rows.append(dict(标记=title,参考位置=pos,候选数=hi-lo,候选位置=x,偏差=x-pos if x is not None else None,
                         状态="窗口未覆盖" if pos-tol<points[0][0] or pos+tol>points[-1][0] else
                         "无候选" if hi==lo else "多峰待核" if hi-lo>1 else "单个候选"))
        if rows[-1]["状态"]=="窗口未覆盖":
            rows[-1].update(候选位置=None,偏差=None)
    return rows


def execute(body):
    spec=validate(body["spec"])
    kind,c=spec["kind"],spec["config"]
    points=body["data"]
    if kind=="parser":
        return instrument(c,points)
    if kind=="algorithm":
        if "wasm" in c:
            return wasm(c["wasm"],points)
        return [float(y) for y in _formula(points,formula(c["expression"]),False,2)]
    if kind=="reference":
        return compare(c,points)
    if kind=="chart":
        return c["style"]
    fmt=c["format"]
    if fmt=="jsonl":
        return "".join(json.dumps(dict(x=x,y=y),allow_nan=False)+"\n" for x,y in points)
    stream=io.StringIO(newline="")
    writer=csv.writer(stream,delimiter={"csv":",","tsv":"\t","xy":" "}[fmt],lineterminator="\n")
    if fmt!="xy":
        writer.writerow(("x","y"))
    writer.writerows(points)
    return stream.getvalue()


def main():
    try:
        body=json.loads(sys.stdin.buffer.read(32*1024*1024))
        raw=json.dumps(dict(value=execute(body)),ensure_ascii=False,allow_nan=False).encode()
    except ValueError as exc:
        raw=json.dumps(dict(error=str(exc)[:180])).encode()
    except Exception:
        raw=json.dumps(dict(error="扩展执行失败，请检查模块、计算资源限制及输入格式。")).encode()
    sys.stdout.buffer.write(raw)
    return 0
