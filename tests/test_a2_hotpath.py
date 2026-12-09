"""A2 回归：邻接索引 / by_dst 索引 / 入边追踪 / PathTracer 复用 / 缓存快路径。"""

import os
from types import SimpleNamespace

import networkx as nx
import pytest

from navisv.config import NETLIST_BIN, SLANG_BIN
from navisv.drivers import DesignDriver
from navisv.graph import DesignGraph
from navisv.graph.graph_builder import GraphBuilder
from navisv.graph.path_tracer import PathTracer
from navisv.parsers.netlist_parser import NetlistEdge, NetlistNode

HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)
requires_tools = pytest.mark.skipif(
    not HAS_TOOLS, reason='slang / slang-netlist 二进制不可用'
)


def _intermediate_builder():
    """src -> 中间 Assignment -> 中间 Conditional -> dst（路径只能靠传播得到）。"""
    nodes = [
        NetlistNode(id=1, name='src', kind='Port', path='top.src', direction='In'),
        NetlistNode(id=2, name='assign', kind='Assignment'),
        NetlistNode(id=3, name='cond', kind='Conditional'),
        NetlistNode(id=4, name='dst', kind='State', path='top.dst'),
    ]
    edges = [
        NetlistEdge(source=1, target=2),
        NetlistEdge(source=2, target=3),  # 两端都无 path：传播阶段的唯一线索
        NetlistEdge(source=3, target=4),
    ]

    class FakeNetlist:
        pass

    netlist = FakeNetlist()
    netlist.nodes = nodes
    netlist.edges = edges
    netlist.get_node_by_id = lambda nid: next((n for n in nodes if n.id == nid), None)
    netlist.get_node_by_path = lambda path: next((n for n in nodes if n.path == path), None)

    builder = GraphBuilder(SimpleNamespace(root=None), netlist)
    builder.graph = nx.MultiDiGraph()
    return builder


def test_a21_intermediate_path_propagates_with_adjacency_index():
    builder = _intermediate_builder()
    builder._add_edges()
    assert builder.graph.has_edge('top.src', 'top.dst')


def test_a22_conditions_only_enrich_matching_dst():
    builder = _intermediate_builder()
    builder._add_edges()
    before = builder.graph.number_of_edges()
    builder._signal_conditions = {
        'top.dst': [{'condition': 'en', 'kind': 'if'}],
        'top.absent': [{'condition': 'ghost', 'kind': 'if'}],
    }
    builder._enrich_edges_with_conditions()

    assert builder.graph.number_of_edges() == before
    for attrs in builder.graph['top.src']['top.dst'].values():
        assert attrs['condition'] == 'en'
        assert attrs['condition_kind'] == 'if'
        assert attrs['condition_signals'] == ['en']


def test_a23_path_timing_scans_only_in_edges():
    graph = nx.MultiDiGraph()
    graph.add_edge('top.clk', 'top.q', edge_kind='PosEdge')
    graph.add_edge('top.d', 'top.q', edge_kind='None')
    # 出边也是 PosEdge；若仍全表扫描会被误认成 top.q 的时钟源。
    graph.add_edge('top.q', 'top.z', edge_kind='PosEdge')

    class FakeNetlist:
        def run_path_trace(self, src, dst):
            return {'success': True, 'stdout': 'value top.x[\nvalue top.q['}

    # x -> q 在图中没有结构路径，强制走 netlist fallback 的入边推断。
    result = PathTracer(DesignGraph(graph), FakeNetlist()).trace_full_path('top.x', 'top.q')
    assert result['source'] == 'netlist-fallback'
    assert result['status'] == 'found'
    q = next(node for node in result['result'] if node['signal'] == 'top.q')
    assert q['timing']['clock_domain'] == 'clk'
    assert q['is_register'] is True


def test_a24_path_tracer_is_lazily_reused():
    graph = nx.MultiDiGraph()
    graph.add_edge('top.a', 'top.b')
    dg = DesignGraph(graph)

    dg.trace_full_path('top.a', 'top.b')
    first = dg._get_path_tracer()
    assert first is dg._get_path_tracer()
    dg.trace_path('top.a', 'top.b')

    # 旧缓存中的 DesignGraph 没有 _path_tracer 字段，仍需可用。
    del dg._path_tracer
    assert dg._get_path_tracer() is not None


def test_a25_set_json_paths_skips_parsing(tmp_path):
    ast_json = tmp_path / 'ast.json'
    ast_json.write_text('{"design": {}}', encoding='utf-8')
    driver = DesignDriver(['/tmp/design.sv'], top='a2_cache', output_dir=str(tmp_path), cache=False)
    driver._set_json_paths()

    assert driver._ast_json_path == str(ast_json)
    assert driver._source_files == ['/tmp/design.sv']
    assert driver._ast_parser is None
    assert driver._netlist_parser is None


@requires_tools
def test_a25_cache_hit_skips_json_reparse(tmp_path, monkeypatch):
    from navisv.drivers import cache_manager
    import navisv.parsers.ast_parser as ast_mod
    import navisv.parsers.netlist_parser as net_mod

    sv = tmp_path / 'd.sv'
    sv.write_text(
        'module a2_cache(input logic clk, d, output logic q);\n'
        '  always_ff @(posedge clk) q <= d;\n'
        'endmodule\n',
        encoding='utf-8',
    )
    cache_dir = tmp_path / 'cache'
    monkeypatch.setattr(cache_manager.CacheManager, '_db_path', str(cache_dir / 'cache.db'))
    monkeypatch.setattr(cache_manager.CacheManager, '_cache_dir', str(cache_dir))

    counts = {'ast': 0, 'net': 0}
    ast_parse, net_parse = ast_mod.ASTParser.parse, net_mod.NetlistParser.parse

    def ast_spy(self, *args, **kwargs):
        counts['ast'] += 1
        return ast_parse(self, *args, **kwargs)

    def net_spy(self, *args, **kwargs):
        counts['net'] += 1
        return net_parse(self, *args, **kwargs)

    monkeypatch.setattr(ast_mod.ASTParser, 'parse', ast_spy)
    monkeypatch.setattr(net_mod.NetlistParser, 'parse', net_spy)

    first = DesignDriver([str(sv)], top='a2_cache', cache=True).build()
    assert counts == {'ast': 1, 'net': 1}, counts

    second = DesignDriver([str(sv)], top='a2_cache', cache=True).build()
    assert second.cache_hit is True
    assert second._design_graph is not None
    assert second._ast_json_path and os.path.exists(second._ast_json_path)
    assert second._source_files == [str(sv)]
    assert counts == {'ast': 1, 'net': 1}, counts
