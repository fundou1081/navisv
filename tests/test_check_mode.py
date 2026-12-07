"""P2-2 回归：check 的 lint-only 边界必须在 envelope 中明示。"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from navisv.config import SLANG_BIN, NETLIST_BIN

NAVISV_ROOT = Path(__file__).resolve().parent.parent
CLI = NAVISV_ROOT / 'cli.py'
HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)
requires_tools = pytest.mark.skipif(
    not HAS_TOOLS, reason='slang / slang-netlist 二进制不可用',
)


@requires_tools
def test_check_declares_lint_only_scope(tmp_path):
    sv = tmp_path / 'mode.sv'
    sv.write_text('module mode_demo(input logic a, output logic b); '
                  'assign b = a; endmodule\n', encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, str(CLI), '--json', 'check', str(sv)],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    envelope = json.loads(proc.stdout)
    assert envelope['scope']['check_mode'] == 'lint-only'
    assert envelope['scope']['elaborated'] is False
    assert envelope['result']['mode'] == 'lint-only'
    assert envelope['result']['elaborated'] is False
