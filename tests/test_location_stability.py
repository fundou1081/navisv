"""P2-3 回归：源码 location 不随调用 cwd 改变。"""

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

DESIGN = """module loc_demo (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b0; else q <= d;
  end
endmodule
"""


@requires_tools
def test_info_location_stable_across_cwd(tmp_path):
    sv = tmp_path / 'loc_demo.sv'
    sv.write_text(DESIGN, encoding='utf-8')

    def run(cwd):
        return subprocess.run(
            [sys.executable, str(CLI), '--json', 'info', str(sv), 'loc_demo.q'],
            capture_output=True, text=True, timeout=120, cwd=str(cwd),
        )

    from_root = run(NAVISV_ROOT)
    from_tmp = run(tmp_path)
    assert from_root.returncode == 0, from_root.stderr
    assert from_tmp.returncode == 0, from_tmp.stderr
    a = json.loads(from_root.stdout)['result']['drivers'][0]['location']
    b = json.loads(from_tmp.stdout)['result']['drivers'][0]['location']
    assert a == b
    assert os.path.isabs(a.split(':')[0])
