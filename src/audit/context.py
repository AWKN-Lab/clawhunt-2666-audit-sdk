"""请求上下文采集：org_id / site_id / actor / request_id / 客户端 IP。

用 contextvars 存，SDK 的 record() 调用时自动读取，不用业务代码
逐个传参。FastAPI 侧由中间件在每个请求开始时 set_audit_context，
请求结束自动恢复（见 examples/usage_example.py）。

注意：本模块只存上下文，不做任何落库；IP 的摘要化在
src/audit/hashing.py 里做，落库时只写摘要，不写明文。
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

_org_id: ContextVar[str | None] = ContextVar("audit_org_id", default=None)
_site_id: ContextVar[str | None] = ContextVar("audit_site_id", default=None)
_actor: ContextVar[str | None] = ContextVar("audit_actor", default=None)
_request_id: ContextVar[str | None] = ContextVar("audit_request_id", default=None)
_client_ip: ContextVar[str | None] = ContextVar("audit_client_ip", default=None)


@contextmanager
def set_audit_context(
    *,
    org_id: str | None = None,
    site_id: str | None = None,
    actor: str | None = None,
    request_id: str | None = None,
    client_ip: str | None = None,
) -> Iterator[None]:
    """设置本次请求的审计上下文，退出时恢复之前的值。"""
    tokens = (
        _org_id.set(org_id),
        _site_id.set(site_id),
        _actor.set(actor),
        _request_id.set(request_id),
        _client_ip.set(client_ip),
    )
    try:
        yield
    finally:
        for var, token in zip(
            (_org_id, _site_id, _actor, _request_id, _client_ip), tokens
        ):
            var.reset(token)


def get_audit_context() -> dict[str, str | None]:
    """读出当前请求的审计上下文（缺失项为 None）。"""
    return {
        "org_id": _org_id.get(),
        "site_id": _site_id.get(),
        "actor": _actor.get(),
        "request_id": _request_id.get(),
        "client_ip": _client_ip.get(),
    }
