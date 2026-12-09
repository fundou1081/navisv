"""A1.1 回归：eco 命令必须遵守统一 envelope / rc / -o / --dry-run 契约。

无 slang 时整模块跳过；有 slang 时全部使用合成 fixture，不依赖真实语料。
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

SIMPLE_SV = """module eco_top (
  input  logic       clk,
  input  logic       rst_n,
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


def _run_cli(*argv):
    env = dict(os.environ)
    env['NAVISV_SLANG_BIN'] = SLANG_BIN
    env['NAVISV_NETLIST_BIN'] = NETLIST_BIN
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, cwd=str(REPO_ROOT), env=env,
    )


def _one_envelope(stdout):
    # format_cli_json 用 indent=2，stdout 是单个多行 JSON 文档。
    return json.loads(stdout)


def test_eco_missing_diff_is_envelope(tmp_path):
    """原缺口：--json eco 失败时 stdout 为空。现在必须是合法 envelope。"""
    sv = tmp_path / 'design.sv'
    sv.write_text(SIMPLE_SV, encoding='utf-8')
    p = _run_cli('--json', 'eco', str(sv))
    assert p.returncode == 1
    env = _one_envelope(p.stdout)
    assert env['ok'] is False
    assert env['op'] == 'eco'
    assert env['errors'][0]['error_code'] == 'E_INVALID_REQUEST'


def test_eco_success_envelope_and_text(tmp_path):
    """成功路径：--json 输出 envelope 且业务数据在 result；文本模式不输出 JSON。"""
    before = tmp_path / 'before.sv'
    after = tmp_path / 'after.sv'
    before.write_text(SIMPLE_SV, encoding='utf-8')
    after.write_text(SIMPLE_SV.replace('q <= din;', 'q <= {din[6:0], 1\'b0};'),
                     encoding='utf-8')

    p = _run_cli('--json', 'eco', '--before', str(before), '--after', str(after),
                 str(after))
    assert p.returncode == 0, p.stderr[:600]
    env = _one_envelope(p.stdout)
    assert env['ok'] is True
    assert env['scope']['eco_mode'] == 'impact'
    result = env['result']
    assert result['mode'] == 'impact'
    assert isinstance(result['changes'], list)
    assert isinstance(result['total_affected'], int)

    text = _run_cli('eco', '--before', str(before), '--after', str(after), str(after))
    assert text.returncode == 0
    assert 'ECO 影响分析报告' in text.stdout
    assert not text.stdout.lstrip().startswith('{')


def test_eco_output_and_dry_run(tmp_path):
    """-o 安全落地；--dry-run 不写文件且 --json stdout 仍纯净。"""
    before = tmp_path / 'before.sv'
    after = tmp_path / 'after.sv'
    before.write_text(SIMPLE_SV, encoding='utf-8')
    after.write_text(SIMPLE_SV.replace('q <= din;', 'q <= {din[6:0], 1\'b0};'),
                     encoding='utf-8')

    out = tmp_path / 'report.json'
    p = _run_cli('eco', '-o', str(out), '--before', str(before),
                 '--after', str(after), str(after))
    assert p.returncode == 0, p.stderr[:600]
    assert out.is_file()
    assert 'ECO 影响分析报告' in out.read_text(encoding='utf-8')
    assert not p.stdout.lstrip().startswith('{')

    dry = tmp_path / 'dry.json'
    p2 = _run_cli('--json', 'eco', '--dry-run', '-o', str(dry),
                  '--before', str(before), '--after', str(after), str(after))
    assert p2.returncode == 0, p2.stderr[:600]
    assert not dry.exists()
    assert _one_envelope(p2.stdout)['ok'] is True
