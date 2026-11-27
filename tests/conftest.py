"""pytest 配置：仓根进 sys.path；每个测试用全新的临时 SQLite 文件。

- 盐：固定虚构值 TEST_SALT（只用于测试），写进环境变量
  AUDIT_IP_SALT，供 hashing.get_ip_salt() 读取。
- IP：203.0.113.42（TEST-NET-3 文档用段，虚构值）。
- 业务表桩：BusinessRecord（虚构会员空间记录），只为验证
  AC1“业务回滚时审计记录也回滚”——业务写与审计写共用同一会话。
- 全部 UUID、姓名、手机号、证件号均为虚构值，不含任何真实信息。
"""

from __future__ import annotations

import os
import sys
import uuid

import pytest
from sqlalchemy import String, create_engine
from sqlalchemy.orm import Mapped, Session, mapped_column

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ["AUDIT_IP_SALT"] = "test-salt-2666-only-for-tests"

from src.audit.context import set_audit_context  # noqa: E402
from src.audit.models import AuditLog, AuditOutbox, Base  # noqa: E402

# 虚构固定值。
ORG_ID = "11111111-1111-4111-8111-111111111111"
SITE_ID = "22222222-2222-4222-8222-222222222222"
ACTOR = "虚构操作员甲"
REQUEST_ID = "req-2666-test-0001"
CLIENT_IP = "203.0.113.42"
OBJECT_ID = "33333333-3333-4333-8333-333333333333"


class BusinessRecord(Base):
    """虚构业务表桩：AC1 测试里的“业务操作”就写这张表。"""

    __tablename__ = "business_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


@pytest.fixture()
def engine(tmp_path):
    """全新临时 SQLite 文件上的 engine（建表后交出，结束时释放）。"""
    path = str(tmp_path / "test-2666.db")
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    """全新空库上的会话。"""
    sess = Session(engine)
    yield sess
    sess.close()


@pytest.fixture()
def audit_ctx():
    """进入虚构请求上下文（org / site / actor / request / IP 全齐）。"""
    with set_audit_context(
        org_id=ORG_ID,
        site_id=SITE_ID,
        actor=ACTOR,
        request_id=REQUEST_ID,
        client_ip=CLIENT_IP,
    ):
        yield


def add_business(session: Session, name: str = "虚构会员空间甲") -> BusinessRecord:
    """往会话里加一条虚构业务记录（不提交，调用方控制事务）。"""
    row = BusinessRecord(org_id=ORG_ID, site_id=SITE_ID, name=name)
    session.add(row)
    return row


def table_text_values(session: Session, model) -> list[str]:
    """把一张表全部行的全部列值转成字符串（供“表中没有明文”断言扫描）。"""
    values: list[str] = []
    for row in session.query(model).all():
        for column in model.__table__.columns:
            values.append(str(getattr(row, column.name)))
    return values
