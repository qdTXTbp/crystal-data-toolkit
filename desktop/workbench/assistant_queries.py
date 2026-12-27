"""Deterministic handbook retrieval and a small, non-executing workflow grammar."""
import re
import unicodedata
from .handbook import CHAPTERS
from .lessons import LABS
from . import workflows
from .store import name

ALIASES = {
    "quantitation":"光谱定量 外标 重建 标准曲线 回收率 质控 pls1 交叉验证 rmsep",
    "start":"新手 入门 语言 安装 组件", "projects":"样品库 项目 版本 原件",
    "import":"导入 csv 列映射 大谱图 百万点 频谱区间", "sheets":"公式 工作表 行列", "plots":"制图 曲线 绘图",
    "spectra":"寻峰 找峰 峰距 阈值", "preprocessing":"去尖峰 尖峰 重采样 平滑 降噪 扣底 基线 sg asls snip",
    "fitting":"分峰 拟合 指数衰减 指数背景 残差候选 共享峰宽 fwhm rmse aic bic 置信区间 协方差 残差",
    "mapping":"面扫描 偏振拉曼 pca 聚类", "crystal":"cif 晶胞 原子",
    "section":"超胞 配位 切片 二面角", "xrd":"xrd 衍射 差值图",
    "phases":"多相 晶胞精修 gsas 物相", "gems":"宝石观察 折射率",
    "publication":"排版 出版 三线表 论文", "batch":"批处理 重试",
    "care":"备份 恢复 更新", "broadening":"仪器展宽 scherrer 晶粒",
    "microscopy":"显微 标尺", "bands":"吸收带 吸收窗口", "colorimetry":"色度 xyz 光源",
    "gem_report":"联合对照 跨技术", "workflows":"工作流 节点 断点",
    "groups":"工作流组 批量工作流", "reports":"报告模板 导出报告 实验报告 论文附表",
    "protection":"项目包 增量 快照 异常恢复 迁移 恢复草稿",
    "extensions":"插件 扩展管理 仪器解析 xlsx webassembly",
    "assistant":"科研助手 deepseek ollama 发送确认",
}
TERMS = [
    ("分组交叉验证","pls1 交叉验证 q2","同一实物的重复扫描不能分散到训练折与验证折。Q² 表示折外预测表现，仍需独立测试和本批质控。"),
    ("预测误差","rmsecv rmsep","RMSECV 取自交叉验证，RMSEP 取自独立测试集。请核对参考浓度单位、分组、误差上限和谱域。"),
    ("方法重建","外标重建 重建外标 端点偏差","把本地响应还原到同一空白尺度，按参考方法反算两端浓度。两端偏差在限值内时仍须独立质控通过，不能据此宣称等效。"),
    ("厂商结果对照","厂商对照 厂商结果","差值取本地预测减外部读数。核对测次、组分、单位、有效配对数量及容差。厂商读数并非独立真值。"),
    ("半高全宽 / FWHM","fwhm 半高全宽 半高宽","峰高一半处左右交点的横轴间距。检查横轴单位与背景，重叠峰宜对每个拟合分量分别读取。"),
    ("半高半宽 / HWHM","hwhm 半高半宽","从峰位到一侧半高交点的横轴距离。对称峰的半高半宽等于半高全宽的一半，非对称峰需分别读取左右两侧。"),
    ("RMSE","rmse 均方根误差","残差平方平均值的平方根，单位与强度一致。比较同一区间和同一强度尺度，另看残差有无系统偏差。"),
    ("AIC / BIC","aic bic","在拟合同一组观测、同一误差模型时比较候选模型，较小者优先。检查自由度、约束和相关性后再决定峰数。"),
    ("指数衰减背景","指数衰减 指数背景","A exp[−k(x−x₀)]，x₀ 是区间内最小采样坐标。A 和 k 均非负，无常数项。适用于沿横轴递增方向衰减的背景。"),
    ("残差候选峰","残差候选 补峰","指数背景自动拟合可能按结构化残差补一个候选。需核对原谱、重复测量和背景模型，BIC 降低不能证明新峰存在。"),
    ("大谱图区间统计","大谱图 百万点","统计使用区间内的全部实测点，按横轴升序进行有符号梯形积分。未扣背景，区间最大值位置也不等于拟合峰位。"),
    ("共享半高全宽","共享峰宽 共享半高宽 共享半高全宽","多个峰共用一个半高全宽参数。仅在展宽机制可比时使用，并用未共享的拟合检查残差。"),
    ("阈值与峰距","阈值 峰距","阈值以百分数填写。降低阈值会引入更多弱峰和噪声。最小峰距使用横轴单位，设得过大会漏掉近邻峰。"),
    ("SG 窗口","sg 平滑 窗口点数","窗口取奇数个点。先试较小窗口，比较处理前后的峰位与半高全宽。采样不均时先检查是否需要重采样。"),
    ("背景与基线","基线 扣底 asls snip","线性基线适合缓慢变化的背景。AsLS 通过不对称权重迭代估计背景。对照原谱，检查宽峰有没有被扣掉。"),
    ("尖峰","尖峰","先标记谱中孤立的窄突变，用重复采集核对。确认是伪信号后只在派生谱修复，保留原件。"),
    ("晶胞精修","晶胞精修","先核对波长、零点和反射指派，再查看残差和参数不确定度。多相重叠区需单独复核。"),
]


