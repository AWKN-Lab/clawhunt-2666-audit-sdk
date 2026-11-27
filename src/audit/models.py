"""审计表模型：audit_log（已落库）与 audit_outbox（待搬运）。

两张表共用同一份载荷列（AuditPayloadMixin）：写入时先落 outbox，
与业务操作在同一事务里提交；搬运工（见 src/audit/store.py 的
flush_outbox）再分批把 outbox 行搬进 audit_log。

业务表通用字段（按统一技术约定）：id（UUID）、org_id、site_id、
created_at、created_by、updated_at、deleted_at（软删除）。

注意：两张表都没有任何存明文 IP 的列；IP 只有 ip_digest 一列
（64 位十六进制 HMAC-SHA-256 摘要）。

样品验证用 SQLite（JSON 列存为 TEXT）；生产用 PostgreSQL 16 时
sensitive_changed 建议改 JSONB、id 改 UUID 类型，见 README。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuditPayloadMixin:
    """审计载荷列：outbox 与 audit_log 共用，字段完全一致。"""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    action: Mapped[str] = mapped_column(String(100), nullable=False)
    object_type: Mapped[str] = mapped_column(String(100), nullable=False)
    object_id: Mapped[str] = mapped_column(String(100), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    actor: Mapped[str | None] = mapped_column(String(100), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # 客户端 IP 只存加盐摘要（HMAC-SHA-256 十六进制，64 位）；无明文 IP 列。
    ip_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    before_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    after_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    # 敏感字段只记是否变化：{"phone": true, ...}，值本身不在里面。
    sensitive_changed: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)


class AuditLog(Base, AuditPayloadMixin):
    """已落库的审计记录（搬运终点）。"""

    __tablename__ = "audit_log"


class AuditOutbox(Base, AuditPayloadMixin):
    """待搬运的审计记录（写入起点，与业务操作同一事务提交）。"""

    __tablename__ = "audit_outbox"

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
