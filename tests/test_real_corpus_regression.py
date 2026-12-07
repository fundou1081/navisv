"""gpgpum 真实语料发现的回归测试。

- P1-3：跨模块同名信号必须按当前实例作用域解析，不得静默取第一个候选。
- 其余问题的回归见 tests/test_contract_c8.py 与 scripts/check_real_corpus.py。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from navisv.config import SLANG_BIN, NETLIST_BIN
from navisv.graph.ast_analyzer import ASTAnalyzer, NodeAttr

NAVISV_ROOT = Path(__file__).resolve().parent.parent
CLI = NAVISV_ROOT / 'cli.py'

HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)
requires_tools = pytest.mark.skipif(
    not HAS_TOOLS, reason='slang / slang-netlist 二进制不可用',
)

CLOCK_FIXTURE = """module sub_a (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b0; else q <= d;
  end
endmodule
module sub_b (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b1; else q <= d;
  end
endmodule
module top (
  input logic clk_a, rst_a, da, output logic qa,
  input logic clk_b, rst_b, db, output logic qb
);
  sub_a u_a (.clk(clk_a), .rst_n(rst_a), .d(da), .q(qa));
  sub_b u_b (.clk(clk_b), .rst_n(rst_b), .d(db), .q(qb));
endmodule
"""


def _named(name):
    return {'kind': 'NamedValue', 'symbol': 'id ' + name}


def test_expr_path_prefers_current_instance_scope():
    """同名 q 在 u_b 内必须解析为 top.u_b.q，而不是字典序第一个。"""
    attrs = {'top.u_a.q': NodeAttr(), 'top.u_b.q': NodeAttr()}
    analyzer = ASTAnalyzer(None, {}, attrs)
    analyzer._current_module_path = 'top.u_b.sub_b'
    assert analyzer._extract_expr_path(_named('q')) == 'top.u_b.q'


def test_expr_path_ambiguous_candidate_returns_unknown():
    """作用域缺失且多候选时返回空串，不静默猜一个（C2/C5 unknown 口径）。"""
    attrs = {'top.u_a.q': NodeAttr(), 'top.u_b.q': NodeAttr()}
    analyzer = ASTAnalyzer(None, {}, attrs)
    analyzer._current_module_path = None
    assert analyzer._extract_expr_path(_named('q')) == ''


def test_expr_path_unique_suffix_still_resolves():
    """唯一候选的后缀匹配保持兼容，旧设计不被破坏。"""
    analyzer = ASTAnalyzer(None, {}, {'top.single.q': NodeAttr()})
    assert analyzer._extract_expr_path(_named('q')) == 'top.single.q'


@requires_tools
def test_registers_keep_per_instance_clock_domains(tmp_path):
    """两个子模块同名 clk/q：registers 必须给出两条且时钟各自归属。"""
    sv = tmp_path / 'clock_resolution.sv'
    sv.write_text(CLOCK_FIXTURE, encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, str(CLI), '--json', 'registers', str(sv)],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    envelope = json.loads(proc.stdout)
    assert envelope['ok'] is True
    by_signal = {r['signal']: r for r in envelope['result']}
    assert set(by_signal) == {'top.u_a.q', 'top.u_b.q'}
    assert by_signal['top.u_a.q']['clock'] == 'top.u_a.clk'
    assert by_signal['top.u_b.q']['clock'] == 'top.u_b.clk'
