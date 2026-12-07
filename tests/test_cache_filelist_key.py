"""R4 回归：filelist 参与缓存 key，命中时可真正恢复已构建的图。"""

import json
import os
import re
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


def _design(top_name):
    return """module {top} (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b0; else q <= d;
  end
endmodule
""".format(top=top_name)


def _run(filelist):
    return subprocess.run(
        [sys.executable, str(CLI), '--json', 'registers',
         '-F', str(filelist), '--single-unit'],
        capture_output=True, text=True, timeout=120,
    )


def _key(stderr):
    match = re.search(r'key=([0-9a-f]{8})', stderr)
    return match.group(1) if match else None


@requires_tools
def test_different_filelists_do_not_share_cache(tmp_path):
    first, second = tmp_path / 'a.sv', tmp_path / 'b.sv'
    first.write_text(_design('design_a'), encoding='utf-8')
    second.write_text(_design('design_b'), encoding='utf-8')
    fl_a, fl_b = tmp_path / 'a.f', tmp_path / 'b.f'
    fl_a.write_text(str(first) + '\n', encoding='utf-8')
    fl_b.write_text(str(second) + '\n', encoding='utf-8')

    ra, rb = _run(fl_a), _run(fl_b)
    assert ra.returncode == 0, ra.stderr
    assert rb.returncode == 0, rb.stderr
    assert _key(ra.stderr) != _key(rb.stderr)
    a_signals = [r['signal'] for r in json.loads(ra.stdout)['result']]
    b_signals = [r['signal'] for r in json.loads(rb.stdout)['result']]
    assert a_signals == ['design_a.q']
    assert b_signals == ['design_b.q']


@requires_tools
def test_cache_hit_restores_graph_with_rebuilding(tmp_path):
    sv = tmp_path / 'cached.sv'
    sv.write_text(_design('cached_design'), encoding='utf-8')
    filelist = tmp_path / 'cached.f'
    filelist.write_text(str(sv) + '\n', encoding='utf-8')

    first = _run(filelist)
    assert first.returncode == 0, first.stderr
    assert '[cache SAVE]' in first.stderr
    second = _run(filelist)
    assert second.returncode == 0, second.stderr
    assert '[cache HIT]' in second.stderr
    assert '直接加载 DesignGraph（跳过 slang/netlist/图构建）' in second.stderr
    assert '重建图' not in second.stderr
    assert json.loads(first.stdout)['result'] == json.loads(second.stdout)['result']
