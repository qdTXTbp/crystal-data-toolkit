"""Check a local print of the offline HTML, then emit the proposed handbook.json.

Only the documentation refresh uses pypdf. Packaging uses the checked-in
receipt and re-generates the canonical HTML and Markdown in memory.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workbench import distribution_docs as docs, learning_docs as source


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compact(value):
    return re.sub(r"\s+", "", value)


def audit(pdf):
    reader = PdfReader(pdf)
    plan = source.page_plan()
    count = len(plan)+1
    require(len(reader.pages) == count, f"分页错误，应为 {count} 页。")
    numbered = {entry[0]: n for n, entry in enumerate(plan, 2)}
    expected = dict(numbered, directory=1)
    actual = {unquote(k).lstrip("/"): 1+reader.get_destination_page_number(d)
              for k, d in reader.named_destinations.items()}
    require(actual == expected, "目录或正文锚点错页。")
    total = 0
    for n, page in enumerate(reader.pages, 1):
        w, h = map(float, (page.mediabox.width, page.mediabox.height))
        require(not page.rotation and max(abs(w*25.4/72-210), abs(h*25.4/72-297)) <= .5,
                f"第 {n} 页不是直向 A4。")
        text = compact(page.extract_text())
        require(f"{n}/{count}" in text and "\ufffd" not in text and "\x00" not in text,
                f"第 {n} 页有缺字或无页码。")
        destinations = []
        for item in page.get("/Annots", []):
            link = item.get_object()
            key = unquote(str(link.get("/Dest", ""))).lstrip("/")
            require(link.get("/Subtype") == "/Link" and "/A" not in link and key in expected,
                    f"第 {n} 页存在非内页跳转。")
            x0, y0, x1, y1 = map(float, link["/Rect"])
            require(0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h, f"第 {n} 页的链接超出页面。")
            destinations.append(key)
        total += len(destinations)
        if n == 1:
            targets = [k for k in numbered if not k.startswith("续页")]
            fields = [f"{i:02d}{t}{numbered[k]}" for k,i,t,_ in plan if k in targets]
        else:
            key, i, title, topics = plan[n-2]
            targets, fields = ["directory"], [title, "目录"]
            if topics:
                ch = source.CHAPTERS[i-1]
                fields.append(ch["entry"])
                for row in topics:
                    fields.extend([row["title"], row["text"]])
                if key.startswith("续页"):
                    targets.append("手册"+ch["key"])
                else:
                    if ch["key"] in source.CONTINUATIONS:
                        targets.append("续页"+ch["key"])
                    targets.extend("实操"+l["key"] for l in source.LABS if l["chapter"] == ch["key"])
            else:
                lab = source.LABS[i-1]
                targets.append("手册"+lab["chapter"])
                fields.extend([lab["mission"], *lab["steps"], lab["goal"], lab["question"],
                               *lab["answers"], "答案 "+"ABC"[lab["correct"]], lab["why"],
                               "练习记录", "可疑现象和下一步"])
            fields.extend(f"第{numbered[k]}页" for k in targets if k != "directory")
        require(Counter(targets) == Counter(destinations), f"第 {n} 页的交叉引用错误。")
        for field in fields:
            require(compact(field) in text, f"第 {n} 页内容缺失或错页，需检查 {field[:22]}")
    print(f"PASS  {count} A4 pages, {total} links", file=sys.stderr)
    return docs.fingerprint(pdf.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", nargs="?", type=Path, default=ROOT/"docs"/(docs.BOOK+".pdf"))
    result = audit(parser.parse_args().pdf)
    print(json.dumps(result, indent=2))
