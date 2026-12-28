"""Official resources exposed in the reference desk. No user-defined endpoints."""
from urllib.parse import urlsplit, urlencode
import re

from .reference_cards523 import LESSONS

# key, group, label, searchable terms, official landing page, additional official hosts.
_RECORDS = [
    ("gia", "gem", "GIA 宝石百科", "宝石 品质 颜色 净度 gemstone", "www.gia.edu/gem-encyclopedia", "gia.edu"),
    ("gg", "gem", "Gems & Gemology", "GIA 论文 包裹体 致色 处理", "www.gia.edu/gems-gemology", "gia.edu"),
    ("gemdat", "gem", "Gemdat", "折射率 双折射率 相对密度 光性 RI", "www.gemdat.org/", "gemdat.org"),
    ("mindat", "gem", "Mindat", "矿物 化学式 产地 照片 locality", "www.mindat.org/", "mindat.org"),
    ("rruff", "gem", "RRUFF", "拉曼 红外 衍射 成分 光谱 Raman FTIR XRD", "www.rruff.net/", "rruff.net rruff.info www.rruff.info"),
    ("handbook", "gem", "Handbook of Mineralogy", "MSA 矿物学手册 性质 PDF", "msaweb.org/handbook/", "www.handbookofmineralogy.org handbookofmineralogy.org"),
    ("ima", "gem", "IMA 矿物名录", "矿物种 异名 命名 CNMNC", "www.rruff.net/ima-mineral-list/", "rruff.net rruff.info www.rruff.info"),
    ("gema", "gem", "Gem-A · The Journal of Gemmology", "论文 合成 处理 产地 检测", "gem-a.com/publications/jog-archive/", "www.gem-a.com"),
    ("nimrf", "gem", "国家岩矿化石标本资源库", "国内 境内 标本 矿物 岩石 化石 国家平台", "bm.cugb.edu.cn/nimrf/", "www.nimrf.net.cn nimrf.net.cn cugbzb.nimrf.net.cn"),
    ("cugb_gem", "gem", "珠宝玉石资源库", "国内 境内 宝石 玉石 珠宝 标本 中国地质大学（北京）", "cugbzb.nimrf.net.cn/gemstone-portal", ""),
    ("jogg", "gem", "宝石和宝石学杂志", "国内 境内 宝石学 期刊 论文 高级检索 中国地质大学（武汉）", "jogg.cug.edu.cn/cn/to_advance_search", ""),
    ("cod", "crystal", "COD", "Crystallography Open Database 开放晶体结构 晶胞 CIF", "www.crystallography.net/cod/", "crystallography.net"),
    ("heas", "crystal", "HEAS 材料数据库", "国内 境内 材料 计算晶体结构 Materials Project Alexandria CIF", "heas.labs.gt.ac.cn/cn/query", ""),
    ("amcsd", "crystal", "AMCSD", "美国矿物学家 晶体结构 坐标 精修 CIF", "www.rruff.net/amcsd/", "rruff.net rruff.info www.rruff.info"),
    ("bilbao", "crystal", "Bilbao Crystallographic Server", "空间群 Wyckoff 群子群 对称性", "www.cryst.ehu.es/", "cryst.ehu.es www.cryst.ehu.eus cryst.ehu.eus"),
    ("iucr", "crystal", "IUCr", "国际晶体学联合会 CIF 标准 数据库导航", "www.iucr.org/what-we-do/digital-standards/data/databases", "iucr.org dictionary.iucr.org journals.iucr.org"),
    ("icsd", "crystal", "ICSD", "无机 晶体结构 结构校审", "icsd.products.fiz-karlsruhe.de/", "icsd.fiz-karlsruhe.de"),
    ("ccdc", "crystal", "CCDC Access Structures", "CSD ICSD CIF 单条 结构号 DOI", "www.ccdc.cam.ac.uk/structures/", "ccdc.cam.ac.uk"),
    ("icdd", "crystal", "ICDD · PDF", "粉末衍射 物相 标准卡片 XRD", "www.icdd.com/", "icdd.com"),
    ("materials_project", "crystal", "Materials Project", "MP 材料 结构 带隙 弹性 相稳定性", "materialsproject.org/", "www.materialsproject.org optimade.materialsproject.org"),
    ("oqmd", "crystal", "OQMD", "DFT 形成能 相图 相稳定性", "oqmd.org/", "www.oqmd.org"),
    ("nomad", "crystal", "NOMAD", "材料 计算 数据归档", "nomad-lab.eu/", "www.nomad-lab.eu"),
    ("aflow", "crystal", "AFLOW", "高通量 结构原型 计算", "aflow.org/", "www.aflow.org"),
    ("optimade", "crystal", "COD · OPTIMADE", "COD 材料结构 化学式 OPTIMADE 开放标准", "www.optimade.org/", "optimade.org www.crystallography.net crystallography.net"),
    ("pubchem", "chem", "PubChem", "化合物 分子结构 物性 化学式 CID InChIKey", "pubchem.ncbi.nlm.nih.gov/", ""),
    ("nist", "chem", "NIST Chemistry WebBook", "热化学 红外 IR 质谱 UV-Vis 光谱 色谱 CAS", "webbook.nist.gov/chemistry/", ""),
    ("cas", "chem", "CAS Common Chemistry", "登记号 CAS RN 化学物质", "commonchemistry.cas.org/", ""),
    ("chemspider", "chem", "ChemSpider", "结构 物性 交叉核对", "www.chemspider.com/", "chemspider.com"),
    ("sdbs", "chem", "SDBS", "有机物 红外 质谱 核磁 NMR IR", "sdbs.db.aist.go.jp/", ""),
    ("usgs", "chem", "USGS Spectral Library", "矿物 岩石 反射光谱 实测 样品", "www.usgs.gov/labs/spectroscopy-lab/usgs-spectral-library", "usgs.gov pubs.usgs.gov www.sciencebase.gov sciencebase.gov crustal.usgs.gov"),
    ("refractiveindex", "chem", "RefractiveIndex.INFO", "折射率 消光系数 光学常数 色散 n k 波长", "refractiveindex.info/", "www.refractiveindex.info"),
    ("scifinder", "chem", "CAS SciFinder", "文献 物质 反应 合成路线", "www.cas.org/solutions/cas-scifinder-discovery-platform", "scifinder.cas.org scifinder-n.cas.org accounts.cas.org"),
    ("reaxys", "chem", "Reaxys", "化学反应 实验条件 物性 文献", "www.reaxys.com/", "reaxys.com www.elsevier.com id.elsevier.com"),
]
OPTIMADE = frozenset({"optimade", "materials_project", "oqmd", "nomad", "aflow"})
JOURNALS = {"gg": "0016-626X", "gema": "1355-4565"}
DIRECT = {**dict.fromkeys(OPTIMADE, "optimade"), **dict.fromkeys(JOURNALS, "crossref"),
          "cod": "cod", "heas": "heas", "pubchem": "compound", "refractiveindex": "optics", "rruff": "local"}
