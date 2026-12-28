"""Offline document checks for the Windows build and candidate verifier."""
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import quote, unquote

from . import learning_docs

ROOT = Path(__file__).resolve().parents[1]
BOOK = "说明书与实操课程"
RECEIPT = ROOT/"packaging"/"handbook.json"
SOURCE = "https://github.com/qdTXTbp/crystal-data-toolkit/blob/v5.2.3/desktop/"
LINK = re.compile(r"\[([^\]\n]*)\]\(([^)\n]+)\)")


def fingerprint(pdf):
    """Bind the exact PDF to the print layout and source text, independent of checkout CRLF."""
    return dict(html_sha256=sha256(learning_docs.html()).hexdigest(),
                pdf_sha256=sha256(pdf).hexdigest(), pages=1+len(learning_docs.page_plan()),
                chapters=len(learning_docs.CHAPTERS), lessons=len(learning_docs.LABS))


def validate_handbook(folder):
    for name, expected in (("专业使用说明书.md", learning_docs.markdown()),
                           ("工具实操课程.md", learning_docs.markdown(True)),
                           (BOOK+".html", learning_docs.html().decode())):
        if (folder/name).read_text("utf-8") != expected:
            raise ValueError(f"离线手册与应用内容不同步，请重新生成 {name}")
    data = (folder/(BOOK+".pdf")).read_bytes()
    if (not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF")
            or fingerprint(data) != json.loads(RECEIPT.read_text("utf8"))):
        raise ValueError("印刷手册与已核验版或当前课程不同步，请重新打印并核验 PDF。")


def target(doc, href, bundled, root=ROOT):
    name = unquote(href.partition("#")[0], errors="strict")
    if (not name or name.startswith("/") or "\\" in name or ":" in name
            or any(ord(c) < 32 or c in '<>"|?*' for c in name)
            or any(s not in (".", "..") and s.endswith((".", " ")) for s in name.split("/"))):
        raise ValueError(f"{doc} 含无效文档路径")
    dest = posixpath.normpath(posixpath.join("docs", posixpath.dirname(doc), name))
    if dest == ".." or dest.startswith("../"):
        raise ValueError(f"{doc} 的链接超出源码范围")
    # A link to a teaching folder is local only if its files are explicitly bundled.
    if dest.startswith("docs/") and (dest[5:] in bundled or
            dest.startswith("docs/示例工程/") and any(f.startswith(dest[5:]+"/") for f in bundled)):
        return dest[5:], None
    directory, _, leaf = dest.partition("/")
    if ((directory not in {"docs", "flutter_ui", "tests", "workbench", "server", "packaging"}
            and dest != "assets/cie/README.md")
            or any(part.startswith(".") for part in leaf.split("/"))
            or not dest.endswith((".py", ".dart", ".md", ".spec", ".json"))):
        raise ValueError(f"{doc} 引用了未声明的源码路径")
    path = root/dest
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"{doc} 引用不存在或重定向的文件 {dest}")
    return "source", SOURCE + quote(dest) + href[len(href.partition("#")[0]):]


def document(name, bundled):
    path = ROOT/"docs"/name
    if not name.endswith(".md"):
        return path.read_bytes()

    def rewrite(match):
        text, href = match.groups()
        if href.startswith(("https://", "http://", "#")):
            return match[0]
        _, url = target(name, href, bundled)
        return match[0] if not url else f"[{text}（源码仓库，需联网）]({url})"

    return LINK.sub(rewrite, path.read_text("utf8")).encode("utf8")
