"""F2 测试: 统一信号解析、严格错误契约、scope AST 兼容与 result 错误模型。

大部分测试用合成 networkx 图，不依赖 slang；CLI / 真实 scope 测试在
工具不可用时 skip。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from navisv import DesignGraph, SignalNotFoundError, AmbiguousSignalError
from navisv.config import SLANG_BIN, NETLIST_BIN
from navisv.graph.path_tracer import PathTracer
from navisv.parsers.ast_parser import ASTParser

NAVISV_ROOT = Path(__file__).resolve().parent.parent
CLI = NAVISV_ROOT / 'cli.py'

HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)
requires_tools = pytest.mark.skipif(
    not HAS_TOOLS, reason='slang / slang-netlist 二进制不可用',
)

QUERY_METHODS = (
    'get_drivers', 'get_fanin_cone', 'get_fanout_cone',
    'get_loads', 'get_loads_with_timing',
)


@pytest.fixture
def dg():
    """不依赖 slang 的合成图：两个模块各有一条 a→result 边。"""
    graph = nx.MultiDiGraph()
    timing = {
        'clock_domain': 'top.clk', 'reset_kind': 'async',
        'target_kind': 'register_output',
    }
    graph.add_edge('top.cpu.a', 'top.cpu.result', timing=timing)
    graph.add_edge('top.gpu.b', 'top.gpu.result', timing=timing)
    return DesignGraph(graph)


def _run_cli(*args):
    proc = subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=120,
    )
    parsed = None
    decoder = json.JSONDecoder()
    lines = proc.stdout.splitlines()
    for index, line in enumerate(lines):
        if not line.lstrip().startswith(('[', '{')):
            continue
        try:
            parsed, _ = decoder.raw_decode('\n'.join(lines[index:]))
            break
        except ValueError:
            continue
    return proc, parsed


class TestCanonicalizeSignal:
    """F2.1 四级匹配，全部基于图节点。"""

    def test_exact_match(self, dg):
        res = dg.canonicalize_signal('top.cpu.result')
        assert res['status'] == 'found'
        assert res['matches'] == ['top.cpu.result']
        assert res['error'] is None

    def test_prefix_match(self, dg):
        res = dg.canonicalize_signal('top.cpu')
        assert res['status'] in ('found', 'ambiguous')
        assert res['matches']
        assert all(n.startswith('top.cpu.') for n in res['matches'])

    def test_unique_leaf_name(self, dg):
        res = dg.canonicalize_signal('a')
        assert res['status'] == 'found'
        assert res['matches'] == ['top.cpu.a']

    def test_ambiguous_leaf_name(self, dg):
        res = dg.canonicalize_signal('result')
        assert res['status'] == 'ambiguous'
        assert set(res['matches']) == {'top.cpu.result', 'top.gpu.result'}
        assert 'ambiguous' in res['error']

    def test_wildcard_match(self, dg):
        res = dg.canonicalize_signal('top.*.result')
        assert set(res['matches']) == {'top.cpu.result', 'top.gpu.result'}

    def test_missing_signal(self, dg):
        res = dg.canonicalize_signal('rdata_xx')
        assert res['status'] == 'not_found'
        assert res['matches'] == []
        assert '4 nodes' in res['error']

    def test_condition_only_signal_is_not_in_graph(self, dg):
        """resolve_signal_path 查条件字典，canonicalize 只查图 —— 二者不可混淆。"""
        from networkx import MultiDiGraph
        cond_dg = DesignGraph(MultiDiGraph(), {'only.condition': []})
        assert cond_dg.resolve_signal_path('only.condition') == ['only.condition']
        assert cond_dg.canonicalize_signal('only.condition')['status'] == 'not_found'


class TestStrictContract:
    """F2.2 strict 显式失败，默认兼容。"""

    @pytest.mark.parametrize('method', QUERY_METHODS)
    def test_strict_not_found(self, dg, method):
        with pytest.raises(SignalNotFoundError) as exc:
            getattr(dg, method)('rdata_xx', strict=True)
        assert exc.value.status == 'not_found'
        assert exc.value.query == 'rdata_xx'

    @pytest.mark.parametrize('method', QUERY_METHODS)
    def test_strict_ambiguous(self, dg, method):
        with pytest.raises(AmbiguousSignalError) as exc:
            getattr(dg, method)('result', strict=True)
        assert exc.value.status == 'ambiguous'
        assert set(exc.value.candidates) == {'top.cpu.result', 'top.gpu.result'}

    def test_compatible_mode_keeps_old_behavior(self, dg):
        assert dg.get_drivers('rdata_xx') == []
        assert dg.get_fanin_cone('rdata_xx') == set()
        assert dg.get_fanout_cone('rdata_xx') == set()
        assert dg.get_loads('rdata_xx') == []

    def test_strict_unique_leaf_resolves(self, dg):
        # 'result' 叶子名歧义，但加上模块前缀后唯一
        assert dg.get_drivers('top.cpu.result', strict=True) == ['top.cpu.a']
        assert dg.get_fanin_cone('top.cpu.result', strict=True) == {'top.cpu.a'}

    def test_strict_unique_leaf_from_short_name(self, dg):
        # 'b' 只在 top.gpu.b 出现，strict 应解析到完整 id
        assert dg.get_loads('b', strict=True) == ['top.gpu.result']

    def test_error_to_dict(self, dg):
        with pytest.raises(AmbiguousSignalError) as exc:
            dg.get_drivers('result', strict=True)
        payload = exc.value.to_dict()
        assert payload['status'] == 'ambiguous'
        assert len(payload['candidates']) == 2


class TestResultContract:
    """F2.5 {result, status, error} 错误模型。"""

    def test_found_has_result(self, dg):
        out = PathTracer(dg).trace_full_path('top.cpu.a', 'top.cpu.result')
        assert out['status'] == 'found'
        assert out['error'] is None
        assert out['result'] == out['path']

    def test_not_found_has_result(self, dg):
        out = PathTracer(dg).trace_full_path('rdata_xx', 'top.cpu.result')
        assert out['status'] == 'not_found'
        assert out['result'] is None
        assert out['error']

    def test_batch_has_result(self, dg):
        out = PathTracer(dg).trace_paths_batch([
            ('top.cpu.a', 'top.cpu.result'),
            ('nope', 'top.gpu.result'),
        ])
        assert 'result' in out
        assert len(out['result']) == 2


FULL_AST = {
    'design': {
        'kind': 'Root', 'name': '$root',
        'body': [
            {'kind': 'Instance', 'name': 'top',
             'body': [{'kind': 'Port', 'name': 'clk'}]},
        ],
    },
    'definitions': {},
}
SCOPE_AST = {
    'name': 'top', 'kind': 'Instance', 'addr': 'top',
    'body': [{'kind': 'Port', 'name': 'clk'}],
    'connections': [],
}


class TestAstShapes:
    """F2.4 full / scope 两种 AST JSON 形状。"""

    @pytest.mark.parametrize('payload', [FULL_AST, SCOPE_AST],
                             ids=['full', 'scope'])
    def test_both_shapes_parse(self, tmp_path, payload):
        ast_file = tmp_path / 'ast.json'
        ast_file.write_text(json.dumps(payload))
        parser = ASTParser(str(ast_file)).parse()
        assert parser.root.kind != 'Unknown'
        assert len(parser.root.children) > 0

    @requires_tools
    def test_real_slang_scope_json(self, tmp_path, uart_rtl):
        full = tmp_path / 'full.json'
        scope = tmp_path / 'scope.json'
        cmd_base = [
            SLANG_BIN, '--top', 'uart_controller', uart_rtl.controller,
        ]
        for out in (full, scope):
            cmd = cmd_base + ['--ast-json', str(out)]
            if out == scope:
                cmd += ['--ast-json-scope', 'uart_controller']
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            assert proc.returncode == 0, proc.stderr[:300]

        full_root = ASTParser(str(full)).parse().root
        scope_root = ASTParser(str(scope)).parse().root
        assert full_root.kind == 'Root'
        assert scope_root.kind != 'Unknown'
        assert len(scope_root.children) > 0


class TestCliSignalErrors:
    """F2.3 CLI 未命中显式失败。"""

    @pytest.fixture(autouse=True)
    def _isolated_cache(self, tmp_path, monkeypatch):
        monkeypatch.setenv('NAVISV_CACHE_DIR', str(tmp_path / 'cache'))

    @requires_tools
    def test_unknown_signal_exits_nonzero(self, uart_rtl):
        proc, parsed = _run_cli(
            '--json', 'fanin-cone', uart_rtl.controller, 'rdata_xx',
        )
        assert proc.returncode != 0
        assert 'not found' in proc.stderr
        assert parsed['status'] == 'not_found'

    @requires_tools
    def test_ambiguous_signal_prints_candidates(self, uart_rtl):
        proc, parsed = _run_cli(
            '--json', 'fanin-cone', uart_rtl.controller, 'clk',
        )
        assert proc.returncode != 0
        assert '候选信号' in proc.stderr
        assert parsed['schema_version'] == '1.0'
        assert len(parsed['errors'][0]['candidates']) >= 2
        assert all('clk' in c for c in parsed['errors'][0]['candidates'])

    @requires_tools
    def test_unique_leaf_autoresolves(self, uart_rtl):
        proc, _ = _run_cli(
            '--json', 'fanin-cone', uart_rtl.controller, 'busy',
        )
        assert proc.returncode == 0
        assert '解析为' in proc.stderr

    @requires_tools
    def test_trace_unknown_signal(self, uart_rtl):
        proc, parsed = _run_cli(
            '--json', 'trace', uart_rtl.controller, 'rdata_xx', 'busy',
        )
        assert proc.returncode != 0
        assert parsed['status'] == 'not_found'

    @requires_tools
    def test_coverage_unknown_signal(self, uart_rtl):
        # coverage 的 signal 是可选位置参数，argparse 会把它吞进 file；
        # handler 需还原后才能走严格解析。
        proc, parsed = _run_cli(
            '--json', 'coverage', uart_rtl.controller, 'rdata_xx',
        )
        assert proc.returncode != 0
        assert parsed['status'] == 'not_found'
