"""摘要计算：IP 加盐摘要、字段白名单摘要、敏感字段变化标记。

三条规则（与任务描述一一对应）：

1. 客户端 IP 只以加盐摘要存储：HMAC-SHA-256（盐作 key），
   输出 64 位十六进制；盐只从环境变量 AUDIT_IP_SALT 读取。
2. before / after 字典按字段白名单生成摘要：只有白名单字段的
   值参与摘要计算，白名单之外的字段不进入摘要。
3. 敏感字段（手机号、证件号、金额）只记录是否变化：输出
   {字段名: 是否变化}，值本身不参与摘要、不进存储。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os

# 白名单字段：只有这些字段的值进入 before / after 摘要。
WHITELISTED_FIELDS: frozenset[str] = frozenset(
    {
        "status",
        "membership_tier",
        "space_type",
        "seats_needed",
    }
)

# 敏感字段：只记录是否变化，值不进摘要、不进存储。
SENSITIVE_FIELDS: frozenset[str] = frozenset(
    {
        "phone",
        "id_number",
        "amount_fen",
    }
)

_SALT_ENV_VAR = "AUDIT_IP_SALT"


def get_ip_salt() -> str:
    """从环境变量读 IP 加盐用的盐；未设置时直接报错，不静默 fallback。

    生产盐由运维经环境变量注入；测试用固定虚构盐（见 tests/conftest.py）。
    """
    salt = os.environ.get(_SALT_ENV_VAR, "")
    if not salt:
        raise RuntimeError(
            "AUDIT_IP_SALT 未设置：IP 加盐摘要需要盐，请经环境变量注入"
        )
    return salt


def salted_ip_digest(ip: str | None, salt: str | None = None) -> str | None:
    """客户端 IP 的加盐摘要（HMAC-SHA-256，十六进制）。

    ip 为空时返回 None（该条记录记为无 IP，不写空摘要占位）。
    返回值是摘要，无法反推回明文 IP。
    """
    if not ip:
        return None
    key = (salt if salt is not None else get_ip_salt()).encode("utf-8")
    return hmac.new(key, ip.encode("utf-8"), hashlib.sha256).hexdigest()


def _whitelisted_view(data: dict | None) -> dict:
    """只保留白名单字段（键排序后返回，供摘要用）。"""
    if not data:
        return {}
    return {k: data[k] for k in sorted(data) if k in WHITELISTED_FIELDS}


def side_digest(data: dict | None) -> str:
    """一侧字典（before 或 after）的白名单摘要（SHA-256，十六进制）。

    只对白名单字段的规范 JSON（键排序、紧凑分隔）做摘要；
    白名单之外的字段无论怎么变，摘要都不变。
    空字典与 None 的摘要相同（都是空对象摘要）。
    """
    canonical = json.dumps(
        _whitelisted_view(data), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def sensitive_changed(before: dict | None, after: dict | None) -> dict[str, bool]:
    """敏感字段是否变化：{字段名: 是否变化}。

    只比较变化与否；字段值本身不在返回值里，也不进摘要。
    before / after 里都没出现过的敏感字段不列入结果。
    """
    before = before or {}
    after = after or {}
    result: dict[str, bool] = {}
    for field in sorted(SENSITIVE_FIELDS):
        if field in before or field in after:
            result[field] = before.get(field) != after.get(field)
    return result
