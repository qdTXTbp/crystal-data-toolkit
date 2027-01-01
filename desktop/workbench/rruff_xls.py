"""Bounded read-only BIFF8 preview for legacy microprobe workbooks.

Reuse Crystal's CompoundFile reader. Never evaluate formulas, external references
or macros. Only ordinary worksheets and the cached values of cells are exposed.
"""
import math
import struct

from .rruff_formats import MIB


def _records(data, pos=0):
    while pos+4 <= len(data):
        tag,length = struct.unpack_from("<HH",data,pos)
        pos+=4
        if pos+length>len(data):
            raise ValueError("工作表内容不完整。")
        yield tag, data[pos:pos+length]
        pos+=length
        if tag==0x0A:
            break


def _u16(data, offset=0):
    return struct.unpack_from("<H",data,offset)[0]


def _u32(data, offset=0):
    return struct.unpack_from("<I",data,offset)[0]


def _chars(data, n, wide):
    size=n*(2 if wide else 1)
    if len(data)<size:
        raise ValueError("工作表中的文字被截断。")
    return data[:size].decode("utf-16le" if wide else "latin1", errors="replace")


def _strings(chunks):
    if not chunks:
        return []
    count=_u32(chunks[0],4)
    if count>300000:
        raise ValueError("工作簿文本数量过多。")
    part,pos=0,8

    def take(n):
        nonlocal part,pos
        result=bytearray()
        while n:
            if pos>=len(chunks[part]):
                part+=1
                pos=0
                continue
            size=min(len(chunks[part])-pos,n)
            result.extend(chunks[part][pos:pos+size])
            pos+=size
            n-=size
        return result

    out=[]
    for _ in range(count):
        n=_u16(take(2))
        flags=take(1)[0]
        runs=_u16(take(2)) if flags&8 else 0
        extra=_u32(take(4)) if flags&4 else 0
        wide=flags&1
        text=[]
        while n:
            if pos==len(chunks[part]):
                wide=take(1)[0]&1
            size=min(n,(len(chunks[part])-pos)//(1+wide))
            if not size:
                raise ValueError("工作表文本分段异常。")
            text.append(_chars(take(size*(1+wide)),size,wide))
            n-=size
        out.append("".join(text)[:300])
        take(runs*4+extra)
    return out


def _rk(v):
    if v&2:
        number=(v-(1<<32) if v&0x80000000 else v)>>2
    else:
        number=struct.unpack("<d",struct.pack("<II",0,v&0xfffffffc))[0]
    return number/100 if v&1 else number


def _sheet(data,offset,strings):
    cells={}
    for tag,b in _records(data,offset):
        if tag not in {0x0203,0x027e,0xbd,0x00fd,0x0204,0x0006,0x0205}:
            continue
        row,col=struct.unpack_from("<HH",b)
        if row>=100 or col>=36:
            continue
        if tag==0x00fd:
            values=[strings[_u32(b,6)]]
        elif tag==0x0204:
            values=[_chars(b[9:],_u16(b,6),b[8]&1)]
        elif tag==0xbd:
            values=[_rk(_u32(b,p)) for p in range(6,len(b)-2,6)]
        elif tag==0x027e:
            values=[_rk(_u32(b,6))]
        elif tag==0x0205:
            values=[bool(b[6]) if b[7]==0 else "#ERROR"]
        elif tag==6 and b[12:14]==b"\xff\xff":
            values=["[公式]"]
        else:
            values=[struct.unpack_from("<d",b,6)[0]]
        for j,v in enumerate(values, col):
            if j<36:
                cells[row,j]=format(v,".15g") if isinstance(v,float) and math.isfinite(v) else str(v)[:300]
    rows=max((k[0] for k in cells),default=0)+1
    columns=max((k[1] for k in cells),default=0)+1
    return [[cells.get((i,j),"") for j in range(columns)] for i in range(rows)]


def preview(raw,index):
    from jws2csv import CompoundFile, JwsError
    try:
        if (len(raw)>16*MIB or _u16(raw,30) not in (9,12) or _u16(raw,32)!=6
                or _u32(raw,72)>64 or _u32(raw,44)>512):
            raise ValueError("XLS 容器超出可预览范围。")
        document=CompoundFile(raw)
        book=next(e for e in document.entries if e.obj_type==2 and e.name in ("Workbook","Book"))
        data=document.read_stream(book)
        sheets=[]
        strings=[]
        collecting=False
        for tag,b in _records(data):
            if tag==0x2f:
                raise ValueError("不能预览受密码保护的工作簿。")
            if tag==0x85 and b[5]==0 and b[4]==0:
                sheets.append((_u32(b),_chars(b[8:],b[6],b[7]&1)))
            if tag==0xfc or collecting and tag==0x3c:
                collecting=True
                strings.append(b)
            else:
                collecting=False
        if not 0<=index<len(sheets)<=256:
            raise ValueError("未找到可读取的工作表。")
        return dict(kind="table",sheets=[s[1] for s in sheets],sheet=index,
                    rows=_sheet(data,sheets[index][0],_strings(strings)),
                    warning="仅预览单元格原值与已缓存的数值，不执行公式或宏。")
    except (StopIteration, JwsError, struct.error, IndexError, OverflowError):
        raise ValueError("请确认文件是完整的 Excel BIFF8 工作簿。") from None
