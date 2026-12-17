"""Direct and reciprocal geometry. Lengths in angstroms and angles in degrees."""
import math
import numpy as np

import structurelib as sl
from .analysis import read_structure

SYSTEMS = {
    "triclinic":"三斜", "monoclinic":"单斜（b 唯一轴）", "orthorhombic":"正交",
    "tetragonal":"四方", "trigonal_hex":"三方（六方轴）", "trigonal_rhombo":"三方（菱方轴）",
    "hexagonal":"六方", "cubic":"立方"
}


def numeric(v, label):
    if type(v) not in (int,float) or not math.isfinite(v):
        raise ValueError(f"{label}需要有限数值。")
    return float(v)


def basis(cell, system=None):
    if not isinstance(cell,(list,tuple)) or len(cell)!=6:
        raise ValueError("需要 a、b、c、α、β、γ 六个参数。")
    a,b,c,alpha,beta,gamma=cell=[numeric(v,"晶胞参数") for v in cell]
    if min(cell[:3])<=0 or max(cell[:3])>1e6 or min(cell[3:])<=0 or max(cell[3:])>=180:
        raise ValueError("边长须为正且不超过 10⁶ Å，角度须在 0° 与 180° 之间。")
    right=alpha==beta==gamma==90
    hexagonal=a==b and alpha==beta==90 and gamma==120
    valid={"triclinic":True, "monoclinic":alpha==gamma==90, "orthorhombic":right,
           "tetragonal":right and a==b, "trigonal_hex":hexagonal, "hexagonal":hexagonal,
           "trigonal_rhombo":a==b==c and alpha==beta==gamma, "cubic":right and a==b==c}
    if system is not None and (not isinstance(system,str) or not valid.get(system)):
        raise ValueError("晶胞参数不符合所选晶系的常规轴约束。")
    angles=sorted(cell[3:])
    if sum(angles)>=360 or angles[0]+angles[1]<=angles[2]:
        raise ValueError("晶胞退化或三夹角不相容。")
    matrix=np.array(sl.cell_matrix(cell))
    if (not np.isfinite(matrix).all() or np.linalg.det(matrix)<1e-10 or
            np.linalg.cond(matrix)>1e8):
        raise ValueError("晶胞退化或三夹角不相容。")
    return cell,matrix


def indices(values,label):
    if (not isinstance(values,list) or len(values)!=3 or not any(values) or
            any(type(v) is not int or abs(v)>999 for v in values)):
        raise ValueError(f"{label}需三个不全为零的整数，各分量绝对值不超过 999。")
    return values


def angle(a,b):
    return math.degrees(math.atan2(float(np.linalg.norm(np.cross(a,b))),float(a@b)))


def calculate(options, asset=None):
    if asset is None:
        system=options.get("system")
        if system is None:
            raise ValueError("请选择晶系。")
        cell,matrix=basis(options.get("cell"),system)
        label=SYSTEMS[system]
        warnings=[]
    else:
        structure=read_structure(asset)
        cell,matrix=basis(structure["cell"])
        system="cif"
        label="CIF 原晶胞"
        warnings=list(structure["warnings"])
        if "cell" in options and options["cell"]!=cell:
            raise ValueError("晶胞与所选 CIF 不一致，请重新打开。")
    h=indices(options.get("hkl"),"晶面指数")
    u=indices(options.get("uvw"),"晶向指数")
    params=dict(system=system,cell=cell,hkl=h,uvw=u)
    normal=np.linalg.solve(matrix,h)
    vector=np.array(u)@matrix
    spacing=sl.d_spacing(cell,h)
    volume=sl.cell_volume(cell)
    zone=sum(a*b for a,b in zip(h,u))
    inclination=abs(90-angle(vector,normal))
    detail=dict(volume=volume,spacing=spacing,zone=zone,inclination=inclination,
                direction=vector.tolist(),normal=normal.tolist())
    rows=[]
    def add(label,value,unit=""):
        rows.append({"指标":label,"数值":value,"单位":unit})
    def fmt(v):
        return " ".join(map(str,v))
    add("晶胞体积",volume,"Å³")
    add(f"d ({fmt(h)})",spacing,"Å")
    add(f"[{fmt(u)}] 矢量长度",float(np.linalg.norm(vector)),"Å")
    add("晶向与晶面夹角",inclination,"°")
    add("晶带定律 hu + kv + lw",zone)
    if options.get("hkl2") is not None:
        h2=params["hkl2"]=indices(options["hkl2"],"第二晶面")
        theta=angle(normal,np.linalg.solve(matrix,h2))
        detail["plane_angle"]=min(theta,180-theta)
        add(f"d ({fmt(h2)})",sl.d_spacing(cell,h2),"Å")
        add("两晶面夹角（0–90°）",detail["plane_angle"],"°")
    if options.get("uvw2") is not None:
        u2=params["uvw2"]=indices(options["uvw2"],"第二晶向")
        detail["direction_angle"]=angle(vector,np.array(u2)@matrix)
        add("两晶向夹角",detail["direction_angle"],"°")
    if options.get("wavelength") is not None:
        wavelength=params["wavelength"]=numeric(options["wavelength"],"波长")
        if wavelength<=0:
            raise ValueError("波长必须为正。")
        ratio=wavelength/(2*spacing)
        if ratio>1+1e-12:
            warnings.append("λ > 2d，不存在该指数的一阶布拉格角。")
        else:
            detail["two_theta"]=2*math.degrees(math.asin(min(1,ratio)))
            add("几何 2θ",detail["two_theta"],"°")
        warnings.append("仅按布拉格几何计算，未判断系统消光、强度或仪器偏移。")
    for key,values,unit in (("晶向",vector,"Å"),("倒易法向",normal,"Å⁻¹")):
        for axis,v in zip("xyz",values):
            add(f"{key} · {axis}",float(v),unit)
    summary=(f"{label} · V = {volume:.6g} Å³ · d = {spacing:.6g} Å · "
             f"[{fmt(u)}] "+("平行于" if zone==0 else "不平行于")+f" ({fmt(h)})")
    return params,dict(summary=summary,rows=rows,warnings=warnings,lattice=detail)
