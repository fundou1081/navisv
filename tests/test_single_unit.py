"""F1 测试: --single-unit 跨文件宏、CLI 透传与 include 语义。

最小设计：
  a_defs.svh  仅定义 `DATA_W
  b_top.sv    使用 `DATA_W（没有 `include）
默认多编译单元下 slang 报 unknown macro；--single-unit 下应编译成功。
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from navisv import DesignDriver
from navisv.config import SLANG_BIN, NETLIST_BIN

# A1.4：本文件三个测试类全部依赖 slang 编译（API 建图 + CLI 调用）。
pytestmark = pytest.mark.skipif(
    not (os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)),
    reason='slang / slang-netlist 二进制不可用',
)

from navisv.drivers.cache_manager import CacheManager
from navisv.drivers.netlist_driver import NetlistDriver
from navisv.drivers.netlist_driver import NetlistDriverError
from navisv.drivers.slang_driver import SlangDriver

NAVISV_ROOT = Path(__file__).resolve().parent.parent
CLI = NAVISV_ROOT / 'cli.py'

DEFINE_CONTENT = '`define DATA_W 8\n'
TOP_CONTENT = '''module probe_top (
    input  logic             clk,
    input  logic [`DATA_W-1:0] din,
    output logic [`DATA_W-1:0] dout
);
    always @(posedge clk) dout <= din;
endmodule
'''
INCLUDE_TOP_CONTENT = '''`include "defs.svh"
module probe_include (
    input  logic             clk,
    input  logic [`DATA_W-1:0] din,
    output logic [`DATA_W-1:0] dout
);
    always @(posedge clk) dout <= din;
endmodule
'''


@pytest.fixture
def single_unit_rtl(tmp_path):
    """写多编译单元宏场景 + include 场景 + filelist。"""
    define = tmp_path / 'a_defs.svh'
    define.write_text(DEFINE_CONTENT)
    top = tmp_path / 'b_top.sv'
    top.write_text(TOP_CONTENT)

    defs = tmp_path / 'defs.svh'
    defs.write_text(DEFINE_CONTENT)
    include_top = tmp_path / 'top_include.sv'
    include_top.write_text(INCLUDE_TOP_CONTENT)

    filelist = tmp_path / 'probe.f'
    filelist.write_text(f'+incdir+{tmp_path}\n{include_top}\n')

    return {
        'dir': str(tmp_path),
        'define': str(define),
        'top': str(top),
        'files': [str(define), str(top)],
        'include_top': str(include_top),
        'filelist': str(filelist),
    }


def _run_cli(*args, expect_json=False):
    proc = subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=90,
    )
    parsed = None
    if expect_json:
        # CLI 可能在 JSON 前打印 [cache ...] 日志，逐行找到真正的 JSON 起点
        lines = proc.stdout.splitlines()
        decoder = json.JSONDecoder()
        for index, line in enumerate(lines):
            if not line.lstrip().startswith(('[', '{')):
                continue
            try:
                parsed, _ = decoder.raw_decode('\n'.join(lines[index:]))
                break
            except ValueError:
                continue
        assert parsed is not None, f'no JSON in stdout: {proc.stdout[:300]!r}'
    return proc, parsed


class TestSingleUnitApi:
    """驱动层与缓存层"""

    def test_default_fails_on_cross_file_macro(self, single_unit_rtl):
        with pytest.raises(NetlistDriverError):
            DesignDriver(
                single_unit_rtl['files'], single_unit=False,
                cache=False,
            ).build()

    def test_single_unit_builds_cross_file_macro(self, single_unit_rtl):
        dd = DesignDriver(single_unit_rtl['files'], single_unit=True, cache=False)
        dd.build()
        assert dd.success
        assert len(dd.design_graph.graph.nodes) > 0

    def test_netlist_driver_includes_flag(self, single_unit_rtl):
        cmd = NetlistDriver(single_unit_rtl['files'], single_unit=True)._build_cmd()
        assert '--single-unit' in cmd

    def test_slang_driver_includes_flag(self, single_unit_rtl):
        cmd = SlangDriver(single_unit_rtl['files'], single_unit=True)._build_cmd()
        assert '--single-unit' in cmd

    def test_cache_key_separates_modes(self, single_unit_rtl):
        files = single_unit_rtl['files']
        off = CacheManager._compute_cache_key(files, [], {}, {})
        on = CacheManager._compute_cache_key(files, [], {}, {}, single_unit=True)
        assert off != on

    def test_cache_does_not_reuse_other_mode(self, single_unit_rtl):
        files = single_unit_rtl['files']
        DesignDriver(files, single_unit=True).build()
        with pytest.raises(NetlistDriverError):
            DesignDriver(files, single_unit=False).build()


class TestSingleUnitCli:
    """CLI 透传与 help"""

    def test_check_without_flag_fails(self, single_unit_rtl):
        proc, result = _run_cli(
            '--json', 'check', *single_unit_rtl['files'], expect_json=True,
        )
        # C1: 编译失败属于 operational failure -> rc=1 且 ok=false
        assert proc.returncode == 1
        assert result['ok'] is False
        assert result['result']['success'] is False
        assert result['result']['error_count'] > 0

    def test_check_with_flag_succeeds(self, single_unit_rtl):
        proc, result = _run_cli(
            '--json', 'check', '--single-unit', *single_unit_rtl['files'],
            expect_json=True,
        )
        assert proc.returncode == 0
        assert result['result']['success'] is True
        assert result['result']['error_count'] == 0

    def test_filelist_with_single_unit(self, single_unit_rtl, tmp_path):
        filelist = tmp_path / 'single_unit.f'
        filelist.write_text(
            single_unit_rtl['define'] + '\n' + single_unit_rtl['top'] + '\n'
        )
        proc, result = _run_cli(
            '--json', 'check', '--single-unit', '-F', str(filelist),
            expect_json=True,
        )
        assert proc.returncode == 0
        assert result['result']['success'] is True

    def test_registers_with_flag(self, single_unit_rtl):
        proc, result = _run_cli(
            '--json', 'registers', '--single-unit', *single_unit_rtl['files'],
            expect_json=True,
        )
        assert proc.returncode == 0
        assert isinstance(result['result'], list)
        assert any(r['signal'].endswith('dout') for r in result['result'])

    def test_all_design_subcommands_expose_option(self):
        """源码中有 --filelist 的子命令，help 必须列出 --single-unit。"""
        source = (NAVISV_ROOT / 'cli.py').read_text()
        blocks = re.findall(
            r"sub\.add_parser\('([^']+)'((?:(?!\n    p = sub\.add_parser|\n    args = parser\.parse_args).)*)",
            source, re.S,
        )
        commands = [name for name, body in blocks if '--filelist' in body]
        assert len(commands) >= 20
        for command in commands:
            proc = subprocess.run(
                [sys.executable, str(CLI), command, '--help'],
                capture_output=True, text=True, timeout=20,
            )
            assert proc.returncode == 0, command
            assert '--single-unit' in proc.stdout, command


class TestIncludeSemantics:
    """--include/-I 与 filelist +incdir+ 的语义"""

    def test_include_dir_flag(self, single_unit_rtl):
        dd = DesignDriver(
            [single_unit_rtl['include_top']],
            include_dirs=[single_unit_rtl['dir']], cache=False,
        )
        dd.build()
        assert dd.success

    def test_filelist_incdir(self, single_unit_rtl):
        dd = DesignDriver(files=[], filelist=single_unit_rtl['filelist'], cache=False)
        dd.build()
        assert dd.success

    def test_cli_global_include_flag(self, single_unit_rtl):
        proc, result = _run_cli(
            '--include', single_unit_rtl['dir'],
            '--json', 'check', single_unit_rtl['include_top'],
            expect_json=True,
        )
        assert proc.returncode == 0
        assert result['result']['success'] is True

    def test_cli_filelist_incdir(self, single_unit_rtl):
        proc, result = _run_cli(
            '--json', 'check', '-F', single_unit_rtl['filelist'],
            expect_json=True,
        )
        assert proc.returncode == 0
        assert result['result']['success'] is True
