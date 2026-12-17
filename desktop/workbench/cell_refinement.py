"""Peak-position least squares in observed 2theta, with constrained reciprocal metric."""
import hashlib
import math

import numpy as np

from . import analysis, lattice
from .store import input_record, pack
from .xrd_phases import bounded


def tensors(system):
    # q = 1/d² = hᵀ G* h. Off-diagonal tensor entries contribute twice.
    a,b,c = np.eye(3)[:, :, None]*np.eye(3)[:, None, :]
    ab,ac,bc = [np.outer(np.eye(3)[i],np.eye(3)[j]) for i,j in [(0,1),(0,2),(1,2)]]
    ab,ac,bc = (x+x.T for x in (ab,ac,bc))
    bases = {
        "cubic":[a+b+c], "tetragonal":[a+b,c], "orthorhombic":[a,b,c],
        "trigonal_hex":[a+b+ab/2,c], "hexagonal":[a+b+ab/2,c],
        "trigonal_rhombo":[a+b+c,ab+ac+bc], "monoclinic":[a,b,c,ac],
        "triclinic":[a,b,c,bc,ac,ab],
    }
    if not isinstance(system,str) or system not in bases:
        raise ValueError("请选择晶系和常规轴设置。")
    return np.array(bases[system])


def design(hkl,base):
    return np.einsum("ni,kij,nj->nk",hkl,base,hkl)


def decompose(j):
    norms=np.linalg.norm(j,axis=0)
    if np.any(norms==0):
        raise ValueError("缺少独立反射，部分参数不可辨识。请增加其他方向的 hkl。")
    u,s,vh=np.linalg.svd(j/norms,full_matrices=False)
    condition=float(s[0]/s[-1]) if s[-1] else math.inf
    if condition>1e8:
        raise ValueError("反射组合秩不足或病态，参数不可辨识。请增加独立反射或固定零点。")
    return ((vh.T/s)/norms[:,None])@u.T,condition


def direct(base,coeff,zero,free):
    """Recover direct cell and analytic derivative for propagation of covariance."""
    gstar=np.einsum("k,kij->ij",coeff,base)
    if np.linalg.eigvalsh(gstar)[0]<=0 or np.linalg.cond(gstar)>1e10:
        raise ValueError("倒易度量不正定或接近退化，请检查晶系、指数与波长。")
    g=np.linalg.inv(gstar)
    length=np.sqrt(g.diagonal())
    dg=-g@base@g
    dl=dg.diagonal(axis1=1,axis2=2).T/(2*length[:,None])
    values=list(length)
    grad=list(dl)
    for i,j in [(1,2),(0,2),(0,1)]:
        r=length[i]*length[j]
        cos=g[i,j]/r
        if abs(cos)>=1:
            raise ValueError("夹角退化，请重新选择反射。")
        values.append(math.degrees(math.acos(cos)))
        dcos=dg[:,i,j]/r-cos*(dl[i]/length[i]+dl[j]/length[j])
        grad.append(-np.degrees(dcos)/math.sqrt(1-cos*cos))
    lattice.basis([float(v) for v in values])
    volume=math.sqrt(np.linalg.det(g))
    values.extend([volume,zero])
    grad.append(-volume/2*np.einsum("ij,kji->k",g,base))
    jac=np.zeros((8,len(base)+int(free)))
    jac[:7,:len(base)]=grad
    if free:
        jac[-1,-1]=1
    return np.asarray(values),jac


