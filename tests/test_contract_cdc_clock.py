"""P1-1 回归：cdc / clock-stats 的 --json 契约与 filelist 支持。"""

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

DESIGN = """module sub (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b0; else q <= d;
  end
endmodule
module top (
  input logic clk, rst_n, d,
  output logic q
);
  sub u_sub (.clk(clk), .rst_n(rst_n), .d(d), .q(q));
endmodule
"""


def _run(*args):
    return subprocess.run(
        [sys.executable, str(CLI), '--json', *args],
        capture_output=True, text=True, timeout=120,
    )


def _assert_envelope(proc, op):
    assert proc.returncode in (0, 1), (proc.returncode, proc.stderr)
    assert 'Traceback (most recent call last)' not in proc.stderr
    envelope = json.loads(proc.stdout)
    assert envelope['op'] == op
    assert envelope['ok'] is (proc.returncode == 0)
    assert envelope['status'] in ('ok', 'error')
    return envelope


@requires_tools
@pytest.mark.parametrize('op', ['cdc', 'clock-stats'])
def test_cdc_clock_filelist_json_contract(tmp_path, op):
    sv = tmp_path / 'design.sv'
    sv.write_text(DESIGN, encoding='utf-8')
    filelist = tmp_path / 'design.f'
    filelist.write_text(str(sv) + '\n', encoding='utf-8')
    proc = _run(op, '-F', str(filelist), '--single-unit')
    _assert_envelope(proc, op)


@requires_tools
@pytest.mark.parametrize('op', ['cdc', 'clock-stats'])
def test_cdc_clock_file_json_contract(tmp_path, op):
    sv = tmp_path / 'design.sv'
    sv.write_text(DESIGN, encoding='utf-8')
    proc = _run(op, str(sv))
    _assert_envelope(proc, op)
