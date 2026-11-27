"""AC1：业务事务回滚后不留下审计记录（测试通过）。

业务写与审计写共用同一会话、同一事务：提交则两边都在，
回滚则两边都不在；提交后搬运进 audit_log，outbox 清空。
"""

from sqlalchemy import func, select

from src.audit import flush_outbox, pending_outbox_count, record
from src.audit.models import AuditLog, AuditOutbox
from conftest import OBJECT_ID, add_business


def test_rollback_leaves_no_audit_record(session, audit_ctx):
    """业务回滚后 outbox 与 audit_log 里都没有审计记录。"""
    add_business(session)
    record(session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更")
    session.rollback()
    assert session.scalar(select(func.count()).select_from(AuditOutbox)) == 0
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 0
    # 业务行本身也被回滚。
    from conftest import BusinessRecord

    assert session.scalar(select(func.count()).select_from(BusinessRecord)) == 0


def test_commit_keeps_outbox_record(session, audit_ctx):
    """业务提交后 outbox 有 1 行，audit_log 还是 0 行（未搬运）。"""
    add_business(session)
    record(session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更")
    session.commit()
    assert session.scalar(select(func.count()).select_from(AuditOutbox)) == 1
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 0
    assert pending_outbox_count(session) == 1


def test_commit_then_flush_moves_to_audit_log(session, audit_ctx):
    """提交后搬运：audit_log 有 1 行，outbox 清空。"""
    add_business(session)
    record(session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更")
    session.commit()
    moved = flush_outbox(session)
    assert moved == 1
    assert session.scalar(select(func.count()).select_from(AuditOutbox)) == 0
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 1
    assert pending_outbox_count(session) == 0
