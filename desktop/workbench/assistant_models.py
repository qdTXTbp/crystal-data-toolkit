"""Optional, one-shot review of a bounded fact sheet. No automatic retry or tools."""
from hashlib import sha256
import http.client
import json
import os
import re
import secrets
import threading
import time

from .store import pack

ENDPOINTS={"deepseek":"https://api.deepseek.com/chat/completions",
           "ollama":"http://127.0.0.1:11434/api/chat"}
CHECKS={
    "conditions":"对照仪器记录补齐缺失条件，注明无法追溯的字段。",
    "units":"复核原件与图表的轴单位、量纲和换算。",
    "replicates":"与独立重复测量比较，并标明重复次数。",
    "source":"核对原件摘要、版本和参数，保留分析记录。",
    "residual":"检查残差趋势、参数边界和相关矩阵，再决定是否简化峰型。",
    "calibration":"核对标准样、空白、模型版本和本批独立质控，避免报告超出校准范围的浓度。",
    "peaks":"叠加原谱，核对弱峰、平顶与背景处理的影响。",
    "crystal":"核对晶胞设置、占位及反射指派，避免仅凭峰位判定物相。",
    "limits":"注明方法适用范围，避免推断产地、天然性和处理方式。",
}
_pending={}
_lock=threading.Lock()


def envelope(body,facts):
    provider=body.get("provider")
    if provider not in ("deepseek","ollama"):
        raise ValueError("请选择可用模型。")
    model="deepseek-flash" if provider=="deepseek" else body.get("model")
    if (not isinstance(model,str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}(:[a-zA-Z0-9_.-]{1,40})?",model)
            or "cloud" in model.lower()):
        raise ValueError("请输入已在本机安装的 Ollama 模型名称。")
    options=["conditions","units","replicates","source","limits"]
    if facts["kind"] in ("structure","xrd"):
        options.append("crystal")
    if facts["method"] in ("quantitation", "pls", "vendor_comparison"):
        options.append("calibration")
    if facts["method"] in ("fit","joint_fit"):
        options.append("residual")
    if facts["method"] in ("fit","joint_fit","preprocess","peaks","spectrum_window","peak_match","spectral_map","series_trend"):
        options.append("peaks")
    # External input contains only controlled vocabulary and selected numbers.
    messages=[dict(role="system",content="为科研草稿挑选最相关的 1 至 3 条复核建议，按重要性排序。"
                   "只返回 JSON 字符串数组，元素取自给定代码。不得推断任何鉴定结论。"),
              dict(role="user",content=pack(dict(facts=facts,choices={k:CHECKS[k] for k in options})))]
    req=dict(model=model,stream=False,messages=messages)
    if provider=="deepseek":
        req.update(thinking=dict(type="disabled"),max_tokens=128)
    raw=pack(req)
    return dict(provider=provider,model=model,endpoint=ENDPOINTS[provider],payload=raw,
                digest=sha256(raw.encode()).hexdigest()),options


def authorize(body,preview,binding):
    """Bind to both local source and exact request. Keep only digests in memory."""
    with _lock:
        now=time.monotonic()
        for token,(deadline,_) in list(_pending.items()):
            if deadline<=now:
                del _pending[token]
        if body["action"]=="preview":
            while len(_pending)>=24:
                del _pending[next(iter(_pending))]
            token=secrets.token_urlsafe(32)
            _pending[token]=(now+300,binding)
            return dict(**preview,ticket=token)
        token=body.get("ticket")
        saved=_pending.pop(token,None) if isinstance(token,str) else None
        if (not saved or saved[1]!=binding or body.get("confirmed") is not True
                or body.get("digest")!=preview["digest"]):
            raise ValueError("本次授权缺失、已使用、过期或内容已变，请重新预览。")


def discard(token):
    with _lock:
        if isinstance(token,str):
            _pending.pop(token,None)
    return dict(discarded=True)


def _cloud_key():
    return os.environ.get("DEEPSEEK_API_KEY","").strip()


def request(preview,allowed):
    cloud=preview["provider"]=="deepseek"
    headers={"Content-Type":"application/json"}
    if cloud:
        key=_cloud_key()
        if not key:
            raise ValueError("未配置 DeepSeek 凭据，请使用离线草稿或在本机配置环境变量。")
        headers["Authorization"]="Bearer "+key
    try:
        conn=(http.client.HTTPSConnection("api.deepseek.com",timeout=30) if cloud
              else http.client.HTTPConnection("127.0.0.1",11434,timeout=45))
        try:
            conn.request("POST","/chat/completions" if cloud else "/api/chat",
                         body=preview["payload"].encode(),headers=headers)
            reply=conn.getresponse()
            if reply.status!=200:
                raise ValueError()
            raw=reply.read(65537)
            if len(raw)>65536:
                raise ValueError()
        finally:
            conn.close()
        obj=json.loads(raw)
        msg=obj["choices"][0] if cloud else obj
        codes=json.loads(msg["message"]["content"])
        if (not isinstance(codes,list) or not 1<=len(codes)<=3 or any(k not in allowed for k in codes)
                or len(set(codes))!=len(codes)):
            raise ValueError()
        return [CHECKS[k] for k in codes]
    except (OSError,http.client.HTTPException,ValueError,TypeError,IndexError,KeyError,RecursionError):
        raise ValueError("模型请求失败或回复不符合复核清单格式。请保留离线草稿，检查服务和模型后重新预览。") from None
