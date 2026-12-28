"""Bind CIF coordination and displacement analysis to the research editor."""
from . import crystal_adp


def methods():
    from .research import Method, field
    sites = (
        field("center", "中心位点标签", "text", optional=True,
              help="多个标签用逗号分隔。留空使用首个位点。教学结构可选 Mg1 或 Mg1,Si1。"),
        field("element", "配位元素", "text", optional=True, help="例如 O。留空包含全部元素。"),
        field("radius", "邻位截断半径 (Å)", "number", 2.6, low=0, high=12),
        field("neighbors", "仅保留邻位编号", "text", optional=True,
              help="局部单中心适用。编号用逗号分隔，留空取半径内全部邻位。"),
    )
    appearance = (
        field("scope", "范围", "choice", "local", choices={"local":"局部配位","cell":"整体晶胞"}, group="视图"),
        field("probability", "概率水平", "choice", "50", choices={"50":"50%","99":"99%"}, group="视图"),
        field("polyhedra", "叠加配位多面体", "bool", True, group="视图"),
        field("direction", "观察晶向 [uvw]", "text", "001", group="视图",
              help="沿指定晶向观察时，请将旋转角设为零。"),
        *(field(key, title, "number", default, low=-180, high=180, group="视图") for key,title,default in
          [("yaw","水平旋转 (°)",28),("pitch","俯仰角 (°)",-19),("roll","画面旋转 (°)",0)]),
        field("zoom","放大倍率","number",1,low=.1,high=4,group="视图"),
    )
    bond = (
        field("bvs_preset", "键价参数", "choice", "none", group="键价和",
              choices={"none":"仅计算几何量","brese1991":"Brese 1991 · Mg²⁺、Na⁺、S⁶⁺ 与 O²⁻","manual":"自定义单一键型"}),
        field("r0","R₀ (Å)","number",optional=True, group="键价和"),
        field("b","b (Å)","number",optional=True, group="键价和"),
        field("source","文献与键型","text",optional=True, group="键价和"),
    )
    return {
        "adp_table": Method("各向异性位移参数表", (91,), (), run("adp_table"), None,
            "核对 CIF 位点、六分量和括号标准不确定度。缺失项不按零处理。",kind="structure"),
        "adp_ellipsoids": Method("位移椭球与配位", (45,78), sites+appearance,
            run("adp_ellipsoids"), draw, "设定配位壳层和概率水平，再核对图中位点与椭球。",kind="structure",template=False),
        "coordination_ivton": Method("配位多面体参数", (48,), sites+bond,
            run("coordination_ivton"), None, "先核对中心与邻位。只有键型与参数已确认时才能解释键价和。",kind="structure",template=False),
    }


def run(op):
    def execute(ctx, options):
        kw = dict(options)
        if op == "adp_ellipsoids":
            kw["camera"] = {k:kw.pop(k) for k in ("yaw","pitch","roll","zoom")}
            kw["probability"] = int(kw["probability"])
        _, data = crystal_adp.analyze(ctx.asset["content"], op, kw)
        data["axis"] = data.pop("method")
        if data.get("neighbors"):
            data["interaction"] = {"neighbors": data["neighbors"]}
        return data
    return execute


def draw(fig, data, cfg):
    ax = fig.add_subplot(111)
    crystal_adp.draw(ax, data, dpi=cfg["dpi"], monochrome=cfg["mono"],
                     transparent=bool(cfg.get("transparent")))