def solve(system,hkl,observations,wavelength,zero,free,sigma=None):
    """Gauss-Newton in degrees. A linear solve in reciprocal space only seeds the iteration."""
    base=tensors(system)
    n=len(hkl)
    dof=n-len(base)-int(free)
    if dof<1:
        raise ValueError(f"当前模型至少需要 {len(base)+int(free)+1} 条反射以保留残差自由度。")
    a=design(hkl,base)
    if len(np.unique(a,axis=0))!=n:
        raise ValueError("存在等价或重复反射，请按所选晶系每条衍射线仅保留一个指数。")
    y=np.asarray(observations,dtype=float)
    if len(np.unique(y))!=n:
        raise ValueError("同一实测峰不能作为多条独立反射。")
    if np.any((y-zero<=0)|(y-zero>=180)):
        raise ValueError("零点修正后的 2θ 须在 0° 和 180° 之间。")
    weights=np.ones(n) if sigma is None else 1/np.asarray(sigma,dtype=float)
    # First-order inverse standard deviation in q.
    t=np.radians(y-zero)
    initial=(2*np.sin(t/2)/wavelength)**2
    scale=weights/np.sin(t)
    inverse,_=decompose(a*scale[:,None])
    x=inverse@(initial*scale)
    if free:
        x=np.append(x,zero)

    def evaluate(v):
        offset=v[-1] if free else zero
        q=a@v[:len(base)]
        r2=(wavelength/2)**2*q
        if not np.all((r2>0)&(r2<1)):
            raise ValueError("所选反射超出布拉格几何范围，请检查角度、指数和晶系。")
        theta=np.arcsin(np.sqrt(r2))
        calc=np.degrees(2*theta)+offset
        jac=a*(np.degrees(np.tan(theta))/q)[:,None]
        if free:
            jac=np.column_stack([jac,np.ones(n)])
        return calc,jac*weights[:,None],(y-calc)*weights

    for iteration in range(1,51):
        calc,jac,r=evaluate(x)
        inv,condition=decompose(jac)
        step=inv@r
        # At the last sub-nanodegree correction, rounding the angles can
        # dominate the *change* in SSE. Finish the step and refresh the Jacobian.
        if np.max(np.abs((jac@step)/weights))<1e-10 and np.max(np.abs(step))<1e-9:
            x=x+step
            calc,jac,r=evaluate(x)
            inv,condition=decompose(jac)
            break
        if np.linalg.norm(jac@step)<=1e-9*np.linalg.norm(r):
            break
        for j in range(20):
            candidate=x+step*2.**(-j)
            try:
                _,_,next_r=evaluate(candidate)
            except ValueError:
                continue
            if next_r@next_r<r@r:
                x=candidate
                break
        else:
            if np.linalg.norm(jac@step)<=1e-7*max(np.linalg.norm(r),float(np.linalg.norm(weights))*1e-4):
                break
            raise ValueError("角度最小二乘未能下降，请检查反射归属和权重。")
    else:
        raise ValueError("晶胞参数未收敛，请检查波长、零点与指数。")
    offset=float(x[-1]) if free else zero
    if abs(offset)>2 or np.any((y-offset<=0)|(y-offset>=180)):
        raise ValueError("拟合零点超出 ±2° 或角度无效，请先校准仪器。")
    values,derivative=direct(base,x[:len(base)],offset,free)
    reduced=float(r@r/dof)
    rms=float(np.sqrt(np.mean((y-calc)**2)))
    noise=1 if sigma is not None else reduced
    root=derivative@inv
    cov=(root@root.T)*noise
    se=np.sqrt(cov.diagonal())
    unknown=sigma is None and rms<1e-10
    if not np.isfinite(cov).all():
        raise ValueError("无法估算协方差，请检查量纲与权重。")
    labels=["a","b","c","α","β","γ","V","零点"]
    fixed_angles={"triclinic":(), "monoclinic":(3,5), "trigonal_rhombo":()}.get(system,(3,4,5))
    fixed=set(fixed_angles)
    if not free:
        fixed.add(7)
    parameters=[{"参数":key,"值":float(values[i]),"单位":["Å","Å","Å","°","°","°","Å³","°"][i],
                 "标准不确定度":None if unknown or i in fixed else float(se[i]),
                 "状态":"固定" if i in fixed else ("不可估" if unknown else "传播" if i==6 else "精修")}
                for i,key in enumerate(labels)]
    warnings=["实验性晶胞几何精修。依赖指数归属与单色波长，不精修原子位置或物相含量。",
              "标准不确定度仅考虑独立的峰位误差，未计入波长、样品位移和其他系统误差。"]
    if unknown:
        warnings.append("残差接近机器精度，无法由残差估计标准不确定度。请提供峰位标准不确定度。")
    if dof<3:
        warnings.append("残差自由度不足 3，建议补充独立反射。")
    if condition>1e4:
        warnings.append("参数相关性高。建议扩大角度覆盖范围或固定仪器零点。")
    if sigma is not None and reduced>4:
        warnings.append("约化 χ² 偏高，请核对异常反射、误差估计和模型适用性。")
    leverage=np.einsum("ij,ji->i",jac,inv)
    if np.max(leverage)>.99:
        warnings.append("存在高杠杆反射，个别峰的误差可能不体现在残差中。")
    return dict(parameters=parameters,covariance=None if unknown else cov.tolist(),
                dof=dof,iterations=iteration,condition=condition,rmse=rms,
                reduced_chi2=reduced if sigma is not None else None,
                weighted=sigma is not None),calc,warnings


