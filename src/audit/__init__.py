"""审计写入 SDK：上下文采集与批量写入（ClawHunt #2666，S2-AUDIT-002）。

公开接口（见 src/audit/__init__.py）：

- set_audit_context(...) —— 请求上下文管理器（org_id / site_id /
  actor / request_id / client_ip）。
- record(session, action, object_type, object_id, summary,
  before=None, after=None) —— 写一条审计记录进 outbox，与业务操作
  共用调用方传入的会话与事务；本函数内不提交。
- record_many(session, entries) —— 批量写入多条（一次调用，多行
  outbox，仍在同一事务内）。
- flush_outbox(session, batch_size=100) —— 把 outbox 分批搬运到
  audit_log（批量写入的另一半：业务侧只写 outbox，搬运侧批量落库）。

安全要点：

- 客户端 IP 只存加盐摘要（HMAC-SHA-256），表中没有任何明文 IP；
  盐只从环境变量 AUDIT_IP_SALT 读取，不进代码、不进仓库。
- before / after 字典只按白名单字段生成摘要；白名单之外的字段
  不进入摘要；敏感字段（手机号、证件号、金额）只记录是否变化，
  值本身不进任何存储字段。
- 只用虚构测试数据；不连接任何真实数据库，样品验证只在临时
  SQLite 文件上跑（生产用 PostgreSQL 16，差异见 README）。
"""

from src.audit.context import get_audit_context, set_audit_context
from src.audit.hashing import SENSITIVE_FIELDS, WHITELISTED_FIELDS
from src.audit.sdk import record, record_many
from src.audit.store import flush_outbox, pending_outbox_count

__all__ = [
    "WHITELISTED_FIELDS",
    "SENSITIVE_FIELDS",
    "set_audit_context",
    "get_audit_context",
    "record",
    "record_many",
    "flush_outbox",
    "pending_outbox_count",
]
