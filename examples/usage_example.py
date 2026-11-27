"""使用示例：FastAPI 请求里用审计 SDK（虚构数据演示，可直接跑）。

演示流程（SQLite 临时文件，不连真实库）：

1. 设盐（演示值；生产须经环境变量 AUDIT_IP_SALT 注入真实盐）。
2. 建表（audit_log / audit_outbox）。
3. 模拟一次请求：中间件设上下文 -> 业务写 + audit.record()
   同一事务提交 -> 搬运工 flush_outbox() 分批落库。
4. 模拟一次回滚：业务写 + audit.record() 后回滚，两边都不留记录。

运行：python examples/usage_example.py
FastAPI 接入方式见文件末尾注释（中间件 + 后台搬运任务）。
"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 演示盐：仅用于本示例；生产盐必须经环境变量注入，不得写进代码。
os.environ.setdefault("AUDIT_IP_SALT", "demo-salt-2666-do-not-use-in-prod")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.audit import (  # noqa: E402
    flush_outbox,
    pending_outbox_count,
    record,
    record_many,
    set_audit_context,
)
from src.audit.models import AuditLog, AuditOutbox, Base  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="2666-example-") as tmp:
        engine = create_engine(f"sqlite:///{tmp}/example-2666.db")
        Base.metadata.create_all(engine)

        # --- 模拟一次成功请求：业务写 + 审计写同一事务提交 ---
        with Session(engine) as session:
            with set_audit_context(
                org_id="11111111-1111-4111-8111-111111111111",
                site_id="22222222-2222-4222-8222-222222222222",
                actor="虚构操作员甲",
                request_id="req-2666-example-0001",
                client_ip="203.0.113.42",
            ):
                # 业务操作（此处略，用一行注释代替真实业务写）与审计写
                # 共用 session：record() 只加行，不提交。
                record(
                    session,
                    "member.update",
                    "member_space",
                    "33333333-3333-4333-8333-333333333333",
                    "虚构会员空间变更",
                    before={"status": "active", "phone": "13800001111"},
                    after={"status": "suspended", "phone": "13800001111"},
                )
                # 批量写示例：一次调用再写两条。
                record_many(
                    session,
                    [
                        {
                            "action": "member.create",
                            "object_type": "member_space",
                            "object_id": "44444444-4444-4444-8444-444444444444",
                            "summary": "虚构会员空间新建",
                        },
                        {
                            "action": "member.update",
                            "object_type": "member_space",
                            "object_id": "55555555-5555-4555-8555-555555555555",
                            "summary": "虚构会员空间变更",
                            "before": {"status": "active"},
                            "after": {"status": "suspended"},
                        },
                    ],
                )
            session.commit()
        print(f"提交后 outbox 待搬运：{pending_outbox_count(Session(engine))} 行")

        # --- 搬运工：分批搬进 audit_log（每批 2 行） ---
        with Session(engine) as session:
            print(f"搬运第 1 批：{flush_outbox(session, batch_size=2)} 行")
            print(f"搬运第 2 批：{flush_outbox(session, batch_size=2)} 行")
            print(f"搬运第 3 批（应为 0）：{flush_outbox(session, batch_size=2)} 行")
            print(f"audit_log 行数：{session.query(AuditLog).count()}")

        # --- 模拟一次失败请求：业务回滚，审计记录也不留 ---
        with Session(engine) as session:
            with set_audit_context(
                org_id="11111111-1111-4111-8111-111111111111",
                site_id="22222222-2222-4222-8222-222222222222",
                actor="虚构操作员甲",
                request_id="req-2666-example-0002",
                client_ip="203.0.113.42",
            ):
                record(
                    session,
                    "member.update",
                    "member_space",
                    "33333333-3333-4333-8333-333333333333",
                    "虚构会员空间变更（回滚演示）",
                )
            session.rollback()
        with Session(engine) as session:
            print(f"回滚后 outbox 行数：{session.query(AuditOutbox).count()}（应为 0）")
            print(f"回滚后 audit_log 行数：{session.query(AuditLog).count()}（应为 3）")
        engine.dispose()


if __name__ == "__main__":
    main()

# FastAPI 接入（生产形态，伪代码，不在本示例里跑）：
#
#   @app.middleware("http")
#   async def audit_context_middleware(request, call_next):
#       org_id = request.headers.get("X-Org-Id")          # 依 S2-IAM 接口桩
#       site_id = request.headers.get("X-Site-Id")
#       actor = current_user_id(request)                  # 依 S2-IAM 身份接口
#       with set_audit_context(org_id=org_id, site_id=site_id,
#                              actor=actor, request_id=request_id(request),
#                              client_ip=request.client.host):
#           return await call_next(request)
#
#   # 业务接口内：业务写与 audit.record() 共用同一 SQLAlchemy 会话，
#   # 一起提交或一起回滚；搬运工用独立定时任务调 flush_outbox()。
