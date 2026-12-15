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
