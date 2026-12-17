"""Strict, path-free extension protocol. This module uses only the standard library."""
import ast
import base64
import hashlib
import json
import math
import re
import unicodedata

from .formula_engine import FUNCTIONS, OPS, STATS

KINDS={"parser":"仪器解析","algorithm":"数值算法","chart":"制图","reference":"参考库","export":"格式导出"}
PERMISSIONS={"parser":"table.read","algorithm":"series.read","chart":"series.read",
             "reference":"series.read","export":"series.read"}
AXES=("raman","uvvis","ir","xrd")
CHARTS=("step","scatter","area","sticks")
FORMATS=("tsv","jsonl","csv","xy")
MAX_BYTES=256*1024
MAX_POINTS=150000


def ensure(ok,message="扩展清单的字段或数值不符合规范。"):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj=dict(pairs)
    ensure(len(obj)==len(pairs),"扩展清单中出现重名字段。")
    return obj


def decode(raw):
    ensure(isinstance(raw,str) and 0<len(raw)<=MAX_BYTES,"请提供不超过 256 KiB 的 JSON 清单。")
    try:
        ensure(len(raw.encode("utf-8"))<=MAX_BYTES)
        return json.loads(raw,object_pairs_hook=unique)
    except (json.JSONDecodeError,RecursionError,UnicodeError):
        raise ValueError("请核对 UTF-8 清单的 JSON 格式。") from None


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def checksum(spec):
    return hashlib.sha256(encode(spec).encode()).hexdigest()


def label(value,limit=56):
    ensure(isinstance(value,str) and 0<len(value)<=limit and value==value.strip()
           and value[0] not in "=+-@" and all(not unicodedata.category(c).startswith("C") for c in value),
           "名称或文献来源无效，请检查长度、首字符及不可见字符。")


def formula(text):
    ensure(isinstance(text,str) and 0<len(text)<=180 and text.isascii()
           and re.fullmatch(r"[a-z0-9.(), +*/-]+",text),"仅支持 x、y 与已登记的数值函数。")
    try:
        tree=ast.parse(text.strip(),mode="eval")
    except (SyntaxError,ValueError,RecursionError):
        raise ValueError("请核对扩展公式。") from None
    ensure(sum(1 for _ in ast.walk(tree))<=80,"扩展公式过于复杂。")
    def check(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float) and math.isfinite(n.value):
            return
        if isinstance(n,ast.Name) and n.id in ("x","y"):
            return
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            check(n.left)
            check(n.right)
            return
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            return check(n.operand)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and len(n.args)==1 and not n.keywords:
            arg=n.args[0]
            if n.func.id in FUNCTIONS or (n.func.id in STATS and isinstance(arg,ast.Name)):
                return check(arg)
        raise ValueError("扩展公式只接受 x、y、四则运算和指定的单参数函数。")
    check(tree.body)
    return re.sub(r"\b[xy]\b",lambda m:"C1" if m[0]=="x" else "C2",text)


def validate(s):
    ensure(isinstance(s,dict) and set(s)=={"schema","id","version","name","kind","permissions","config"})
    ensure(type(s["schema"]) is int and s["schema"]==1,"仅支持扩展协议 1。")
    identifier=s["id"]
    ensure(isinstance(identifier,str) and len(identifier)<=48 and
           re.fullmatch(r"[a-z][a-z0-9]*(?:[.][a-z][a-z0-9]*)+",identifier),"扩展 ID 应为小写点分名称。")
    ensure(isinstance(s["version"],str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,2})(?:[.](?:0|[1-9][0-9]{0,2})){2}",s["version"]),
           "扩展版本应为三段整数，每段为 0–999。")
    label(s["name"])
    kind,c=s["kind"],s["config"]
    ensure(isinstance(kind,str) and kind in KINDS and isinstance(c,dict))
    ensure(s["permissions"]==[PERMISSIONS[kind]],"权限不匹配。只允许读取选定的表格或单通道曲线。")
    if kind=="parser":
        ensure(set(c)=={"skip","separator","decimal","x","y","axis"} and c["axis"] in AXES)
        ensure(c["separator"] in (",",";","\t","space","|") and c["decimal"] in (",",".")
               and c["separator"]!=c["decimal"],"请分开设置分隔符和小数点。")
        ensure(type(c["skip"]) is int and 0<=c["skip"]<=10000 and c["x"]!=c["y"]
               and all(type(c[k]) is int and 1<=c[k]<=128 for k in ("x","y")))
    else:
        ensure("axis" not in c or c["axis"] in AXES)
        keys=c.keys()-{"axis"}
        if kind=="algorithm":
            if keys=={"wasm"}:
                ensure(isinstance(c["wasm"],str))
                try:
                    binary=base64.b64decode(c["wasm"],validate=True)
                except ValueError:
                    raise ValueError("请使用标准 Base64 格式。") from None
                ensure(binary.startswith(b"\x00asm\x01\x00\x00\x00") and len(binary)<=65536,
                       "请提供不超过 64 KiB 的 WebAssembly 1 核心模块。")
            else:
                ensure(keys=={"expression"})
                formula(c["expression"])
        elif kind=="chart":
            ensure(keys=={"style"} and c["style"] in CHARTS)
        elif kind=="export":
            ensure(keys=={"format"} and c["format"] in FORMATS)
        else:
            ensure(keys=={"source","lines","tolerance"} and "axis" in c)
            label(c["source"],180)
            ensure(type(c["tolerance"]) in (int,float) and 0<c["tolerance"]<=1000)
            ensure(isinstance(c["lines"],list) and 1<=len(c["lines"])<=500)
            for row in c["lines"]:
                ensure(isinstance(row,list) and len(row)==2 and type(row[0]) in (int,float) and abs(row[0])<=1e9)
                label(row[1])
    return s


def example(key,title,kind,**config):
    return validate(dict(schema=1,id="demo."+key,name=title,kind=kind,permissions=[PERMISSIONS[kind]],
                         version="1.0.0",config=config))


EXAMPLES=[
    example("instrument","拉曼仪器表 · 跳过首行，读取分号分隔的两列","parser",
            axis="raman",skip=1,separator=";",decimal=".",x=1,y=2),
    example("relative","相对强度 · 按最大值归一","algorithm",expression="y / max(y)"),
    example("steps","蓝色阶梯谱","chart",style="step"),
    example("check","教学双峰 · 合成拉曼参考","reference",source="合成教学信号，仅供练习",
            axis="raman",tolerance=2,lines=[[464,"信号 A"],[608,"信号 B"]]),
    example("jsonl","逐点 JSON Lines","export",format="jsonl"),
]
