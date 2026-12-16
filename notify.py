#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
企业微信应用消息推送脚本（文本 + 可选文件附件）。
工作流通过环境变量注入以下参数：

  CORP_ID      企业微信 CorpID
  CORP_SECRET  企业微信应用 Secret
  AGENT_ID     企业微信应用 AgentId
  TEXT         推送文本内容（多行）
  FILE_PATH    可选，随文本一起发送的本地文件路径（文件不存在则跳过）
  PROXY_URL    代理地址（可选）
  PROXY_TOKEN  代理鉴权（可选）

"""

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

CORP_ID = os.getenv("CORP_ID", "").strip()
CORP_SECRET = os.getenv("CORP_SECRET", "").strip()
AGENT_ID_STR = os.getenv("AGENT_ID", "").strip()
TEXT = os.getenv("TEXT", "")
FILE_PATH = os.getenv("FILE_PATH", "").strip()
PROXY_URL = os.getenv("PROXY_URL", "").strip()
PROXY_TOKEN = os.getenv("PROXY_TOKEN", "").strip()

TIMEOUT = 10
# 企业微信应用消息：文本 content 上限 2048 字节；普通文件素材上限 20MB
TEXT_MAX_BYTES = 2048
FILE_MAX_BYTES = 20 * 1024 * 1024

session = requests.Session()
if PROXY_TOKEN:
    session.headers["X-Proxy-Token"] = PROXY_TOKEN


# 未配置自建代理时直连企业微信官方 API
DEFAULT_BASE = "https://qyapi.weixin.qq.com"


def base_url() -> str:
    url = PROXY_URL.rstrip("/")
    if not url:
        return DEFAULT_BASE
    for suffix in ("/cgi-bin", "/wecom"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url


BASE = base_url()
URL_GETTOKEN = f"{BASE}/cgi-bin/gettoken"
URL_SEND = f"{BASE}/cgi-bin/message/send"
URL_UPLOAD = f"{BASE}/cgi-bin/media/upload"


def _hint(path: str, resp) -> str:
    body = (resp.text or "").strip()
    server = resp.headers.get("Server", "?")

    if resp.status_code == 403:
        return ("403：口令没对上。确认 PROXY_TOKEN 与 nginx conf 里 map 的口令完全一致，"
                "并且请求头确实带了 X-Proxy-Token")
    if resp.status_code == 404:
        if "proxy: only" in body:
            return (f"404：{path} 被 nginx 兜底拒绝——两种可能：①PROXY_URL 带了多余前缀"
                    f"（应填裸域名，当前解析成 {BASE}）；②该域名下没加载 weather.conf")
        if "<center>" in body.lower() or "nginx" in body.lower():
            return (f"404（{server}）：这个域名没落到 weather.conf——"
                    "容器没挂载 conf.d / 没 reload，或 PROXY_URL 指向了别的域名")
        return ("404（企微返回）：路径被改写——检查 nginx 的 proxy_pass 末尾有没有斜杠，"
                "以及 PROXY_URL 是否把 /cgi-bin 写了两遍")
    if resp.status_code == 401:
        return "401：代理要求认证，nginx 侧可能配了 auth_basic"
    if resp.status_code == 413:
        return "413：上传体积超过网关限制，需在 nginx 调大 client_max_body_size 并放宽上传超时"
    return f"HTTP {resp.status_code}（{server}）：{body[:200]}"


def _mask(url: str) -> str:
    """日志里不留 corpsecret：把 query 的值打成 ***。"""
    if "?" not in url:
        return url
    head, _, _query = url.partition("?")
    return f"{head}?<已打码>"


def call(method: str, url: str, **kw):
    """成功返回 JSON dict；失败抛 RuntimeError，消息里带可读结论。"""
    try:
        resp = session.request(method, url, timeout=TIMEOUT, **kw)
    except requests.RequestException as exc:
        raise RuntimeError(f"网络异常（{_mask(url)}）：{exc}")

    if resp.status_code >= 400:
        raise RuntimeError(f"{_mask(url)} → {_hint(url.split('?')[0], resp)}")

    try:
        return resp.json()
    except ValueError:
        raise RuntimeError(f"{_mask(url)} 返回非 JSON（HTTP {resp.status_code}）：{resp.text[:200]}")


def get_access_token(token_retry: int = 3) -> str:
    """access_token 有频率限制，失败才重试，间隔 2/4 秒。"""
    for attempt in range(1, token_retry + 1):
        try:
            data = call("GET", URL_GETTOKEN,
                        params={"corpid": CORP_ID, "corpsecret": CORP_SECRET})
        except RuntimeError as exc:
            print(f"❌ 取 token 失败（第 {attempt}/{token_retry} 次）：{exc}")
        else:
            if data.get("errcode") == 0 and data.get("access_token"):
                return data["access_token"]
            print(f"❌ 取 token 失败（第 {attempt}/{token_retry} 次）："
                  f"errcode={data.get('errcode')} errmsg={data.get('errmsg')}")
            if data.get("errcode") == 60020:
                print("   → 服务器公网 IP 不在应用「企业可信 IP」里，加进去再试")
        if attempt < token_retry:
            time.sleep(2 ** attempt)
    return ""


def send_text(token: str) -> bool:
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d\n%H:%M:%S")
    content = f"{TEXT}\n———————————————\n更新时间: {now} UTC+8".strip()
    if not content:
        print("❌ 文本内容为空")
        return False

    raw = content.encode("utf-8")
    if len(raw) > TEXT_MAX_BYTES:                      # 企微文本上限 2048 字节
        content = raw[:TEXT_MAX_BYTES].decode("utf-8", "ignore")
        print("⚠️ 文本超过 2048 字节，已从头截断")

    try:
        data = call("POST", URL_SEND, params={"access_token": token},
                    json={"touser": "@all", "msgtype": "text",
                          "agentid": int(AGENT_ID_STR),
                          "text": {"content": content}})
    except RuntimeError as exc:
        print(f"❌ 文本发送失败：{exc}")
        return False

    if data.get("errcode") == 0:
        return True

    print(f"❌ 文本发送失败：errcode={data.get('errcode')} errmsg={data.get('errmsg')}")
    if data.get("errcode") == 40014:
        print("   → token 无效，可能被别处换了 token，重新跑一次即可")
    elif data.get("errcode") == 60020:
        print("   → 服务器公网 IP 不在「企业可信 IP」里")
    return False


def upload_media(token: str, path: str) -> str:
    """上传普通文件临时素材，返回 media_id；失败返回空串。"""
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        print(f"❌ 读取附件失败：{exc}")
        return ""

    if size > FILE_MAX_BYTES:
        print(f"❌ 附件 {path} 为 {size} 字节，超过企业微信普通文件 20MB 上限，跳过")
        return ""

    filename = os.path.basename(path)
    try:
        with open(path, "rb") as fp:
            resp = session.post(
                URL_UPLOAD,
                params={"access_token": token, "type": "file"},
                files={"media": (filename, fp, "application/octet-stream")},
                timeout=120,
            )
        if resp.status_code >= 400:
            print(f"❌ 素材上传失败：{_hint('/cgi-bin/media/upload', resp)}")
            return ""
        data = resp.json()
    except requests.RequestException as exc:
        print(f"❌ 素材上传网络异常：{_mask(URL_UPLOAD)}：{exc}")
        return ""
    except (ValueError, OSError) as exc:
        print(f"❌ 素材上传响应/文件异常：{exc}")
        return ""

    if data.get("errcode") != 0 or not data.get("media_id"):
        print("❌ 素材上传失败：" + json.dumps(data, ensure_ascii=False)[:300])
        return ""
    return data["media_id"]


def send_file(token: str, path: str) -> bool:
    """发送文件消息；未配置路径或文件不存在视为跳过（成功），不阻断流程。"""
    if not path:
        return True
    if not os.path.isfile(path):
        print(f"ℹ️ 附件不存在，跳过文件消息：{path}")
        return True

    media_id = upload_media(token, path)
    if not media_id:
        return False

    try:
        data = call("POST", URL_SEND, params={"access_token": token},
                    json={"touser": "@all", "msgtype": "file",
                          "agentid": int(AGENT_ID_STR),
                          "file": {"media_id": media_id}})
    except RuntimeError as exc:
        print(f"❌ 文件消息发送失败：{exc}")
        return False

    if data.get("errcode") == 0:
        print(f"✅ 文件已发送：{os.path.basename(path)}")
        return True

    print(f"❌ 文件消息发送失败：errcode={data.get('errcode')} errmsg={data.get('errmsg')}")
    return False


def main() -> int:
    # PROXY_URL/PROXY_TOKEN 可选：未提供时代码直连企业微信官方接口
    required = {"CORP_ID": CORP_ID, "CORP_SECRET": CORP_SECRET, "AGENT_ID": AGENT_ID_STR,
                "TEXT": TEXT}
    missing = [k for k, v in required.items() if not v]
    if missing:
        print(f"❌ 缺少环境变量：{missing}")
        return 1
    try:
        int(AGENT_ID_STR)
    except ValueError:
        print(f"❌ AGENT_ID 必须是整数，当前是 {AGENT_ID_STR!r}")
        return 1

    if PROXY_URL:
        print(f"ℹ️ 使用代理：{BASE}/cgi-bin/…（口令 {'已设置' if PROXY_TOKEN else '未设置'}）")
    else:
        print(f"ℹ️ 未配置代理，直连企业微信官方接口：{BASE}")

    token = get_access_token()
    if not token:
        return 1

    text_ok = send_text(token)
    file_ok = send_file(token, FILE_PATH) if FILE_PATH else True

    ok = text_ok and file_ok
    print("✅ 执行结果：成功" if ok else "❌ 执行结果：存在失败项（见上方日志）")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