def clean(text):
    return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",text).casefold())


def query(body):
    return unicodedata.normalize("NFKC",name(body.get("query"),"问题",300)).casefold()


def search(body):
    q=clean(query(body))
    terms=[dict(title=t,text=s) for t,w,s in TERMS if any(k in q for k in w.split())]
    hits=[]
    grams={q[i:i+2] for i in range(len(q)-1)}
    def score(label):
        label=clean(label)
        return sum(k in label for k in grams)+(6 if len(q)>1 and q in label else 0)
    for ch in CHAPTERS:
        key=ch["key"]
        topics=ch["topics"]
        def relevance(t):
            return 3*score(t["title"])+score(t["text"])
        best=max(topics,key=relevance)
        bonus=max((len(w) for w in ALIASES.get(key,"").split() if w in q),default=0)
        # Broad actions (fit, import) can occur inside a more specific domain question.
        if key=="fitting" and "拟合" in q and re.search("多相|晶胞精修|物相|gsas",q):
            bonus=0
        rank=20*bonus+3*score(ch["title"])+score(ch["entry"])+relevance(best)
        if rank:
            hits.append((rank,dict(key=key,title=ch["title"],entry=ch["entry"],topic=best,
                              lessons=[v["title"] for v in LABS if v["chapter"]==key])))
    hits.sort(key=lambda h:-h[0])
    return dict(terms=terms,hits=[v for _,v in hits[:3]])


def _channel(q, body, kind):
    chosen = body.get("channel", 0)
    if type(chosen) is not int or chosen < 0:
        raise ValueError("请选择有效的原谱通道。")
    if "通道" in q:
        match = re.search(r"第\s*([0-9]+)\s*个?\s*通道|通道\s*([0-9]+)(?![0-9.])", q)
        if (kind not in (*workflows.SPECTRA, "xrd") or not match or q.count("通道") != 1
                or re.match(r"\s*(?:和|与|及|至|到|、|,|[-–—~])\s*(?:第\s*)?[0-9]", q[match.end():])):
            raise ValueError("请仅指定一个光谱通道，例如第 2 通道。")
        declared = int(match[1] or match[2]) - 1
        if declared < 0 or "channel" in body and chosen != declared:
            raise ValueError("输入的通道编号与选择不符，通道编号从 1 开始。")
        chosen = declared
    return chosen


