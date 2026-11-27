#!/usr/bin/env python3
"""表结构验证：临时 SQLite 上建表，核对两张表与关键列。

- audit_log / audit_outbox 两张表存在；
- 两张表都有 ip_digest 列（64 位摘要），都没有 client_ip / ip 列；
- 两张表都有 before_digest / after_digest / sensitive_changed 列；
- 用 SDK 写一行能提交、能读回（端到端最小探活）。
本脚本只打印结果；调用方把原始 stdout 存入 evidence/schema-20261127.log。
"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("AUDIT_IP_SALT", "test-salt-2666-only-for-tests")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.audit import record  # noqa: E402
from src.audit.context import set_audit_context  # noqa: E402
from src.audit.models import AuditLog, AuditOutbox, Base  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="2666-schema-") as tmp:
        engine = create_engine(f"sqlite:///{tmp}/schema-2666.db")
        Base.metadata.create_all(engine)
        tables = set(Base.metadata.tables)
        print(f"tables: {sorted(tables)}")
        assert "audit_log" in tables, "audit_log 表缺失"
        assert "audit_outbox" in tables, "audit_outbox 表缺失"
        for model in (AuditLog, AuditOutbox):
            cols = set(model.__table__.columns.keys())
            print(f"{model.__tablename__} columns: {sorted(cols)}")
            for required in (
                "id", "org_id", "site_id", "created_at", "created_by",
                "updated_at", "deleted_at", "action", "object_type",
                "object_id", "summary", "actor", "request_id", "ip_digest",
                "before_digest", "after_digest", "sensitive_changed",
                "occurred_at",
            ):
                assert required in cols, f"{model.__tablename__} 缺列 {required}"
            assert "client_ip" not in cols, f"{model.__tablename__} 有明文 IP 列 client_ip"
            assert "ip" not in cols, f"{model.__tablename__} 有明文 IP 列 ip"
        with Session(engine) as session:
            with set_audit_context(
                org_id="11111111-1111-4111-8111-111111111111",
                site_id="22222222-2222-4222-8222-222222222222",
                actor="虚构操作员甲",
                request_id="req-2666-schema-0001",
                client_ip="203.0.113.42",
            ):
                record(
                    session, "member.update", "member_space",
                    "33333333-3333-4333-8333-333333333333", "虚构会员空间变更",
                )
            session.commit()
            count = session.query(AuditOutbox).count()
            print(f"outbox rows after probe record: {count}")
            assert count == 1, "探活写入后 outbox 应为 1 行"
        engine.dispose()
    print("SCHEMA CHECK: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
