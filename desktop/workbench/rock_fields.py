"""Total alkalis vs silica. Closed Middlemost fields, no extrapolation.

Coordinates in wt% cf. Middlemost (1994), doi:10.1016/0012-8252(94)90029-9,
cross-checked against the default pyrolite TAS polygons (see method notes).
Only chemical field membership is reported, never a final rock determination.
"""
import json
import math

from .research_plot import colors

# Shared vertices keep adjoining fields on exactly the same line.
_A=(41,3)
_B=(45,3)
_C=(45,5)
_D=(52,5)
_E=(57,5.9)
_F=(63,7)
_G=(69,8)
_H=(77.3,0)
_I=(49.4,7.3)
_J=(53,9.3)
_K=(57.6,11.7)
_L=(61,8.6)
_M=(71.8,13.5)
_N=(52.5,14)
_O=(61,13.5)
_P=(63,16.2)
_Q=(48.4,11.5)
_R=(45,9.4)
_S=(41,7)
_T=(45,2)
_U=(52.5,18)

# Intrusive name, volcanic name, interior label anchor, cyclic ring.
ZONES={
    "Pc":("橄榄辉长岩","苦橄质区",(43,1.5),[(41,0),_A,_B,_T,(45,0)]),
    "Bs":("亚碱性辉长岩","亚碱性玄武岩",(48.8,1.6),[_T,_D,(52,0),(45,0)]),
    "Ba":("碱性辉长岩","碱性玄武岩",(47.2,4.1),[_T,_C,_D]),
    "O1":("辉长闪长岩","玄武安山岩",(54.5,2.5),[_D,_E,(57,0),(52,0)]),
    "O2":("闪长岩","安山岩",(60,3),[_E,_F,(63,0),(57,0)]),
    "O3":("花岗闪长岩","英安岩",(68,3.8),[_F,_G,_H,(63,0)]),
    "R":("花岗岩","流纹岩",(77,7.2),[_G,_M,(85.9,6.8),(87.5,4.7),_H]),
    "S1":("二长辉长岩","粗面玄武岩",(49,5.8),[_C,_I,_D]),
    "S2":("二长闪长岩","玄武粗安岩",(53,7),[_I,_J,_E,_D]),
    "S3":("二长岩","粗面安山岩",(57.2,8.8),[_J,_K,_L,_F,_E]),
    "T1":("正长岩","粗面岩",(63.1,13.2),[_K,_O,_P,_M,_L]),
    "T2":("石英二长岩","粗面英安岩",(66.8,9.5),[_L,_M,_G,_F]),
    "U1":("似长石辉长岩","碱玄岩质区",(43.8,6.2),[_A,_S,_R,_I,_C,_B]),
    "U2":("似长石二长闪长岩","响岩质碱玄岩",(49.2,9.4),[_R,_Q,_J,_I]),
    "U3":("似长石二长正长岩","碱玄质响岩",(53,11.7),[_Q,_N,_K,_J]),
    "Ph":("似长石正长岩","响岩",(56.3,15.4),[_N,_U,(57,18),_P,_O,_K]),
    "F":("似长石岩","副长石质岩",(41,11.4),[_S,_A,(37,3),(35,9),(37,14),_U,_N,_Q,_R]),
}

TOL=1e-8


def membership(x,y):
    """Use point-to-segment distance before parity to handle junctions."""
    borders=[]
    interior=[]
    for code,(_,_,_,ring) in ZONES.items():
        within=False
        for (a,b),(c,d) in zip(ring,ring[1:]+ring[:1]):
            cross=(x-a)*(d-b)-(y-b)*(c-a)
            if (min(a,c)-TOL<=x<=max(a,c)+TOL and min(b,d)-TOL<=y<=max(b,d)+TOL and
                    abs(cross)<=TOL*math.hypot(d-b,c-a)):
                borders.append(code)
                break
            if (b>y)!=(d>y) and x<a+(c-a)*(y-b)/(d-b):
                within=not within
        else:
            if within:
                interior.append(code)
    if borders:
        return "区界",borders
    if len(interior)>1:
        raise ValueError("分类区界冲突，无法确定化学分区。")
    return ("区内",interior) if interior else ("图外",[])


