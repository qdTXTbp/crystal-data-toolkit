"""Measurements on explicit images and a bounded periodic radius search."""
from itertools import combinations, product
import math
import numpy as np

from .lattice import angle, numeric


def measurements(points):
    if len(points)<2:
        return {}
    a,b=points[:2]
    if any(np.linalg.norm(p-q)<1e-8 for p,q in combinations(points,2)):
        raise ValueError("选中原子有重合位置。")
    out={"A–B (Å)":float(np.linalg.norm(a-b))}
    if len(points)>2:
        c=points[2]
        out.update({"B–C (Å)":float(np.linalg.norm(b-c)), "A–B–C (°)":angle(a-b,c-b)})
    if len(points)>3:
        d=points[3]
        e=(c-b)/np.linalg.norm(c-b)
        v=a-b-((a-b)@e)*e
        w=d-c-((d-c)@e)*e
        if min(np.linalg.norm(v),np.linalg.norm(w))<1e-8:
            raise ValueError("相邻三点共线，无法定义二面角。")
        out.update({"C–D (Å)":float(np.linalg.norm(c-d)), "B–C–D (°)":angle(b-c,d-c),
                    "A–B–C–D (°)":math.degrees(math.atan2(np.cross(e,v)@w,v@w))})
    return out


def hull(points):
    """One polygon per supporting plane, avoiding double-counts on square faces."""
    points=np.asarray(points,dtype=float)
    if len(points)<4 or len(points)>16 or np.linalg.matrix_rank(points-points.mean(axis=0),tol=1e-7)<3:
        return None
    if any(np.linalg.norm(a-b)<1e-7 for a,b in combinations(points,2)):
        return None
    origin=points.mean(axis=0)
    faces={}
    volume=0.
    for a,b,c in combinations(points,3):
        normal=np.cross(b-a,c-a)
        size=np.linalg.norm(normal)
        if size<1e-9:
            continue
        normal/=size
        signed=(points-a)@normal
        if signed.min() < -1e-7 and signed.max()>1e-7:
            continue
        face=tuple(np.flatnonzero(abs(signed)<=1e-7).tolist())
        if face in faces:
            continue
        # Project onto the two coordinates with largest projected area.
        uv=np.delete(points,int(np.argmax(abs(normal))),axis=1)
        order=sorted(face,key=lambda i:tuple(uv[i]))
        def chain(ids):
            stack=[]
            for i in ids:
                while len(stack)>1:
                    u=uv[stack[-1]]-uv[stack[-2]]
                    v=uv[i]-uv[stack[-1]]
                    if u[0]*v[1]-u[1]*v[0]>1e-10:
                        break
                    stack.pop()
                stack.append(i)
            return stack[:-1]
        polygon=chain(order)+chain(reversed(order))
        if len(polygon)<3:
            return None
        faces[face]=polygon
        p=points[polygon[0]]-origin
        for i,j in zip(polygon[1:],polygon[2:]):
            volume+=abs(float(p@np.cross(points[i]-origin,points[j]-origin)))/6
    if len(faces)<4 or volume<=1e-9:
        return None
    return dict(volume=volume,faces=list(faces.values()))


def environment(atoms, matrix, index, radius, element, warnings):
    cutoff=numeric(radius,"配位截断半径")
    if not 0<cutoff<=12:
        raise ValueError("配位截断半径须大于 0 且不超过 12 Å。")
    if element and element not in {atom["element"] for atom in atoms}:
        raise ValueError("配位元素不在晶胞中。")
    # For |r| <= R, |(r M^-1)_i| <= R |column_i(M^-1)|, even for skew cells.
    limits=cutoff*np.linalg.norm(np.linalg.inv(matrix),axis=0)+1e-9
    if not np.isfinite(limits).all() or np.any(limits>100):
        raise ValueError("周期像检索范围过大。")
    def frac(atom):
        return np.array([atom[k] for k in ("fx","fy","fz")])
    center=frac(atoms[index])
    candidates=[]
    overlap=False
    scanned=0
    for i,atom in enumerate(atoms):
        if element and atom["element"]!=element:
            continue
        diff=frac(atom)-center
        bounds=[range(math.ceil(-lim-v),math.floor(lim-v)+1) for v,lim in zip(diff,limits)]
        scanned+=math.prod(map(len,bounds))
        if scanned>250000:
            raise ValueError("周期像过多，请减小半径。")
        for shift in product(*bounds):
            if i==index and shift==(0,0,0):
                continue
            vec=(diff+shift)@matrix
            distance=float(np.linalg.norm(vec))
            if distance<1e-7:
                overlap=True
                warnings.append("中心存在重叠位点，不作为邻居计数。")
            elif distance<=cutoff+1e-9:
                candidates.append(dict(label=atom["label"],element=atom["element"],shift=list(shift),
                                       vector=vec.tolist(),distance=distance,occupancy=atom["source_values"][3]))
    candidates.sort(key=lambda r:r["distance"])
    if len(candidates)>200:
        raise ValueError("半径内超过 200 个邻位，请收窄半径或指定元素。")
    metrics={"半径内邻位数":len(candidates)}
    uncertain=overlap or any(a["occ"]!=1 for a in atoms) or any("占位" in w or "无序" in w for w in warnings)
    warnings.append("配位按指定半径和元素统计周期邻位，未作化学键判定或占位加权。")
    if uncertain:
        warnings.append("存在部分占位、未知占位或无序，不输出确定的配位数和多面体指标。")
        return metrics,candidates,None
    vectors=[np.array(c["vector"]) for c in candidates]
    if any(np.linalg.norm(a-b)<1e-7 for a,b in combinations(vectors,2)):
        warnings.append("存在重合邻位，无法确定配位。")
        return metrics,candidates,None
    metrics["几何配位数"]=len(candidates)
    if candidates:
        lengths=[v["distance"] for v in candidates]
        mean=math.fsum(lengths)/len(lengths)
        metrics["平均距离 (Å)"]=mean
        metrics["键长畸变指数"]=math.fsum(abs(v-mean) for v in lengths)/(mean*len(lengths))
    shell=hull(vectors)
    if shell:
        metrics["邻位凸包体积 (Å³)"]=shell["volume"]
    else:
        warnings.append("仅对 4–16 个非共面的邻位计算凸包体积。")
    return metrics,candidates,shell
