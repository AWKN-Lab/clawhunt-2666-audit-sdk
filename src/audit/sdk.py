"""审计写入 SDK 入口：record() 与 record_many()。

调用约定（与任务描述一致）：

    audit.record(action, object_type, object_id, summary,
                 before=None, after=None)

- 上下文（org_id / site_id / actor / request_id / 客户端 IP）自动
  从请求上下文取（见 src/audit/context.py），不用调用方逐个传。
- 写入走 outbox：本函数只往调用方传入的会话里加一行
  AuditOutbox，不提交、不开新事务；业务操作与审计记录在同一
  事务里提交，业务回滚时审计记录也回滚（AC1 靠的就是这一条）。
- before / after 是字典时按白名单生成摘要；敏感字段只记是否变化。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from src.audit.context import get_audit_context
from src.audit.hashing import salted_ip_digest, sensitive_changed, side_digest
from src.audit.models import AuditOutbox


def _require_context(ctx: dict[str, str | None]) -> tuple[str, str]:
    """org_id / site_id 缺失时直接报错，不静默写空值。"""
    org_id = ctx.get("org_id")
    site_id = ctx.get("site_id")
    if not org_id or not site_id:
        raise ValueError(
            "审计上下文缺失 org_id / site_id：请在请求入口用 "
            "set_audit_context(...) 设置后再调用 audit.record()"
        )
    return org_id, site_id


def record(
    session: Session,
    action: str,
    object_type: str,
    object_id: str,
    summary: str,
    before: dict | None = None,
    after: dict | None = None,
    *,
    context: dict[str, str | None] | None = None,
) -> AuditOutbox:
    """写一条审计记录进 outbox（不提交，与业务操作同一事务）。

    返回新建的 AuditOutbox 行（未提交）。调用方负责提交或回滚
    整个事务；回滚后本行与业务写入一起消失。
    """
    if not action or not object_type or not object_id or not summary:
        raise ValueError("action / object_type / object_id / summary 均不能为空")
    ctx = context if context is not None else get_audit_context()
    org_id, site_id = _require_context(ctx)
    row = AuditOutbox(
        org_id=org_id,
        site_id=site_id,
        created_by=ctx.get("actor"),
        action=action,
        object_type=object_type,
        object_id=object_id,
        summary=summary,
        actor=ctx.get("actor"),
        request_id=ctx.get("request_id"),
        ip_digest=salted_ip_digest(ctx.get("client_ip")),
        before_digest=side_digest(before),
        after_digest=side_digest(after),
        sensitive_changed=sensitive_changed(before, after),
    )
    session.add(row)
    return row


def record_many(
    session: Session,
    entries: list[dict[str, Any]],
    *,
    context: dict[str, str | None] | None = None,
) -> list[AuditOutbox]:
    """批量写入多条审计记录（一次调用，多行 outbox，同一事务）。

    entries 每项与 record() 的关键字参数一一对应：
    action / object_type / object_id / summary 必填，
    before / after 可空。空列表返回空列表，不写任何行。
    同样不提交，提交与回滚由调用方控制。
    """
    rows: list[AuditOutbox] = []
    for entry in entries:
        rows.append(
            record(
                session,
                entry["action"],
                entry["object_type"],
                entry["object_id"],
                entry["summary"],
                before=entry.get("before"),
                after=entry.get("after"),
                context=context,
            )
        )
    return rows
