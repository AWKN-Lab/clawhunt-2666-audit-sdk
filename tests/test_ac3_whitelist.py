"""AC3：白名单之外的字段不进入摘要（测试通过）。

断言四点：只改白名单外字段，摘要不变；改白名单字段，摘要变；
白名单外的值在落库行里扫不到；敏感字段只记是否变化，值不进存储。
"""

from src.audit import flush_outbox, record
from src.audit.hashing import side_digest
from src.audit.models import AuditLog
from conftest import OBJECT_ID, table_text_values

# 白名单内字段（status）与白名单外字段（nickname / internal_note）对照。
BEFORE = {
    "status": "active",
    "nickname": "虚构昵称甲",
    "internal_note": "虚构内部备注甲",
    "phone": "13800001111",
    "id_number": "110101199001010009",
    "amount_fen": 1200000,
}
AFTER_NON_WHITELIST_ONLY = {
    "status": "active",
    "nickname": "虚构昵称乙",
    "internal_note": "虚构内部备注乙",
    "phone": "13800001111",
    "id_number": "110101199001010009",
    "amount_fen": 1200000,
}
AFTER_WHITELIST_CHANGED = {
    "status": "suspended",
    "nickname": "虚构昵称甲",
    "internal_note": "虚构内部备注甲",
    "phone": "13900002222",
    "id_number": "110101199001010009",
    "amount_fen": 900000,
}


def test_non_whitelisted_change_leaves_digest_unchanged():
    """只改白名单外字段（昵称、内部备注），before/after 摘要不变。"""
    assert side_digest(BEFORE) == side_digest(AFTER_NON_WHITELIST_ONLY)


def test_whitelisted_change_changes_digest():
    """改白名单字段（status），摘要变。"""
    assert side_digest(BEFORE) != side_digest(AFTER_WHITELIST_CHANGED)


def test_non_whitelisted_value_never_stored(session, audit_ctx):
    """白名单外的值在落库行里扫不到；存的摘要等于只含白名单字段的摘要。"""
    record(
        session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更",
        before=BEFORE, after=AFTER_NON_WHITELIST_ONLY,
    )
    session.commit()
    flush_outbox(session)
    row = session.query(AuditLog).one()
    assert row.before_digest == side_digest(BEFORE)
    assert row.after_digest == side_digest(AFTER_NON_WHITELIST_ONLY)
    assert row.before_digest == row.after_digest
    for value in table_text_values(session, AuditLog):
        assert "虚构昵称" not in value
        assert "虚构内部备注" not in value


def test_sensitive_fields_only_record_changed_flag(session, audit_ctx):
    """敏感字段只记是否变化：phone 变、id_number 不变、amount_fen 变；
    三个值本身在落库行里扫不到。"""
    record(
        session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更",
        before=BEFORE, after=AFTER_WHITELIST_CHANGED,
    )
    session.commit()
    flush_outbox(session)
    row = session.query(AuditLog).one()
    assert row.sensitive_changed == {
        "phone": True,
        "id_number": False,
        "amount_fen": True,
    }
    for value in table_text_values(session, AuditLog):
        assert "13800001111" not in value
        assert "13900002222" not in value
        assert "110101199001010009" not in value
        assert "1200000" not in value
        assert "900000" not in value
