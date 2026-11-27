"""outbox 搬运：把待搬运的审计记录分批搬进 audit_log。

搬运是批量写入的另一半：业务侧只写 outbox（与业务操作同一事务），
搬运工按 batch_size 分批把 pending 行搬进 audit_log、删掉 outbox 行，
每批一次提交。搬运幂等：跑过一次后 outbox 为空，再跑搬 0 行。

调用方须在业务事务已提交后、用独立会话调 flush_outbox；
不要把搬运会话与未提交的业务会话混用（flush 内会提交）。
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.audit.models import AuditLog, AuditOutbox

_PAYLOAD_COLUMNS = (
    "id",
    "org_id",
    "site_id",
    "created_at",
    "created_by",
    "updated_at",
    "deleted_at",
    "action",
    "object_type",
    "object_id",
    "summary",
    "actor",
    "request_id",
    "ip_digest",
    "before_digest",
    "after_digest",
    "sensitive_changed",
    "occurred_at",
)


def pending_outbox_count(session: Session) -> int:
    """outbox 里待搬运的行数。"""
    return int(
        session.scalar(
            select(func.count())
            .select_from(AuditOutbox)
            .where(AuditOutbox.status == "pending")
        )
        or 0
    )


def flush_outbox(session: Session, batch_size: int = 100) -> int:
    """搬一批 pending 的 outbox 行进 audit_log，返回搬运的行数。

    batch_size 须为正整数；每批内先插 audit_log、再删 outbox 行，
    最后一次提交。搬过的行不再是 pending，再次调用不会重复搬。
    """
    if batch_size <= 0:
        raise ValueError("batch_size 须为正整数")
    rows = session.scalars(
        select(AuditOutbox)
        .where(AuditOutbox.status == "pending")
        .order_by(AuditOutbox.created_at, AuditOutbox.id)
        .limit(batch_size)
    ).all()
    for row in rows:
        payload = {col: getattr(row, col) for col in _PAYLOAD_COLUMNS}
        session.add(AuditLog(**payload))
        session.delete(row)
    session.commit()
    return len(rows)
