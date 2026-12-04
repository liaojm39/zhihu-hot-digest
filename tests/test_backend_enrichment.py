#!/usr/bin/env python3
"""CI 门禁：自动富化 + 配额账本回归测试（backend/）。

由 .github/workflows/test.yml 的 `python tests/test_*.py` 以独立进程逐个调用；
用子进程并把 cwd 固定到仓库根，避免 sys.path / fixture 相对路径问题。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "unittest",
         "backend.test_backend", "backend.test_integration"],
        cwd=str(ROOT),
    )
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