def table_lines(asset,options,params):
    cols=options.get("columns",[1,2,3,4])
    header=options.get("header",True)
    if (not isinstance(cols,list) or len(cols) not in (4,5) or
            any(type(i) is not int or not 1<=i<=4096 for i in cols) or len(set(cols))!=len(cols)
            or type(header) is not bool):
        raise ValueError("请为 h、k、l、2θ 和可选的 u(2θ) 指定不同的列号，从 1 开始。")
    params.update(columns=cols,header=header)
    it=iter(analysis.tabular(asset["content"],asset["suffix"]))
    if header:
        next(it,None)
    rows=[]
    for n,row in enumerate(it,1+int(header)):
        if len(rows)>=2000:
            raise ValueError("每次精修最多 2000 条反射，请先筛选。")
        try:
            values=[analysis.finite(row[c-1]) for c in cols]
            if any(not v.is_integer() for v in values[:3]):
                raise ValueError
            h=lattice.indices([int(v) for v in values[:3]],"晶面")
            u=bounded(values[4],"峰位标准不确定度",1e-9,5) if len(cols)==5 else None
            angle=bounded(values[3],"2θ",.01,179.99)
        except (ValueError,OverflowError,IndexError):
            raise ValueError(f"表格第 {n} 条记录无效，核对非零整数 hkl、2θ (0.01–179.99°) 和 u (10⁻⁹–5°)。") from None
        rows.append((n,h,angle,u))
    return rows


def matched_lines(db,asset,parent,options,params,inputs):
    if parent and parent["operation"]=="cell_refine":
        parent=db.result(asset["project"],parent["params"]["source_result"])
    if not parent or parent["operation"]!="multiphase" or parent["asset"]!=asset["id"]:
        raise ValueError("请从相同 XRD 的多相对照版本选择反射。")
    old=parent["params"]
    trace=old["provenance"]
    data=parent["data"]
    digest=hashlib.sha256(pack(data).encode()).hexdigest()
    if digest!=trace["output_sha256"]:
        raise ValueError("源多相结果校验失败。")
    for p in old["phases"]:
        inputs.append(dict(input_record(db.asset(p["project"],p["id"])),project=p["project"]))
    if inputs!=trace["inputs"]:
        raise ValueError("源 XRD 或参考 CIF 已变化，请重新对照。")
    number=options.get("phase")
    view=data["multiphase"]
    if type(number) is not int or not 1<=number<=len(view["phases"]):
        raise ValueError("请选择一个参考相。")
    phase=view["phases"][number-1]
    lattice.basis(phase["cell"],params["system"])
    ids=options.get("reflections")
    if (not isinstance(ids,list) or not 1<=len(ids)<=2000 or any(type(i) is not int for i in ids)
            or len(set(ids))!=len(ids)):
        raise ValueError("请选择 1–2000 条互异、唯一匹配的反射。")
    ticks={g["id"]:g for g in phase["ticks"]}
    angles={r["反射号"]:r["实测 2θ (°)"] for r in data["rows"]
            if r["相号"]==number and r["状态"]=="候选"}
    rows=[]
    base=tensors(params["system"])
    for i in ids:
        if i not in angles or i not in ticks:
            raise ValueError(f"反射 {i} 不属于所选相的唯一匹配，平顶及多解峰不可用。")
        group=ticks[i]["hkl"]
        if len(np.unique(design(group,base),axis=0))>1:
            raise ValueError(f"反射 {i} 有非等价指数重合，请取消该反射或检查晶系。")
        rows.append((i,group[0],angles[i],None))
    inst=old["instrument"]
    params.update(source_result=parent["id"],source_sha256=digest,phase=number,
                  reflections=sorted(ids),wavelength=inst["wavelength"],zero=inst["zero"],
                  reference_cell=phase["cell"],reference_name=phase["name"])
    return rows,data.get("warnings",[])


