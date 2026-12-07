"""P1-2 回归：ast 在缓存命中后仍能返回 AST，且 -o 输出正确。"""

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

DESIGN = """module ast_demo (
  input logic clk,
  input logic [7:0] d,
  output logic [7:0] q
);
  always_ff @(posedge clk) q <= d;
endmodule
"""


def _run(*args):
    return subprocess.run(
        [sys.executable, str(CLI), '--json', 'ast', *args],
        capture_output=True, text=True, timeout=120,
    )


@pytest.fixture
def sv(tmp_path):
    path = tmp_path / 'ast_demo.sv'
    path.write_text(DESIGN, encoding='utf-8')
    return path


@requires_tools
def test_ast_succeeds_on_cache_hit(sv):
    first = _run(str(sv))
    assert first.returncode == 0, first.stderr
    second = _run(str(sv))
    assert second.returncode == 0, second.stderr
    assert 'cache HIT' in second.stderr
    env = json.loads(second.stdout)
    assert env['ok'] is True
    assert isinstance(env['result'], dict)
    assert env['result']


@requires_tools
def test_ast_output_file(sv, tmp_path):
    out = tmp_path / 'ast.json'
    proc = _run(str(sv), '-o', str(out))
    assert proc.returncode == 0, proc.stderr
    assert out.is_file()
    written = json.loads(out.read_text(encoding='utf-8'))
    envelope = json.loads(proc.stdout)
    assert written == envelope['result']
