"""Optional live SiO2 exercise. Invoked only by --allow-heas-sio2.

Limit the real transport, without replacing responses or UI commands. Test
stores, screenshots, consent receipts and chosen output stay in the stage.
"""
GUARD = r"""
import json, re, time
from threading import Lock
from workbench import reference_online523
from urllib.parse import parse_qs, urlsplit
budget = [196608, 3]
gate = Lock()
original = reference_online523.ApprovedFetch.__call__

def public_exercise(op, url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != "heas.labs.gt.ac.cn" or
            not ((parsed.path == "/api/v1/search" and
                parse_qs(parsed.query, keep_blank_values=True) == {"q":["SiO2"],"db":["mp"],"limit":["18"]})
                or (re.fullmatch(r"/api/v1/materials/mp-[0-9]{1,15}/cif", parsed.path)
                    and not parsed.query))):
        raise ValueError("测试仅允许 HEAS 的 SiO2 检索和选中的公开 CIF。")
    with gate:
        if budget[0] < 1024 or budget[1] <= 0:
            raise ValueError("达到本次实测上限。")
        budget[1] -= 1
        op.left = before = min(op.left, budget[0])
        start = time.monotonic()
        ok = False
        try:
            raw = original(op, url)
            ok = True
            return raw
        finally:
            cost = before - op.left
            budget[0] -= cost
            with (out.parent / "public-check.jsonl").open("a",encoding="utf-8") as proof:
                print(json.dumps(dict(ok=ok,path=parsed.path,charged=cost,
                    ms=round((time.monotonic()-start)*1000))),file=proof)

reference_online523.ApprovedFetch.__call__ = public_exercise
"""
