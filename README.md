# ClawHunt #2666 最小样品：审计写入 SDK

任务编码：**S2-AUDIT-002**。ClawHunt 工单 #2666
（会员空间平台 · 审计写入 SDK：上下文采集与批量写入），
Stage ii 数据与权限底座 · 模块：审计日志。

本仓库是投标用的**最小可验证样品**：Python 审计写入 SDK
（`audit.record(action, object_type, object_id, summary, before=None, after=None)`），
自动从请求上下文采集 org_id / site_id / actor / request_id / 客户端 IP，
写入走 outbox、与业务操作同一事务提交，另附批量写入与分批搬运。
全部用虚构测试数据，不出现任何真实客户名称与真实个人信息；
不连接任何真实数据库，验证只在临时 SQLite 文件上跑。

## 一键复跑

```bash
bash setup.sh
```

setup.sh 依次做四件事，任何一步失败都退出非零：

1. `scripts/verify_schema.py`——临时 SQLite 上建表、核对两张表与
   关键列（有 ip_digest 列、无明文 IP 列）、探活写入一行；
2. `pytest -q`——全量单元测试；
3. `scripts/mutation_check.py`——变异自证（见下）；
4. `sha256sum -c MANIFEST`——核对仓内文件清单。

实测结果（2026-11-27，Python 3.12.3，见 `evidence/` 原始日志）：

- 表结构验证：PASS。
- pytest：14 passed。
- 变异自证：PASS（IP 摘要改明文后 AC2 测试变红、白名单失效后
  AC3 测试变红，见下）。
- MANIFEST：全部文件 SHA256 核对通过。

使用示例：`python examples/usage_example.py`（一次成功提交 + 分批
搬运 + 一次回滚演示，SQLite 临时文件）。

## 接口

```python
from src.audit import set_audit_context, record, record_many, flush_outbox

with set_audit_context(org_id=..., site_id=..., actor=...,
                       request_id=..., client_ip=...):
    record(session, "member.update", "member_space", object_id, "虚构会员空间变更",
           before={"status": "active", "phone": "13800001111"},
           after={"status": "suspended", "phone": "13800001111"})
    record_many(session, [ {...}, {...} ])  # 批量写多条，同一事务
    session.commit()  # 业务写与审计写一起提交；回滚则一起消失

flush_outbox(session, batch_size=100)  # 搬运工：分批搬进 audit_log
```

`record()` / `record_many()` 只往调用方传入的会话里加行，不提交、
不开新事务；提交与回滚由调用方控制——业务回滚时审计记录也回滚，
这就是 AC1 的实现方式。

## 表结构说明

### audit_outbox（待搬运，写入起点）

| 列 | 类型 | 说明 |
|---|---|---|
| id | String(36)，PK | 主键 UUID |
| org_id / site_id | String(36)，非空 | 组织 / 会所（上下文采集） |
| action | String(100)，非空 | 动作，如 member.update |
| object_type / object_id | String(100)，非空 | 对象类型 / 对象 id |
| summary | String(500)，非空 | 摘要说明 |
| actor / request_id | String(100)，可空 | 操作人 / 请求 id（上下文采集） |
| ip_digest | String(64)，可空 | 客户端 IP 的加盐摘要（HMAC-SHA-256），无明文 IP 列 |
| before_digest / after_digest | String(64)，非空 | 白名单字段摘要（SHA-256） |
| sensitive_changed | JSON，非空 | 敏感字段是否变化，如 {"phone": true} |
| occurred_at | DateTime，非空 | 发生时间 |
| status / attempts | String(20) / Integer | 搬运状态 pending / 搬运尝试次数 |
| created_at / created_by / updated_at / deleted_at | — | 业务表通用字段（软删除） |

### audit_log（已落库，搬运终点）

与 audit_outbox 载荷列完全一致（共用 AuditPayloadMixin），
不含 status / attempts 两列。

## 三条安全规则（与任务描述一一对应）

1. **IP 只存加盐摘要**：`salted_ip_digest()` 用 HMAC-SHA-256，
   盐只从环境变量 `AUDIT_IP_SALT` 读取；未设置时直接报错，
   不静默 fallback。表中没有任何存明文 IP 的列。
2. **白名单摘要**：`before` / `after` 只有白名单字段进摘要。
   白名单：`status`、`membership_tier`、`space_type`、`seats_needed`。
   白名单之外的字段无论怎么变，摘要都不变。
3. **敏感字段只记是否变化**：`phone`（手机号）、`id_number`
   （证件号）、`amount_fen`（金额，分）只输出是否变化的布尔值，
   值本身不参与摘要、不进任何存储字段。

## 对接点（按任务描述，接口桩 / mock 先行）

- 身份、角色与数据范围（S2-IAM）：上下文里的 org_id / site_id /
  actor 目前由调用方（FastAPI 中间件）传入；S2-IAM 接口定稿后，
  中间件改为调真实身份接口取值，SDK 本身不用改。
  演示见 `examples/usage_example.py` 末尾的 FastAPI 接入注释。
- 搬运工 `flush_outbox()` 目前由调用方定时任务触发；生产建议
  独立后台任务按 batch_size 分批搬，失败重试靠 attempts 计数。

## 生产差异（样品验证在 SQLite 上，生产用 PostgreSQL 16）

- `sensitive_changed` 的 JSON 列：SQLite 存为 TEXT，生产建议改
  JSONB；`id` 的 String(36)：生产建议改 UUID 类型。
- 其余逻辑（同一事务、摘要算法、白名单、批量搬运）与数据库无关，
  行为一致。
- 盐 `AUDIT_IP_SALT` 由运维经环境变量注入；换盐后旧摘要无法
  与新摘要比对（这是加盐摘要的固有性质，须在运维手册里写明），
  样品测试用固定虚构盐，只用于测试。

## 数据与保密

只用虚构测试数据：IP 用 `203.0.113.42`（TEST-NET-3 文档用段），
手机号 `13800001111` / `13900002222`、证件号
`110101199001010009` 均为虚构值；交付物不出现客户名称。
