"""P2-4 测试：路径层级/跳数标注（文本 + JSON，不依赖可视化层）。

口径定义（与 README 历史把 len(path) 称"跳"的旧口径区分）：
- `edge.hop_index`: 进入该节点的第几条边，1-based；起点节点无入边，为 None。
- `summary.hops`: 边数 = 节点数 - 1；与 `summary.path_length`（节点数）并列。
"""

import json
import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from navisv import DesignGraph
from navisv.graph.path_tracer import PathTracer

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'
FIXTURE = ROOT / 'tests' / 'fixtures' / 'elk_counter.sv'


def _chain_graph(n=4):
    g = nx.MultiDiGraph()
    for i in range(n - 1):
        g.add_edge(f'top.n{i}', f'top.n{i+1}', relation='drives',
                   timing='combinational', edge_kind='None')
    return g


def _run_cli(*args):
    return subprocess.run([sys.executable, str(CLI), *args],
                          capture_output=True, text=True, timeout=180)


class TestHopIndexGraphBuilder:
    """图路径 builder (_build_trace_result) 的逐边标注。"""

    def test_hop_index_1based_and_start_none(self):
        traced = PathTracer(DesignGraph(_chain_graph(4))).trace_full_path('top.n0', 'top.n3')
        assert traced['status'] == 'found'
        path = traced['path']
        assert path[0]['edge']['hop_index'] is None
        assert [n['edge']['hop_index'] for n in path[1:]] == [1, 2, 3]

    def test_summary_hops_is_edge_count(self):
        traced = PathTracer(DesignGraph(_chain_graph(4))).trace_full_path('top.n0', 'top.n3')
        assert traced['summary']['hops'] == 3
        assert traced['summary']['path_length'] == 4
        assert traced['summary']['hops'] == traced['summary']['path_length'] - 1

    def test_single_node_path_has_zero_hops(self):
        g = nx.MultiDiGraph()
        g.add_node('top.only')
        traced = PathTracer(DesignGraph(g)).trace_full_path('top.only', 'top.only')
        assert traced['status'] == 'found'
        assert traced['summary']['hops'] == 0
        assert traced['path'][0]['edge']['hop_index'] is None

    def test_hop_index_survives_when_edge_missing_in_graph(self):
        # netlist 路径中的相邻节点在图里未必有边；hop 仍须按位置递增。
        g = nx.MultiDiGraph()
        g.add_edge('top.a', 'top.b')
        # 直接调用 builder，传一条图里不存在的节点序列。
        tracer = PathTracer(DesignGraph(g))
        traced = tracer._build_trace_result(['top.a', 'top.b', 'top.c'], 'top.a', 'top.c')
        assert [n['edge']['hop_index'] for n in traced['path']] == [None, 1, 2]
        assert traced['path'][2]['edge']['from'] is None  # 无图边，from 仍为空
        assert traced['summary']['hops'] == 2


class TestHopIndexNetlistBuilder:
    """netlist fallback builder (_build_trace_from_netlist) 的逐边标注。"""

    def test_netlist_path_has_same_hop_contract(self):
        class FakeNetlist:
            def run_path_trace(self, src, dst):
                return {'success': True,
                        'stdout': 'value top.n0[\nvalue top.n1[\nvalue top.n2[\nvalue top.n3['}

        traced = PathTracer(DesignGraph(_chain_graph(4)), FakeNetlist()).trace_full_path('top.n0', 'top.n3')
        # 图里 shortest_path 存在时优先走图；强制走 netlist builder 验证同契约。
        assert traced['source'] == 'graph'
        direct = PathTracer(DesignGraph(_chain_graph(4)))._build_trace_from_netlist(
            'value top.n0[\nvalue top.n1[\nvalue top.n2[\nvalue top.n3[', 'top.n0', 'top.n3')
        assert [n['edge']['hop_index'] for n in direct['path']] == [None, 1, 2, 3]
        assert direct['summary']['hops'] == 3
        assert direct['summary']['path_length'] == 4

    def test_netlist_not_found_has_zero_hops(self):
        direct = PathTracer(DesignGraph(_chain_graph(2)))._build_trace_from_netlist(
            'no path here', 'top.n0', 'top.n1')
        assert direct['status'] == 'not_found'
        assert direct['summary']['hops'] == 0


class TestHopIndexSummaryFallbacks:
    """失败路径的 summary 也须有 hops，保持字段一致。"""

    def test_graph_not_found_has_hops_field(self):
        g = nx.MultiDiGraph()
        g.add_node('top.a')
        traced = PathTracer(DesignGraph(g)).trace_full_path('top.a', 'top.missing')
        assert traced['success'] is False
        assert traced['summary']['hops'] == 0

    def test_batch_paths_inherit_hops(self):
        g = _chain_graph(4)
        traced = PathTracer(DesignGraph(g)).trace_paths_batch([('top.n0', 'top.n3')])
        assert traced['status'] == 'found'
        assert traced['paths'][0]['summary']['hops'] == 3


class TestHopCLI:
    """CLI 文本与 JSON 输出的跳数标注。"""

    @pytest.mark.skipif(not FIXTURE.exists(), reason='elk_counter.sv fixture 不存在')
    def test_trace_text_shows_hops(self):
        proc = _run_cli('trace', str(FIXTURE), 'counter.enable', 'counter.count')
        assert proc.returncode == 0, proc.stderr
        assert '跳' in proc.stdout
        assert 'hop=' in proc.stdout

    @pytest.mark.skipif(not FIXTURE.exists(), reason='elk_counter.sv fixture 不存在')
    def test_trace_json_has_hop_fields(self):
        # --json 是全局参数，须置于子命令之前。
        proc = _run_cli('--json', 'trace', str(FIXTURE), 'counter.enable', 'counter.count')
        assert proc.returncode == 0, proc.stderr
        env = json.loads(proc.stdout)
        assert env['ok'] is True
        res = env['result']
        assert 'hops' in res['summary']
        assert isinstance(res['summary']['hops'], int)
        # result 与 path 是同一份数据，两处都带逐边 hop_index
        for container in (res['path'], res['result']):
            assert container[0]['edge']['hop_index'] is None
            assert all(n['edge']['hop_index'] == i
                       for i, n in enumerate(container[1:], start=1))
