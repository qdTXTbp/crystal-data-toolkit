"""Bounded crystal supercell section in a Cartesian plane normal to (hkl)."""
from itertools import product
import numpy as np
import structurelib as sl

from .analysis import read_structure
from .coordination import environment, measurements
from .crystal_views import COLORS, MARKERS
from .lattice import basis, indices, numeric


def calculate(asset, options, *, structure=None):
    if "studio" in options:
        raise ValueError("此结果包含三维选点和有向角，请从晶体工作区恢复测量后另存。")
    if structure is None:
        structure=read_structure(asset)
    cell,matrix=basis(structure["cell"])
    hkl=indices(options.get("hkl"),"晶面")
    reps=options.get("reps",[1,1,1])
    if not isinstance(reps,list) or len(reps)!=3 or any(type(v) is not int or not 1<=v<=12 for v in reps):
        raise ValueError("三个复制数均需为 1–12 的整数。")
    offset=numeric(options.get("offset",0),"切片偏移")
    thickness=options.get("thickness")
    if thickness is not None:
        thickness=numeric(thickness,"厚度")
        if thickness<=0:
            raise ValueError("切片厚度须为正。")
    elif offset:
        raise ValueError("请指定厚度后再调整切片偏移。")
    atoms=sl.expand(structure,merge_disorder=False)
    if not atoms or len(atoms)*int(np.prod(reps))>60000:
        raise ValueError("超胞需包含 1–60000 个原子位置。")
    normal=np.linalg.solve(matrix,hkl)
    normal/=np.linalg.norm(normal)
    # Orient x along the projected a axis unless it is parallel to the normal.
    up=None
    for k in (0,1,2):
        along=matrix[k]-normal*(matrix[k]@normal)
        if np.linalg.norm(along)>1e-8:
            along/=np.linalg.norm(along)
            up=np.cross(normal,along)
            break
    if up is None:
        raise ValueError("无法构造切片坐标系。")
    rotation=np.array([along,up,normal]).T
    center=np.array(reps)/2
    params=dict(hkl=hkl,reps=reps,offset=offset,thickness=thickness)
    warnings=list(structure["warnings"])
    rows=[]
    positions=[]
    for shift in product(*(range(n) for n in reps)):
        frac=np.array([[a["fx"],a["fy"],a["fz"]] for a in atoms])+shift
        cart=frac@matrix
        xyz=(cart-center@matrix)@rotation
        for i,atom in enumerate(atoms):
            x,y,z=map(float,xyz[i])
            if thickness is not None and abs(z-offset)>thickness/2+1e-9:
                continue
            row={"序号":len(rows)+1,"选中":"","标签":atom["label"],"元素":atom["element"],"独立位点":atom["source_site"],
                 "对称操作":atom["symmetry_op"],"平移":" ".join(map(str,shift)),
                 "占位":atom["source_values"][3] if atom["source_values"][3] is not None else "1 (默认)",
                 "投影 X (Å)":x,"投影 Y (Å)":y,"法向深度 (Å)":z}
            row.update({axis+" (Å)":float(v) for axis,v in zip("XYZ",cart[i])})
            row.update({axis+" / 超胞":float(v) for axis,v in zip("xyz",frac[i]/reps)})
            rows.append(row)
            positions.append((i,cart[i]))
    if not rows:
        raise ValueError("切片内没有原子，请调整偏移或厚度。")
    chosen=params["selected"]=options.get("selected",[])
    if (not isinstance(chosen,list) or len(chosen)>4 or
        any(type(i) is not int or not 1<=i<=len(rows) for i in chosen) or len(set(chosen))!=len(chosen)):
        raise ValueError("请按测量顺序选择至多四个不同的原子序号。")
    metrics=measurements([positions[i-1][1] for i in chosen])
    for label,num in zip("ABCD",chosen):
        rows[num-1]["选中"]=label
    corners=((np.array(list(product(*[(0,n) for n in reps])))-center)@matrix@rotation).tolist()
    view=dict(corners=corners,selected=chosen,axes=rotation.T.tolist(),hkl=hkl)
    if options.get("element") and options.get("radius") is None:
        raise ValueError("指定邻位元素时须同时填写半径。")
    if options.get("radius") is not None:
        if not chosen:
            raise ValueError("请先选中心原子 A。")
        radius=params["radius"]=numeric(options["radius"],"邻位半径")
        element=params["element"]=options.get("element","")
        if not isinstance(element,str):
            raise ValueError("请用元素符号指定邻位。")
        extra,neighbors,shell=environment(atoms,matrix,positions[chosen[0]-1][0],radius,element,warnings)
        metrics.update(extra)
        view.update(neighbors=neighbors,hull=shell)
    summary=(f"超胞 {' × '.join(map(str,reps))} · ({' '.join(map(str,hkl))}) 法向投影 · "
             +("全深度" if thickness is None else f"偏移 {offset:g} Å · 厚度 {thickness:g} Å")
             +f" · {len(rows)} 个原子位置")
    warnings.append("原子序号仅适用于当前切片。长度和角度按所选周期像计算。邻位搜索覆盖切片外的周期像。")
    return params,dict(summary=summary,rows=rows,metrics=metrics,section=view,warnings=list(dict.fromkeys(warnings)))


def draw(fig,data,cfg):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    view=data["section"]
    rows=data["rows"]
    shell=view.get("hull")
    ax=fig.add_subplot(211 if shell else 111)
    corners=view["corners"]
    for i,p in enumerate(corners):
        for bit in (1,2,4):
            if not i&bit:
                q=corners[i|bit]
                ax.plot([p[0],q[0]],[p[1],q[1]],lw=.6,c=".65",zorder=0)
    def xy(r):
        return r["投影 X (Å)"],r["投影 Y (Å)"]
    elements=sorted({r["元素"] for r in rows})
    for i,el in enumerate(elements):
        points=[xy(r) for r in rows if r["元素"]==el]
        ax.scatter(*zip(*points),label=el,marker=MARKERS[i%len(MARKERS)],s=cfg["font"]**2,
                   c="white" if cfg["mono"] else COLORS[i%len(COLORS)],edgecolors="black",linewidths=.5)
    if view["selected"]:
        marked=[xy(rows[i-1]) for i in view["selected"]]
        ax.plot(*zip(*marked),color="black",lw=cfg["line"],ls="--")
        for label,point in zip("ABCD",marked):
            ax.annotate(label,point,xytext=(4,4),textcoords="offset points")
    ax.set_aspect("equal")
    ax.set_xlabel("X (Å)")
    ax.set_ylabel("Y (Å)")
    if cfg["legend"] and len(elements)<=16:
        ax.legend(loc="upper left",bbox_to_anchor=(1,1),fontsize=cfg["font"])
    if shell:
        poly=fig.add_subplot(212,projection="3d")
        pts=np.array([v["vector"] for v in view["neighbors"]])
        polys=[pts[face] for face in shell["faces"]]
        color=".7" if cfg["mono"] else "#56B4E9"
        poly.add_collection3d(Poly3DCollection(polys,facecolor=color,edgecolor="black",alpha=.42))
        poly.scatter(*pts.T,color="k",s=10)
        poly.scatter([0],[0],[0],color="k",marker="x")
        span=np.abs(pts).max()*1.1
        for set_lim in (poly.set_xlim,poly.set_ylim,poly.set_zlim):
            set_lim(-span,span)
        poly.set_box_aspect([1,1,1])
        poly.set_axis_off()