def run(ctx,p):
    from .research import string,numeric,missing
    if (p["basis"]=="total") != ("total" in p):
        raise ValueError("按合计换算必须选择无水合计列。已归一化的原表请清空该列。")
    seen=set()
    rows=[]
    names=0 if p["rock"]=="intrusive" else 1
    for index,raw in enumerate(ctx.rows,2):
        if missing(raw[p["sample"]]):
            raise ValueError(f"第 {index} 行缺少样品编号。")
        sample=string(str(raw[p["sample"]]),"样品编号",60)
        if sample in seen:
            raise ValueError("样品编号重复，请标明测点或平行样。")
        seen.add(sample)
        si,na,k=(numeric(raw[p[key]],f"第 {index} 行 {p[key]}",low=0,high=100) for key in ("si","na","k"))
        total=numeric(raw[p["total"]],f"第 {index} 行无水合计",low=.001,high=150) if "total" in p else 100.
        if total<si+na+k-1e-9 or ("total" in p and total<=si+na+k+1e-9):
            raise ValueError(f"第 {index} 行无水合计有误。请使用包含其他主量氧化物的合计。")
        x,y=si/total*100,(na+k)/total*100
        status,codes=membership(x,y)
        rows.append({"图号":index-1,"样品":sample,"原表行":index,"SiO₂ (%)":x,"Na₂O + K₂O (%)":y,
                     "原无水合计 (%)":total,"位置":status,"图区":" / ".join(codes) or "—",
                     "化学分区":ZONES[codes[0]][names] if status=="区内" else "不定名"})
    nborder=sum(r["位置"]=="区界" for r in rows)
    nout=sum(r["位置"]=="图外" for r in rows)
    if p["labels"] and len(rows)>72:
        raise ValueError("测点较密，请关闭顺序号或分组绘图。")
    if len(rows)>20000:
        raise ValueError("单图超过 2 万点，请分组绘制。")
    notes=["只报告化学分区，不代替矿物学定名。界线上不强行归类，近界样品还需核对分析误差。"]
    if nborder or nout:
        notes.append(f"区界 {nborder} 点，图外 {nout} 点。图幅以外的样品保留在结果表。")
    if any(not 90<=r["原无水合计 (%)"]<=102 for r in rows):
        notes.append("无水合计偏离 100%，请核实原始基准和挥发分。")
    series="侵入岩" if not names else "火山岩"
    basis="按无水合计换算" if "total" in p else "输入为无水基准"
    return dict(rows=rows,tas=dict(rock=series,names=names,labels=p["labels"]),
                summary=f"{series} · {len(rows)} 个样品 · {nborder} 个区界点 · {nout} 个图外点",
                axis=f"Middlemost (1994)，{series}，{basis}。doi:10.1016/0012-8252(94)90029-9。",
                warnings=notes)


def height(data,width):
    return (max(67,width*.8)*2 if width<146 else width*.45+8) + (64 if width<110 else 40)


def files(data):
    i=data["tas"]["names"]
    definitions={key:dict(label=r[i],boundary=r[3]) for key,r in ZONES.items()}
    definitions=dict(doi="10.1016/0012-8252(94)90029-9",axes=["SiO2 wt%","Na2O + K2O wt%"],
                     series=data["tas"]["rock"],tolerance=TOL,fields=definitions)
    return {"tas-fields.json":json.dumps(definitions,ensure_ascii=False,indent=2).encode("utf-8")}


def draw(fig,data,cfg):
    from matplotlib.patches import Polygon
    spec=data["tas"]
    font=min(cfg["font"],6.2 if cfg["width"]<100 else 8.5)
    narrow=cfg["width"]<110
    # Use matching panels so a sample never covers a field name, even when
    # the sample is located at the exact centre of the field.
    beside=cfg["width"]>=146
    grid=fig.add_gridspec(2 if beside else 3,2 if beside else 1,
        height_ratios=([cfg["width"]*.45,35] if beside else
            [max(63,cfg["width"]*.76)]*2 + [58 if narrow else 38]))
    key=fig.add_subplot(grid[0,0])
    ax=fig.add_subplot(grid[0,1] if beside else grid[1,0])
    names=fig.add_subplot(grid[-1,:])
    for pane,title in [(key,"(A) "+spec["rock"]+" · Middlemost (1994)"),(ax,"(B) 样品分布")]:
        pane.set(xlim=(34,90),ylim=(-.5,19),xlabel="SiO₂ (wt%)",ylabel="Na₂O + K₂O (wt%)")
        pane.set_title(title,fontsize=font*1.12)
        pane.tick_params(labelsize=font)
        for i,(code,(_,_,anchor,poly)) in enumerate(ZONES.items()):
            pane.add_patch(Polygon(poly,facecolor=colors(i,cfg),alpha=.085,edgecolor="none"))
            pane.add_patch(Polygon(poly,fill=False,edgecolor=".38",lw=.5))
            if pane is key:
                pane.text(*anchor,code,ha="center",va="center",color=".20",fontsize=max(6.,font*.90),zorder=2)
    for label,style,cl in [("区内","o",0),("区界","D",1),("图外","x",4)]:
        group=[r for r in data["rows"] if r["位置"]==label and 34<=r["SiO₂ (%)"]<=90 and r["Na₂O + K₂O (%)"]<=19]
        if group:
            ax.scatter([r["SiO₂ (%)"] for r in group],[r["Na₂O + K₂O (%)"] for r in group],marker=style,
                       s=11 if narrow else 17,c=colors(cl,cfg),lw=.7,zorder=3,label=label)
    draw_numbers=spec["labels"]
    if draw_numbers:
        from .research_geo import _label_positions
        labels=[((r["SiO₂ (%)"],r["Na₂O + K₂O (%)"]),str(r["图号"]),(0.,0.),True)
                for r in data["rows"] if 34<=r["SiO₂ (%)"]<=90 and r["Na₂O + K₂O (%)"]<=19]
        if labels:
            _label_positions(fig,ax,labels,[s[0] for s in labels],max(6.,font*.94))
    names.set_axis_off()
    if cfg["legend"]:
        handles,labels=ax.get_legend_handles_labels()
        if handles:
            names.legend(handles,labels,loc="upper center",frameon=False,ncol=3,fontsize=font,
                         columnspacing=.85,handletextpad=.1,borderaxespad=0.)
    columns=2 if narrow else 3
    nr=math.ceil(len(ZONES)/columns)
    for i,(code,z) in enumerate(ZONES.items()):
        names.text((i//nr+.01)/columns,.80-(i%nr)*.84/nr,code+"  "+z[spec["names"]],
                   fontsize=font,ha="left",va="center",transform=names.transAxes)
