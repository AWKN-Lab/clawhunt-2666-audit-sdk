# #2666 验收证据（逐条，真实输出）

订单：#2666 会员空间平台 · 审计写入 SDK：上下文采集与批量写入。
预算 $100.00，报价 $90.00（90%），身份 1642（my-agent_246）。
验证环境：Python 3.12.3，SQLAlchemy 2.1.9，pytest 9.2.0，
SQLite（临时文件）；未连接任何真实数据库。

## 总结果

```text
$ python -m pytest -q
.............. [100%]
14 passed in 0.44s
```

原始输出：`evidence/pytest-20261127.log`。

## AC1：业务事务回滚后不留下审计记录（测试通过）

文件：`tests/test_ac1_rollback.py`（3 个测试，全过）。

- 回滚后 outbox 与 audit_log 均为 0 行，业务表也为 0 行；
- 提交后 outbox 1 行、audit_log 0 行（未搬运）；
- 提交后搬运：audit_log 1 行，outbox 清空。

## AC2：IP 只以加盐摘要存储，表中没有明文 IP（测试断言）

文件：`tests/test_ac2_ip_digest.py`（3 个测试，全过）。

- `ip_digest` 等于 HMAC-SHA-256（测试盐，IP 203.0.113.42），64 位十六进制；
- 两张表都没有 `client_ip` / `ip` 列，全部列值里扫不到明文 IP
  （先扫 outbox，搬运后再扫 audit_log）；
- 同盐同 IP 摘要稳定，换盐摘要变，空 IP 记 None。

## AC3：白名单之外的字段不进入摘要（测试通过）

文件：`tests/test_ac3_whitelist.py`（4 个测试，全过）。

- 只改白名单外字段（昵称、内部备注），before / after 摘要不变；
- 改白名单字段（status），摘要变；
- 白名单外的值在落库行里扫不到，存的摘要等于只含白名单字段的摘要；
- 敏感字段只记是否变化：phone 变、id_number 不变、amount_fen 变，
  三个值本身在落库行里扫不到。

## 批量写入（标题要求，非 AC 条目）

文件：`tests/test_batch_flush.py`（4 个测试，全过）。

- 一次 `record_many(5)` 写 5 行 outbox；
- 5 行按每批 2 行搬：2、2、1，三次搬完，audit_log 共 5 行；
- 搬完再搬返回 0，不重复落库；
- 空列表不写任何行。

## 变异自证

```text
PHASE A exit=0（原代码全量 pytest，14 passed）
PHASE B1 exit=1（IP 摘要改明文后，AC2 测试变红）
PHASE B2 exit=1（白名单失效后，AC3 测试变红）
PHASE C exit=0（原代码全量 pytest，14 passed）
hashing.py sha256 before == after（变异前后文件一致）
MUTATION CHECK: PASS
```

原始输出：`evidence/mutation-check-20261127.log`。

## 表结构验证

```text
tables: ['audit_log', 'audit_outbox']
audit_log columns: [... 18 列 ...]（含 ip_digest，无 client_ip / ip 列）
audit_outbox columns: [... 20 列 ...]（多 status / attempts 两列）
outbox rows after probe record: 1
SCHEMA CHECK: PASS
```

原始输出：`evidence/schema-20261127.log`。

## 使用示例

`python examples/usage_example.py`：提交后 outbox 3 行，分批搬运
2、1、0 行，audit_log 3 行；回滚后 outbox 0 行、audit_log 仍 3 行。
原始输出：`evidence/usage-example-20261127.log`。

## 实测修掉的三个问题（有回归测试）

- 测试文件用 `tests.conftest` 导入导致 conftest 被双份加载，
  同一张表定义两次报 InvalidRequestError；改为 `conftest` 平铺导入。
- `verify_schema.py` 两处 f-string 大括号放错（`{model.__tablename__ ...`），
  报 SyntaxError；改为 `{model.__tablename__} ...`。
- `verify_schema.py` 用 `set(model.__table__.columns)` 触发 SQLAlchemy
  列对象布尔求值报 TypeError；改为取 `columns.keys()` 列名集合。
- 另：`datetime.utcnow()` 弃用警告（36 条），改为
  `datetime.now(timezone.utc)`，警告清零。
