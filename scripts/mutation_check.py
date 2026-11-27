#!/usr/bin/env python3
"""变异自证：两处关键防护各做一次变异，对应测试必须变红。

- A 相：原代码跑全量 pytest，期望 exit 0。
- B1 相：复制整仓到临时目录，把 salted_ip_digest 改成直接返回
  明文 IP，用复制仓跑 tests/test_ac2_ip_digest.py，期望 exit != 0
  （摘要等于 HMAC 的断言与“表中无明文 IP”的断言会失败）。
- B2 相：另复制一份整仓，把 _whitelisted_view 的白名单过滤去掉
  （全部字段都进摘要），用复制仓跑 tests/test_ac3_whitelist.py，
  期望 exit != 0（只改白名单外字段摘要不变的断言会失败）。
- C 相：原代码重跑全量 pytest，期望 exit 0。
- 全程不改仓库内的 hashing.py：前后各算一次 SHA256 并打印。
- 本脚本只打印结果；调用方把原始 stdout 存入 evidence/mutation-check-20261127.log。
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HASHING = os.path.join(ROOT, "src", "audit", "hashing.py")

B1_TARGET = '    return hmac.new(key, ip.encode("utf-8"), hashlib.sha256).hexdigest()'
B1_MUTATED = '    return ip  # MUTATED: 明文 IP（变异自证 B1）'

B2_TARGET = "    return {k: data[k] for k in sorted(data) if k in WHITELISTED_FIELDS}"
B2_MUTATED = "    return {k: data[k] for k in sorted(data)}  # MUTATED: 白名单失效（变异自证 B2）"


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def run(cmd: list[str], cwd: str) -> tuple[int, str]:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def mutated_run(target: str, mutated: str, test_path: str, label: str) -> int:
    """复制整仓、做一处变异、跑指定测试文件，返回 exit code。"""
    code = -1
    with tempfile.TemporaryDirectory(prefix="2666-mutation-") as tmp:
        copy_root = os.path.join(tmp, "repo")
        shutil.copytree(
            ROOT,
            copy_root,
            ignore=shutil.ignore_patterns(
                ".venv", ".git", "__pycache__", ".pytest_cache", "evidence"
            ),
        )
        mutated_file = os.path.join(copy_root, "src", "audit", "hashing.py")
        with open(mutated_file, encoding="utf-8") as f:
            text = f.read()
        assert target in text, f"变异目标行在复制仓里找不到，变异未生效（{label}）"
        with open(mutated_file, "w", encoding="utf-8") as f:
            f.write(text.replace(target, mutated))
        code, out = run(
            [sys.executable, "-m", "pytest", test_path, "-q"],
            cwd=copy_root,
        )
        print(out, end="")
        print(f"{label} exit={code}")
    return code


def main() -> int:
    before = sha256(HASHING)
    print(f"hashing.py sha256 before: {before}")

    print("=== PHASE A: 原代码全量 pytest ===")
    code_a, out_a = run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    print(out_a, end="")
    print(f"PHASE A exit={code_a}")

    print("=== PHASE B1: 变异 IP 摘要为明文，跑 test_ac2_ip_digest.py ===")
    code_b1 = mutated_run(B1_TARGET, B1_MUTATED, "tests/test_ac2_ip_digest.py", "PHASE B1")

    print("=== PHASE B2: 变异白名单失效，跑 test_ac3_whitelist.py ===")
    code_b2 = mutated_run(B2_TARGET, B2_MUTATED, "tests/test_ac3_whitelist.py", "PHASE B2")

    after = sha256(HASHING)
    print(f"hashing.py sha256 after: {after}")
    print(f"hashing.py unchanged: {before == after}")

    print("=== PHASE C: 恢复原代码，全量 pytest ===")
    code_c, out_c = run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    print(out_c, end="")
    print(f"PHASE C exit={code_c}")

    ok = code_a == 0 and code_b1 != 0 and code_b2 != 0 and code_c == 0 and before == after
    print(f"MUTATION CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
