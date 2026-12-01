"""从 resources.assets 提取 CDN token,并提供在线校验。"""
from __future__ import annotations

import re
from urllib import request as urllib_request


L_TOKEN_RE = re.compile(
    rb"downloadcommon\.limbuscompanycdn\.org/(l\d{8}_[A-Za-z0-9_-]+)"
)
F_TOKEN_RE = re.compile(
    rb"downloadfmod\.limbuscompanycdn\.org/(f\d{8}_[A-Za-z0-9_-]+)"
)

CDN_ROOT = "https://downloadcommon.limbuscompanycdn.org"
PATCH_ASSET_TEMPLATE = (
    CDN_ROOT + "/{token}/Assets/LocalizePatch/localize_{lang}.zip"
)
# 自动更新脚本按 jp/kr/en 依次下载,三者齐全才算本轮生肉可用。
PATCH_LANGUAGES = ("jp", "kr", "en")
_UNITY_UA = "UnityPlayer/6000.3.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"


def extract_tokens(data: bytes) -> tuple[str | None, str | None]:
    l_tokens = {m.group(1).decode("ascii") for m in L_TOKEN_RE.finditer(data)}
    f_tokens = {m.group(1).decode("ascii") for m in F_TOKEN_RE.finditer(data)}
    pick = lambda s: max(s, key=lambda t: t[1:9]) if s else None
    return pick(l_tokens), pick(f_tokens)


def verify_patch_assets(
    token: str,
    languages: tuple[str, ...] = PATCH_LANGUAGES,
    timeout: int = 12,
) -> str | None:
    """检查 token 对应的本地化 zip 是否真的已在 CDN 上。

    只校验 ``LocalizePatchInfo.hash`` 是不够的: 游戏更新后 CDN 会先出现
    hash 元数据, 而 ``localize_{lang}.zip`` 可能尚未上传, 此时发布 token
    会让下游自动更新直接撞 404。这里对每种语言发 HEAD 请求, 全部返回
    200 且大小非空才视为可用。

    返回 None 表示资产齐全; 否则返回首个失败原因(用于日志)。
    """
    for lang in languages:
        url = PATCH_ASSET_TEMPLATE.format(token=token, lang=lang)
        request = urllib_request.Request(
            url, method="HEAD", headers={"User-Agent": _UNITY_UA}
        )
        try:
            with urllib_request.urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    return f"{lang}: HTTP {response.status}"
                length = response.headers.get("Content-Length")
                if length is not None and int(length) <= 0:
                    return f"{lang}: empty asset"
        except Exception as exc:  # noqa: BLE001 - 网络/HTTP 错误统一降级
            return f"{lang}: {exc}"
    return None


def verify_token(token: str) -> str | None:
    """读取 LocalizePatchInfo.hash 元数据(仅用于状态展示)。

    该文件在 zip 上传前就可能已经存在, 因此**不能**用它的可用性判断
    生肉是否就绪, 详见 verify_patch_assets。
    """
    url = (
        f"{CDN_ROOT}/{token}"
        "/Assets/LocalizePatch/LocalizePatchInfo.hash"
    )
    req = urllib_request.Request(
        url,
        headers={"User-Agent": _UNITY_UA},
    )
    try:
        with urllib_request.urlopen(req, timeout=20) as response:
            return response.read().decode("utf-8", "replace").strip() or None
    except Exception as exc:
        return f"<verify failed: {exc}>"