ACCESS = {**dict.fromkeys(("scifinder", "reaxys", "icdd", "icsd"), "subscription"),
          **dict.fromkeys(("ccdc", "gema", "mindat", "materials_project", "chemspider", "cas"), "partial")}

DIRECTORY = {
    k: dict(id=k, group=group, title=label, terms=terms, url="https://" + base,
            hosts=list(dict.fromkeys([base.split("/")[0], *more.split()])),
            mode=DIRECT.get(k, "reader"), access=ACCESS.get(k, "site"))
    for k, group, label, terms, base, more in _RECORDS
}
if DIRECTORY.keys() != LESSONS.keys() or len(DIRECTORY) != len(_RECORDS):
    raise RuntimeError("Reference lesson and source lists do not match")


def official_url(source, url):
    """Never let an API result pick a host, protocol or local file."""
    if not isinstance(url, str) or len(url) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        u = urlsplit(url)
        return (u.scheme == "https" and u.hostname in DIRECTORY[source]["hosts"] and
                u.username is None and u.password is None and u.port in (None, 443) and
                u.netloc.lower() in (u.hostname, u.hostname + ":443"))
    except (ValueError, KeyError):
        return False


def reader_url(source, query):
    # Use stable name/ID search entry points where a public request is documented.
    # Other sites receive no term from us. The reader displays a copyable query.
    if source == "nist" and query:
        key = "ID" if re.fullmatch(r"[0-9]{2,7}-[0-9]{2}-[0-9]", query) else "Name"
        value = "C" + query.replace("-", "") if key == "ID" else query
        return "https://webbook.nist.gov/cgi/cbook.cgi?" + urlencode({key: value, "Units": "SI"})
    if source == "pubchem" and query.isascii() and query.isdigit() and len(query) <= 12:
        return "https://pubchem.ncbi.nlm.nih.gov/compound/" + query
    if source == "cod" and re.fullmatch(r"[0-9]{7}", query):
        return "https://www.crystallography.net/cod/" + query + ".html"
    return DIRECTORY[source]["url"]