def draft(kind,body):
    q=re.sub(r"伪\s+voigt","伪voigt",query(body)).replace("半高宽","半高全宽")
    if kind not in workflows.OPS:
        raise ValueError("请先选择可用于工作流的原件。")
    if re.search(r"不|跳过|禁止|排除|取消|删除|不要|仅仅|鉴定|产地|天然|定量|精修|非对称|(?<!伪)voigt",q):
        raise ValueError("请只列出要执行的步骤。复杂约束和专业判定需在专用工具中复核。")
    def pick(key,pairs):
        found=[value for value,pat in pairs if re.search(pat,q)]
        if len(found)>1:
            raise ValueError(f"{key} 存在多个选项，请只保留一个。")
        return found[0] if found else None
    def numeric(label,integer=False):
        if label not in q:
            return None
        values=re.findall(label+r"\s*(?:为|=|:)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?![.\de])",q)
        if len(values)!=1 or q.count(label)!=1 or (integer and not values[0].isdigit()):
            raise ValueError(f"请在{label}后填写一个有效数值。")
        return int(values[0]) if integer else float(values[0])
    def compact(**opts):
        return {k:v for k,v in opts.items() if v is not None}
    nodes=[]
    def add(op,opts=None,parent="quality"):
        nodes.append({"op":op,"from":parent,"options":opts or {}})
    add("quality",parent="source")
    smooth=pick("平滑",[("sg","sg|savitzky"),("mean","移动平均"),("median","中值"),("haar","小波")])
    background=pick("拟合背景",[("exponential",r"指数(?:衰减)?\s*背景|exponential"),
                                ("linear",r"线性\s*背景"),("const",r"常数\s*背景"),("none",r"无\s*背景")])
    if re.search(r"指数|衰减",q) and background!="exponential":
        raise ValueError("请明确写出指数衰减背景，并指定拟合步骤。")
    if background and not re.search("拟合|分峰",q):
        raise ValueError("请明确指定拟合步骤。")
    baseline=pick("基线",[("linear",r"线性(?!\s*背景)"),("asls","asls"),("snip","snip"),("adaptive","自适应"),("poly","多项式")])
    norm=pick("归一化",[("max","最大值"),("area","面积归一"),("l2","l2")])
    spikes=pick("尖峰",[("repair",r"去尖峰|修复尖峰|尖峰修复"),("mark",r"标记尖峰|尖峰标记")])
    if not re.search("分峰|拟合",q) and re.search("峰数|高斯|洛伦兹|voigt",q):
        raise ValueError("请明确指定拟合步骤。")
    if "尖峰" in q and not spikes:
        spikes="mark"
    if "窗口" in q and smooth=="haar":
        raise ValueError("小波降噪不使用窗口点数。")
    if re.search(r"线性(?!\s*背景)",q) and not re.search("基线|扣底|扣背景",q):
        raise ValueError("请明确写出线性基线或线性扣底。")
    window=numeric("窗口",True)
    if (window is not None or "平滑" in q) and not smooth:
        raise ValueError("请指定平滑方法，例如 SG 平滑窗口 7。")
    if ("归一" in q and not norm) or (re.search("基线|扣底",q) and not baseline):
        raise ValueError("请指定基线或归一化方法，例如线性扣底、最大值归一化。")
    pre=compact(smooth=smooth,window=window,baseline=baseline,normalize=norm,spikes=spikes)
    if pre or "预处理" in q:
        add("preprocess",pre)
    parent="preprocess" if len(nodes)>1 else "quality"
    common=compact(threshold=numeric("阈值"),distance=numeric("峰距"))
    fit=re.search("分峰|拟合",q)
    peak_request = re.search("找峰|寻峰|峰表", q)
    if peak_request and fit and (peak_request.start() > fit.start() or re.search("并行|分别|独立", q)):
        raise ValueError("草稿支持先寻峰再复核拟合。其他连接方式请在工作流编辑器设置。")
    if peak_request or (common and not fit):
        add("peaks",common,parent)
        parent = "peaks"
        common = {}  # Peak review supplies the fit seeds. Search settings belong to peaks alone.
    limits={}
    if "区间" in q:
        pairs=re.findall(r"区间\s*([+-]?\d+(?:\.\d+)?)\s*(?:到|至|[-–—~])\s*([+-]?\d+(?:\.\d+)?)",q)
        if len(pairs)!=1 or q.count("区间")!=1:
            raise ValueError("请给出一个明确区间，例如拟合区间 450–480。")
        limits=dict(zip(("lo","hi"),map(float,pairs[0])))
    if fit:
        shape=pick("峰型",[("gaussian","高斯"),("lorentzian","洛伦兹"),("pseudo_voigt","伪voigt")])
        add("fit",compact(**common,**limits,shape=shape,background=background,max_peaks=numeric("峰数",True)),parent)
    if "晶胞" in q:
        add("cell")
    if re.search("独立位点|原子位点|分数坐标|占位",q):
        add("sites")
    if re.search("模拟|衍射|波长",q):
        if re.search(r"波长\s*[\d.]+\s*nm",q):
            raise ValueError("请先把衍射波长换算成 Å。")
        add("simulate",compact(**limits,wavelength=numeric("波长"),fwhm=numeric("半高全宽")))
    if re.search("宝石|观察|折射率",q):
        add("gem")
    if len(nodes)==1 or any(n["op"] not in workflows.OPS[kind] for n in nodes[1:]):
        raise ValueError("未识别匹配当前原件的分析步骤，请按示例改写。")
    if ("区间" in q and nodes[-1]["op"] not in ("fit","simulate")) or re.search("共享|固定|约束|重采样|插值|导数|指定峰",q):
        raise ValueError("草稿不支持该参数，请在对应专业分析工具中设置。")
    spec=dict(schema=1,kind=kind,channel=_channel(q,body,kind),nodes=nodes)
    if re.search("报告|附表|导出|pdf|word|docx|latex|html",q):
        typ=pick("报告",[("comparison","对照"),("supplement","附表"),("experiment","实验报告")])
        formats=["html"]+[k for k,pat in [("pdf","pdf"),("docx","word|docx"),("tex","latex")] if re.search(pat,q)]
        spec.update(schema=2,output=[
            {"op":"layout","from":nodes[-1]["op"],"options":{}},
            {"op":"report","from":"layout","options":{"kind":typ or "experiment"}},
            {"op":"export","from":"report","options":{"formats":formats}}])
    return workflows.validate(spec)
