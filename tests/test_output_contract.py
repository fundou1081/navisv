"""A1.2 回归：--json 是顶层输出契约开关，优先于 --format。

--json 下 stdout 必须是单个合法 envelope，任何 dot/mermaid/all 组合
都不能让裸图文本污染 stdout。无 slang 时整模块跳过。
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

BARE_GRAPH_PREFIXES = ('digraph', 'graph G', 'flowchart', 'graph TD', 'subgraph')


def _run(*argv):
    env = dict(os.environ)
    env['NAVISV_SLANG_BIN'] = SLANG_BIN
    env['NAVISV_NETLIST_BIN'] = NETLIST_BIN
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, cwd=str(REPO_ROOT), env=env,
    )


@pytest.mark.parametrize('fmt', ['dot', 'mermaid', 'all'])
def test_json_wins_over_format(tmp_path, fmt):
    sv = tmp_path / 'design.sv'
    sv.write_text(DESIGN, encoding='utf-8')

    p = _run('--json', '--format', fmt, 'risk', str(sv))
    assert p.returncode == 0, p.stderr[:600]

    envelope = json.loads(p.stdout)
    assert envelope['ok'] is True
    assert envelope['op'] == 'risk'
    assert isinstance(envelope['result'], dict)

    for line in p.stdout.splitlines():
        assert not line.startswith(BARE_GRAPH_PREFIXES), (
            f'裸图文本污染了 --json stdout: {line[:80]}'
        )


def test_text_format_still_emits_graph(tmp_path):
    """没有 --json 时，--format dot 仍应能输出图（保留原有文本能力）。"""
    sv = tmp_path / 'design.sv'
    sv.write_text(DESIGN, encoding='utf-8')

    p = _run('--format', 'dot', 'risk', str(sv))
    assert p.returncode == 0, p.stderr[:600]
    assert any(
        line.startswith('digraph') for line in p.stdout.splitlines()
    ), p.stdout[:400]
