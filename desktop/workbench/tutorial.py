"""Self-contained teaching datasets. Never look up user files."""
import math
from . import analysis,gemology


def create(store,kind):
    titles={"raman":"拉曼峰表","xrd":"晶胞与衍射","gem":"宝石性质对照"}
    if kind not in titles:
        raise ValueError("未知示例。")
    project=store.create("教学示例 · "+titles[kind])["id"]
    if kind=="raman":
        rows=["Raman shift,Intensity"]
        for n in range(801):
            x=300+.5*n
            y=12+.01*x+100*math.exp(-((x-464)/6)**2)+35*math.exp(-((x-608)/8)**2)
            rows.append(f"{x},{y}")
        asset=store.import_file(project,"合成拉曼.csv","raman","\n".join(rows).encode(),
                                conditions={"intensity_unit":"a.u.","point":"P1","laser_nm":532})
        result=store.calculate(project,asset["id"],"peaks",{"baseline":"linear"})
    elif kind=="xrd":
        cif="""data_demo
_cell_length_a 5.431
_cell_length_b 5.431
_cell_length_c 5.431
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
_space_group_symop_operation_xyz 'x,y,z'
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si1 0 0 0
Si2 0 .5 .5
Si3 .5 0 .5
Si4 .5 .5 0
Si5 .25 .25 .25
Si6 .25 .75 .75
Si7 .75 .25 .75
Si8 .75 .75 .25
"""
        crystal=store.import_file(project,"教学晶胞.cif","structure",cif.encode())["id"]
        store.calculate(project,crystal,"cell",{})
        sim=store.calculate(project,crystal,"simulate",{})["data"]["series"][0]
        sim=sim.get("native",sim)
        data="2theta,I\n"+"".join(f"{x+.08},{y}\n" for x,y in zip(sim["x"],sim["y"]))
        powder=store.import_file(project,"合成偏移谱.csv","xrd",data.encode())["id"]
        result=store.calculate(project,crystal,"compare",{"measured":powder})
    else:
        items=[]
        for i,value in enumerate(("2.65","2.64","2.66"),1):
            payload=gemology.snapshot({"观察者":"教学示例","测点":"P1","测次":str(i),
                                      "相对密度":value,"密度测法":"模拟读数","备注":"合成数据，不用于鉴定"})
            item=store.import_file(project,f"合成观察-{i}.json","gem",payload)
            store.calculate(project,item["id"],"gem",{})
            items.append({"project":project,"id":item["id"]})
        result=store.calculate(project,items[0]["id"],"contrast",{"items":items,"field":"相对密度"})
    with store.connect() as db:
        db.execute("INSERT INTO tutorials(project,result,kind,step) VALUES(?,?,?,1)",
                   (project,result["id"],kind))
    return progress(store,project)


def progress(store, project, step=None):
    with store.connect() as db:
        if step is not None:
            if type(step) is not int or not 1 <= step <= 3:
                raise ValueError("教学步骤无效。")
            if not db.execute("UPDATE tutorials SET step=? WHERE project=?", (step,project)).rowcount:
                raise ValueError("未找到教学记录。")
        row = db.execute("""SELECT t.*, r.asset, EXISTS(
            SELECT 1 FROM output_results l JOIN outputs o ON o.id=l.output
            WHERE l.result=t.result AND o.project=t.project AND o.kind='publication'
        ) AS exported FROM tutorials t JOIN results r ON r.id=t.result AND r.project=t.project
        WHERE t.project=?""", (project,)).fetchone()
        if row:
            return {**dict(row), "exported":bool(row["exported"])}


def handle(store, body):
    action = body.get("action","create")
    if action == "step":
        if body.get("step") is None:
            raise ValueError("缺少教学步骤。")
        return progress(store,body["project"],body["step"])
    if action == "start":
        with store.connect() as db:
            last = db.execute("SELECT project FROM tutorials WHERE kind=? ORDER BY rowid DESC LIMIT 1",
                              (body["kind"],)).fetchone()
        if last:
            return progress(store,last["project"])
    elif action != "create":
        raise ValueError("未知教学操作。")
    return create(store,body["kind"])


