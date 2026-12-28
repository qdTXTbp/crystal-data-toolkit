"""Offline teaching files shared by the release and optional learning materials."""

# Synthetic figures use the same source files as the interactive walks.
# The one public reference includes its original COD 1527410 notice.
PAPER_INPUTS = (
    "silicon.cif", "堇青石.cif", "phase-4.cif", "phase-5.cif", "synthetic-xrd.csv",
    "ternary.csv", "micro.png", "grid.csv", "point-1.csv", "point-2.csv", "scan.csv",
    "synthetic-raman.csv", "synthetic-transmittance.csv",
    *(f"angle-{angle}.csv" for angle in range(0, 360, 30)),
    "00-空白.csv", "01-标准1.csv", "02-标准2.csv", "03-标准3.csv", "04-标准4.5.csv",
    "05-标准6.csv", "06-质控4.csv", "07-未知.csv",
)

FILES = (
    "宝石双表-合成练习.xlsx",
    "采集回执/1-running.json", "采集回执/2-timeout.json", "采集回执/3-completed.json",
    "采集回执/4-failed.json",
    "GSAS-合成原谱.csv", "GSAS-计算对照.csv", "GSAS-精修示意.cif",
    "仪器方法-原始.csv", "仪器方法-调整.csv", "厂商对照-教学.csv", "厂商对照-异常.xml",
    "重建外标-教学.csv", "重建外标-超限.xml", "报告模板-峰位.csv", "报告模板-宝石.xml",
    "参考校正-教学.csv", "参考校正-异常.csv", "SPC-吸收变化.spc", "OPUS-间隔采集.0",
    "JASCO-合成样品.jws", "JASCO-合成参考.jrs",
    "OPUS-趋势理想值.csv", "JCAMP-三谱块.jdx", "JCAMP-差分重复.dx", "XYDATA-双通道.csv",
    "红外-数据点表.dpt", "仪器状态/01-空闲.json", "仪器状态/02-忙碌.json", "仪器状态/03-故障.json",
    "仪器状态/04-离线.json", "仪器状态/05-未知.json", "仪器状态/06-型号不符.json",
    "外标复用/qc_A.csv", "外标复用/qc_B.csv", "外标复用/qc_edge.csv", "外标复用/u_A.csv",
    "外标复用/u_B.csv", "外标复用/u_high.csv", "整批定量/QC2.csv", "整批定量/QC5.csv",
    "整批定量/U35.csv", "整批定量/QC2_fail.csv", "整批定量/U425.csv",
    *("科研制图/精修/"+name for name in ("Al.cif", "Ni.cif", "raw.csv", "README.txt")),
    *("科研制图/光谱/"+n for n in ("发射光谱.csv","LIBS光谱.csv","穆斯堡尔双峰.csv")),
    "科研制图/高压/README.txt", "科研制图/高压/pressure-volume.csv", "科研制图/高压/strain-cells.csv",
    "科研制图/同位素/README.txt", "科研制图/同位素/tw-zirconolite.csv", "科研制图/同位素/luhf-garnet.csv",
    "科研制图/采样底图.csv", "科研制图/TAS-主量氧化物.csv",
    "科研制图/体数据/倒易强度.csv", "科研制图/体数据/光谱体.csv", "科研制图/体数据/光谱体参考谱.csv",
    "科研制图/分层采样.csv", "科研制图/颜色配对.csv",
    "科研制图/配位与位移椭球.cif",
    *("科研制图/模式/"+n for n in ("01-母相-I4mmm.cif","02-室温-Pc.cif","03-中间相-P4mbm.cif")),
    "科研制图/钻石磷光.csv", "科研制图/微量元素筛选.csv",
    "科研制图/影像/珍珠观察.csv", "科研制图/影像/参考显微图.png", "科研制图/影像/README.txt",
    *(f"科研制图/影像/P{id:02d}-{point}.png" for id in range(1,5) for point in "AB"),
    *(f"科研制图/影像/{key}-{suffix}.png" for key in ("P01-A","P02-B") for suffix in ("XR","CT")),
    *("论文制图/"+name for name in PAPER_INPUTS))

TASKS = (
    ("research", "从钻石磷光.csv 开始，按体色与磷光统计有效观测。精修练习请先读对应说明。",
     "Start with the phosphorescence table. Read the calibration notes before running refinement."),
    ("paper", "按《论文制图实操》从硅晶体位点表起步。堇青石为公开结构 COD 1527410，其余为教学文件。",
     "Follow the publication walkthrough, starting with silicon sites. Cordierite is COD 1527410. Other files are teaching examples."),
    ("xlsx", "按普通表格导入两张工作表，按同一编号核对折射率与相对密度。",
     "Import both sheets as tables and match refractive indices with relative density by sample ID."),
    ("gsas", "将三份文件放入同一样品，在「GSAS-II 交换」核对两相质量分数的单位。",
     "Import the three files into one sample. In GSAS-II exchange, check the mass fraction units for both phases."),
    ("spc", "从五帧练习谱选择子谱，核对坐标后导出全序列。",
     "For subspectrum selection and full-series export, pick a subspectrum from five practice frames, verify coordinates, then export the full series."),
    ("opus", "在六帧红外练习中使用序列趋势核对采集间隔。",
     "To practice acquisition-interval checks, use sequence trends in six infrared practice frames to verify the acquisition interval."),
    ("jcamp", "从 JCAMP-DX 多谱块选一块，核对横轴方向后单独导出。",
     "To practice block selection, axis direction check, and single export, choose one JCAMP-DX block, verify the horizontal axis direction, then export it alone."),
    ("jasco", "核对样品束 10 和参考束 9，使用逐点校正计算 600 nm 处的透过率。",
     "Match sample beam 10 with reference beam 9 and verify transmittance at 600 nm on the original grid."),
    ("qc", "在整批定量中使用已存线性外标，核对质控失败时未知样是否停止报告浓度。",
     "For whole-batch quantification QC practice, use the saved linear external standard to verify that unknown samples report no concentration when QC fails."),
)

def source_root():
    from pathlib import Path
    import sys
    # In a portable or installed build the server lives in CrystalServer/.
    base = (Path(sys.executable).resolve().parents[1] if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1])
    return base / "docs" / "示例工程"


def install(folder, check):
    """Copy only named distribution assets. Do not enumerate the user's examples."""
    from hashlib import sha256
    source = source_root()
    target = folder / "示例工程"
    target.mkdir()
    lines = ["教学练习 · Practice examples", "仅供学习。请在副本中练习。Use a copy for practice.", ""]
    for index, (key, cn, en) in enumerate(TASKS, 1):
        prefix = {"research":"科研制图/", "paper":"论文制图/", "xlsx":"宝石双表", "qc":"整批定量/", "gsas":"GSAS-", "spc":"SPC-",
                  "opus":"OPUS-", "jcamp":"JCAMP-", "jasco":"JASCO-"}[key]
        lines.extend([f"{index}. {cn}", en, *["    "+n for n in FILES if n.startswith(prefix)], ""])
    lines.append("文件摘要 · SHA-256")
    for name in FILES:
        check()
        file = source/name
        if (not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(source.resolve())
                or file.stat().st_size > 8 * 1024 * 1024):
            raise ValueError(f"随附练习文件无效，请核对安装目录中的 {name}。")
        payload = file.read_bytes()
        dest = target/name
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as stream:
            stream.write(payload)
        lines.append(f"{sha256(payload).hexdigest()}  {name}")
    (target/"练习索引.txt").write_text("\n".join(lines)+"\n", encoding="utf-8-sig")
