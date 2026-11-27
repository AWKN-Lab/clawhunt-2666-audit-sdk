"""AC2：IP 只以加盐摘要存储，表中没有明文 IP（测试断言）。

断言三点：摘要值等于 HMAC-SHA-256(盐, IP)；两张表全部列值里
扫不到明文 IP；换盐则摘要变、同盐则摘要稳定。
"""

import hashlib
import hmac

from src.audit import record
from src.audit.hashing import salted_ip_digest
from src.audit.models import AuditLog, AuditOutbox
from conftest import CLIENT_IP, OBJECT_ID, table_text_values

TEST_SALT = "test-salt-2666-only-for-tests"


def test_ip_digest_is_salted_sha256(session, audit_ctx):
    """ip_digest 等于 HMAC-SHA-256(测试盐, 203.0.113.42)。"""
    record(session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更")
    session.commit()
    row = session.query(AuditOutbox).one()
    expected = hmac.new(
        TEST_SALT.encode("utf-8"), CLIENT_IP.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    assert row.ip_digest == expected
    assert len(row.ip_digest) == 64


def test_no_plaintext_ip_in_tables(session, audit_ctx):
    """outbox 与 audit_log 全部列值里都没有明文 IP；且表上根本没有 IP 列。"""
    assert "client_ip" not in AuditLog.__table__.columns
    assert "ip" not in AuditLog.__table__.columns
    assert "client_ip" not in AuditOutbox.__table__.columns
    assert "ip" not in AuditOutbox.__table__.columns
    record(session, "member.update", "member_space", OBJECT_ID, "虚构会员空间变更")
    session.commit()
    # 先扫 outbox（行还在），再搬运后扫 audit_log。
    for value in table_text_values(session, AuditOutbox):
        assert CLIENT_IP not in value
    from src.audit import flush_outbox

    flush_outbox(session)
    for value in table_text_values(session, AuditLog):
        assert CLIENT_IP not in value
    for value in table_text_values(session, AuditOutbox):
        assert CLIENT_IP not in value


def test_digest_changes_with_salt_and_is_deterministic():
    """同盐同 IP 摘要稳定；换盐摘要变；摘要不是明文 IP 本身。"""
    first = salted_ip_digest(CLIENT_IP, salt=TEST_SALT)
    assert first == salted_ip_digest(CLIENT_IP, salt=TEST_SALT)
    assert first != salted_ip_digest(CLIENT_IP, salt="another-test-salt")
    assert first != CLIENT_IP
    assert salted_ip_digest(None) is None
    assert salted_ip_digest("") is None
