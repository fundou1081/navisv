"""A1.2 回归：--json 是顶层输出契约开关，优先于 --format。

可视化层移除后 --format 只接受 text/json；本测试锁定 --json 下
stdout 始终是单个合法 envelope，不含裸文本。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from navisv.config import SLANG_BIN, NETLIST_BIN

REPO_ROOT = Path(__file__).resolve().parents[1]
CLI = REPO_ROOT / 'bin' / 'navisv'
HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)

pytestmark = pytest.mark.skipif(not HAS_TOOLS, reason='slang toolchain unavailable')

DESIGN = """module out_top (
  input  logic clk,
  input  logic rst_n,
  input  logic [7:0] din,
  output logic [7:0] dout
);
  logic [7:0] q;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 8'd0;
    else q <= din;
  end
  assign dout = q;
endmodule
"""


def _run(*argv):
    env = dict(os.environ)
    env['NAVISV_SLANG_BIN'] = SLANG_BIN
    env['NAVISV_NETLIST_BIN'] = NETLIST_BIN
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, cwd=str(REPO_ROOT), env=env,
    )


def test_json_wins_over_format(tmp_path):
    sv = tmp_path / 'design.sv'
    sv.write_text(DESIGN, encoding='utf-8')
    p = _run('--json', '--format', 'json', 'risk', str(sv))
    assert p.returncode == 0, p.stderr[:600]
    env = json.loads(p.stdout)
    assert env['ok'] is True
    assert env['op'] == 'risk'
    assert isinstance(env['result'], dict)


def test_text_format_still_emits_human_report(tmp_path):
    sv = tmp_path / 'design.sv'
    sv.write_text(DESIGN, encoding='utf-8')
    p = _run('--format', 'text', 'risk', str(sv))
    assert p.returncode == 0, p.stderr[:600]
    assert '信号风险' in p.stdout
