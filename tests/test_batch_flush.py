"""批量写入：record_many() 一次写多条，flush_outbox() 分批搬运。

标题里的“批量写入”靠这两步实现：业务侧一次调用写多行 outbox，
搬运侧按 batch_size 分批落库；搬运幂等，再跑搬 0 行。
"""

from sqlalchemy import func, select

from src.audit import flush_outbox, pending_outbox_count, record_many
from src.audit.models import AuditLog, AuditOutbox
from conftest import OBJECT_ID


def _entries(n: int) -> list[dict]:
    return [
        {
            "action": "member.update",
            "object_type": "member_space",
            "object_id": OBJECT_ID,
            "summary": f"虚构会员空间批量变更第 {i + 1} 条",
            "before": {"status": "active"},
            "after": {"status": "suspended"},
        }
        for i in range(n)
    ]


def test_record_many_writes_batch(session, audit_ctx):
    """一次 record_many(5) 写 5 行 outbox，audit_log 还是 0 行。"""
    rows = record_many(session, _entries(5))
    assert len(rows) == 5
    session.commit()
    assert session.scalar(select(func.count()).select_from(AuditOutbox)) == 5
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 0


def test_flush_moves_in_batches(session, audit_ctx):
    """5 行按每批 2 行搬：2、2、1，三次搬完，audit_log 共 5 行。"""
    record_many(session, _entries(5))
    session.commit()
    assert flush_outbox(session, batch_size=2) == 2
    assert flush_outbox(session, batch_size=2) == 2
    assert flush_outbox(session, batch_size=2) == 1
    assert pending_outbox_count(session) == 0
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 5


def test_flush_is_idempotent(session, audit_ctx):
    """搬完再搬返回 0，不重复落库。"""
    record_many(session, _entries(2))
    session.commit()
    assert flush_outbox(session) == 2
    assert flush_outbox(session) == 0
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 2


def test_record_many_empty_writes_nothing(session, audit_ctx):
    """空列表返回空列表，不写任何行。"""
    assert record_many(session, []) == []
    session.commit()
    assert session.scalar(select(func.count()).select_from(AuditOutbox)) == 0
