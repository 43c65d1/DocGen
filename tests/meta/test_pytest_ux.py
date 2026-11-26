"""开发者体验回归：``pytest --collect-only`` 不应被覆盖率门槛判失败。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_collect_only_does_not_fail_on_coverage() -> None:
    """只收集用例时不会执行测试，覆盖率必然很低；此时不应报覆盖率失败。"""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "tests/parser/test_ir_dataclass.py",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output[-2000:]
    assert "Required test coverage" not in output