def width_tables():
    """Synthetic diffraction widths. Gaussian instrumental, size and strain terms."""
    def instrument(t):
        return math.sqrt(.004*t*t-.002*t+.006)
    standard=["two_theta_deg,instrument_fwhm_deg"]
    for a in (15,25,35,45,60,75,90,110):
        standard.append(f"{a},{instrument(math.tan(math.radians(a/2))):.12f}")
    sample=["two_theta_deg,observed_fwhm_deg,instrument_fwhm_deg"]
    for a in range(20,91,10):
        theta=math.radians(a/2)
        inst=instrument(math.tan(theta))
        size=math.degrees(.9*1.5406/(800*math.cos(theta)))
        strain=math.degrees(4*.002*math.tan(theta))
        sample.append(f"{a},{math.hypot(inst,size,strain):.12f},{inst:.12f}")
    return {filename:("\n".join(lines)+"\n").encode() for filename,lines in
            [("合成标准峰宽.csv",standard),("合成样品峰宽.csv",sample)]}


def scale_target():
    """Pixel-centred fiducials for the planar calibration exercise."""
    from io import BytesIO
    from PIL import Image,ImageDraw,ImageFont
    image=Image.new("RGB",(600,400),"#0D2A50")
    draw=ImageDraw.Draw(image)
    for x in range(0,600,20):
        draw.line((x,0,x,400),fill="#163760")
    for y in range(0,400,20):
        draw.line((0,y,600,y),fill="#163760")
    font=ImageFont.load_default(size=19)
    for y,left,right,color,caption in [(340,100,300,"white","100 um"),(130,150,390,"#FFCC5E",None)]:
        draw.line((left,y,right,y),width=3,fill=color)
        for x in (left,right):
            draw.ellipse((x-10,y-10,x+10,y+10),outline=color,width=2)
            draw.line((x,y-17,x,y+17),fill=color)
            draw.line((x-17,y,x+17,y),fill=color)
        if caption:
            draw.text(((left+right)/2, y-30),caption,anchor="mm",fill=color,font=font)
        else:
            for x,letter in ((left,"A"),(right,"B")):
                draw.text((x,y-30),letter,anchor="mm",fill=color,font=font)
    draw.text((16,12),"SYNTHETIC  /  01",fill="#A3CAFF",font=font)
    out=BytesIO()
    image.save(out,"PNG")
    return out.getvalue()


def transmission():
    lines=["wavelength_nm,transmission_percent"]
    for x in range(400,751):
        a=.1+.6*max(0,1-abs(x-460)/30)+.3*max(0,1-abs(x-620)/50)
        lines.append(f"{x},{100*10**(-a):.12g}")
    return ("\n".join(lines)+"\n").encode()


def gem_exercise(store,project,key):
    if key=="micrometer":
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory(dir=store.path.parent) as folder:
            path=Path(folder)/"合成标尺.png"
            path.write_bytes(scale_target())
            raw=gemology.snapshot({"测点":"P2","备注":"合成显微标尺练习"},path)
        asset=store.import_file(project,"标尺练习.json","gem",raw)["id"]
        store.calculate(project,asset,"gem",{})
    else:
        asset=store.import_file(project,"合成透过率.csv","uvvis",transmission(),
            conditions={"intensity_unit":"%T","point":"P2","path_mm":1})["id"]
        store.calculate(project,asset,"absorption",dict(unit="percent"))
    return asset


def group_samples():
    for i,center in enumerate((464,466),1):
        rows=["Shift,Signal"]
        for j in range(301):
            x=430+j/4
            y=5+100*math.exp(-((x-center)/3)**2)
            rows.append(f"{x},{y}")
        yield f"窗口对照-{i}.csv","\n".join(rows).encode()


def paired(store,project):
    ids=[]
    for state,sg,b in [("前",2.65,0),("后",2.67,.002)]:
        payload=gemology.snapshot({"测点":"P4","测量方向":"平行","处理状态":state,"相对密度":sg,
                   "密度测法":"合成静水法读数","双折射实测值":b,"折射率测量条件":"合成 D 线读数"})
        ids.append(store.import_file(project,f"联合{state}观察.json","gem",payload)["id"])
    for state,factor in [("前",1),("后",2)]:
        raw="x,y\n"+"".join(f"{x},{factor*(1+max(0,6-abs(x-464)))}\n" for x in range(450,481))
        store.import_file(project,f"联合{state}拉曼.csv","raman",raw.encode(),conditions={
            "point":"P4","direction":"平行","treatment":state,"laser_nm":532,"intensity_unit":"counts"})
    return ids[0]


def neutral_filter():
    return ("wavelength_nm,transmission_percent\n"+"".join(f"{n},50\n" for n in range(360,831))).encode()