def calculate(db,asset,parent,options,inputs):
    if not isinstance(options,dict) or type(options.get("fit_zero",False)) is not bool:
        raise ValueError("精修参数格式无效。")
    system=options.get("system")
    tensors(system)
    params=dict(system=system,fit_zero=options.get("fit_zero",False))
    if asset["kind"]=="table":
        params.update(wavelength=bounded(options.get("wavelength"),"波长 (Å)",.01,10),
                      zero=bounded(options.get("zero",0),"零点 (°)",-2,2))
        rows=table_lines(asset,options,params)
    elif asset["kind"]=="xrd":
        rows,source_warnings=matched_lines(db,asset,parent,options,params,inputs)
    else:
        raise ValueError("精修仅支持索引峰表或多相对照。")
    if not rows:
        raise ValueError("未读取到反射，请检查表头和列号。")
    rows.sort(key=lambda row:row[2])
    ids,hkl,y,sigma=zip(*rows)
    if sigma[0] is None:
        sigma=None
    try:
        fit,calc,warnings=solve(system,hkl,y,params["wavelength"],params["zero"],params["fit_zero"],sigma)
    except np.linalg.LinAlgError:
        raise ValueError("求解失败，检查反射独立性和不确定度。") from None
    residual=y-calc
    grid=asset["kind"]=="xrd"
    if grid:
        warnings.append("峰位来自离散网格极大值，未做峰型拟合。建议用经校准的索引峰表及实测峰位标准不确定度复核。")
        warnings.extend("源对照 · "+w for w in source_warnings)
    elif not sigma:
        warnings.append("未提供 u(2θ)，使用等权残差方差估计。")
    settings=fit["parameters"]
    volume=settings[6]["值"]
    metrics={"晶胞体积 (Å³)":volume,"零点 (°)":settings[7]["值"],"RMSE (°)":fit["rmse"],
             "残差自由度":fit["dof"],"缩放条件数":fit["condition"]}
    if sigma:
        metrics["约化 χ²"]=fit["reduced_chi2"]
    out=[]
    for j,(idx,h,angle,u) in enumerate(rows):
        out.append({"反射号" if grid else "记录号":idx,"h":h[0],"k":h[1],"l":h[2],
                    "实测 2θ (°)":angle,"计算 2θ (°)":float(calc[j]),
                    "实测 − 计算 (°)":float(residual[j]),"u(2θ) (°)":u,
                    "偏差 / u":float(residual[j]/u) if u else None})
    if sigma and any(abs(r["偏差 / u"])>3 for r in out):
        warnings.append("有峰位偏差超过输入标准不确定度的 3 倍，已保留在拟合中。")
    summary=(f"{lattice.SYSTEMS[system]} · {len(rows)} 条反射 · V = {volume:.7g} Å³ · "
             f"2θ RMSE = {fit['rmse']:.5g}° · {'按 u(2θ) 加权' if sigma else '等权'}")
    return params,dict(summary=summary,warnings=warnings,rows=out,metrics=metrics,cell_refinement=fit)


def draw(fig,data,cfg):
    rows=data["rows"]
    x=[r["实测 2θ (°)"] for r in rows]
    diff=[r["实测 − 计算 (°)"] for r in rows]
    dy=[r["u(2θ) (°)"] for r in rows] if data["cell_refinement"]["weighted"] else None
    ax=fig.add_subplot(111)
    ax.axhline(0,lw=cfg["line"]*.7,color=".5",ls="--")
    ax.errorbar(x,diff,yerr=dy,fmt="o",color="k" if cfg["mono"] else "#0072B2",
                capsize=2,markersize=3,elinewidth=cfg["line"])
    ax.set_xlabel("实测 2θ (°)")
    ax.set_ylabel("实测 − 计算 (°)")
    if cfg["reverse"]:
        ax.invert_xaxis()
