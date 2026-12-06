"""F3: 图可信回归测试。

覆盖：
- 重复前缀假 id / 孤儿节点 / 一名多 id
- alias 保留与旧 id 查询
- AST 与 netlist 路径口径统一
- risk 与原始图统计口径
"""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from navisv.graph.design_graph import DesignGraph
from navisv.graph.graph_builder import GraphBuilder
from navisv.graph.risk_analyzer import RiskAnalyzer, export_risk_json
from navisv.parsers.ast_parser import ASTParser
from navisv.parsers.netlist_parser import NetlistParser
from navisv.path_utils import has_repeated_segment, normalize_path
from scripts.probe_graph_health import analyze_graph, walk_ast


NETLIST = {
    "fileTable": ["top.sv"],
    "nodes": [
        {"id": 1, "name": "i", "kind": "Port", "path": "top.top.i",
         "bounds": [0, 0], "direction": "In",
         "location": {"fileIndex": 0, "line": 1, "column": 1}},
        {"id": 2, "name": "q", "kind": "State", "path": "top.top.q",
         "bounds": [0, 0], "direction": "Inout",
         "location": {"fileIndex": 0, "line": 2, "column": 1}},
        {"id": 3, "name": "o", "kind": "Port", "path": "top.o",
         "bounds": [0, 0], "direction": "Out",
         "location": {"fileIndex": 0, "line": 3, "column": 1}},
        # 同一信号的另一种（规范）写法，应合并到 top.q
        {"id": 4, "name": "q", "kind": "State", "path": "top.q",
         "bounds": [0, 0], "direction": "Inout",
         "location": {"fileIndex": 0, "line": 4, "column": 1}},
        # 无 path 的中间节点，symbol.path 是边端点，必须保留占位节点
        {"id": 5, "name": "tmp", "kind": "Net", "path": "",
         "bounds": [0, 0], "direction": "",
         "location": {"fileIndex": 0, "line": 5, "column": 1}},
        {"id": 6, "name": "z", "kind": "Port", "path": "other.z",
         "bounds": [0, 0], "direction": "Out",
         "location": {"fileIndex": 0, "line": 6, "column": 1}},
    ],
    "edges": [
        # 这个 symbol.path 只是元数据，端点已有真实 path；不应生成孤儿节点
        {"source": 1, "target": 2, "edgeKind": "None", "bounds": [0, 0],
         "symbol": {"path": "top.top.unused_boot_addr",
                    "location": {"fileIndex": 0, "line": 1, "column": 5}}},
        {"source": 2, "target": 3, "edgeKind": "None", "bounds": [0, 0],
         "symbol": {"path": "top.q",
                    "location": {"fileIndex": 0, "line": 2, "column": 5}}},
        {"source": 5, "target": 3, "edgeKind": "None", "bounds": [0, 0],
         "symbol": {"path": "top.gen[0].gen[0].tmp",
                    "location": {"fileIndex": 0, "line": 5, "column": 5}}},
        {"source": 6, "target": 1, "edgeKind": "None", "bounds": [0, 0],
         "symbol": {"path": "other.z",
                    "location": {"fileIndex": 0, "line": 6, "column": 5}}},
    ],
}

AST_JSON = {
    "design": {
        "kind": "Module",
        "name": "top",
        "body": {
            "kind": "Module",
            "name": "top",
            "members": [
                {"kind": "VariableDecl", "name": "q",
                 "sourceLocation": {"fileIndex": 0, "line": 2, "column": 1}},
                {"kind": "NamedValue", "name": "q", "symbol": "42 q",
                 "sourceLocation": {"fileIndex": 0, "line": 2, "column": 8}},
            ],
        },
    }
}


@pytest.fixture
def graph_health(tmp_path):
    netlist_path = tmp_path / 'netlist.json'
    ast_path = tmp_path / 'ast.json'
    sv_path = tmp_path / 'top.sv'
    netlist_path.write_text(json.dumps(NETLIST), encoding='utf-8')
    ast_path.write_text(json.dumps(AST_JSON), encoding='utf-8')
    sv_path.write_text('module top; endmodule\n', encoding='utf-8')

    netlist = NetlistParser(str(netlist_path)).parse()
    ast = ASTParser(str(ast_path)).parse()
    builder = GraphBuilder(
        ast, netlist,
        ast_json_path=str(ast_path),
        source_files=[str(sv_path)],
    )
    graph = builder.build()
    dg = DesignGraph(graph, builder.signal_conditions, netlist_driver=None)
    report = analyze_graph(dg, netlist, ast)
    return dg, netlist, ast, report


class TestPathNormalizer:
    @pytest.mark.parametrize('raw,expected', [
        ('top.top.q', 'top.q'),
        ('$root.top.top.q', 'top.q'),
        ('top.gen[0].gen[0].tmp', 'top.gen[0].tmp'),
        ('top.if_stage_i.if_stage_i.pc', 'top.if_stage_i.pc'),
        ('top.q', 'top.q'),
    ])
    def test_normalize_path(self, raw, expected):
        assert normalize_path(raw) == expected

    def test_has_repeated_segment(self):
        assert has_repeated_segment('top.top.q')
        assert has_repeated_segment('top.gen[0].gen[1].q')
        assert not has_repeated_segment('top.q')


class TestGraphHealth:
    def test_no_fake_ids_or_orphans(self, graph_health):
        dg, _, _, report = graph_health
        assert set(dg.nodes()) == {
            'top.i', 'top.q', 'top.o', 'top.gen[0].tmp', 'other.z',
        }
        assert report['graph']['isolated'] == 0
        assert report['graph']['ids_with_repeated_segment'] == 0
        assert report['graph']['leaf_names_with_multiple_ids'] == 0
        assert 'top.top.unused_boot_addr' not in dg.nodes()

    def test_placeholder_only_when_needed(self, graph_health):
        dg, netlist, _, _ = graph_health
        placeholders = [
            n for n in netlist.nodes if n.attributes.get('placeholder')
        ]
        assert len(placeholders) == 1
        assert placeholders[0].path == 'top.gen[0].tmp'
        assert dg.node_attr('top.gen[0].tmp')['kind'] == 'Net'

    def test_aliases_keep_old_ids_queryable(self, graph_health):
        dg, _, _, report = graph_health
        assert dg.has_node('top.top.q')
        assert dg.node_attr('top.top.q')['path'] == 'top.q'
        assert 'top.top.q' in dg.node_attr('top.q')['attributes']['aliases']
        assert dg.has_edge('top.top.q', 'top.o')
        resolved = dg.canonicalize_signal('top.top.q')
        assert resolved['status'] == 'found'
        assert resolved['matches'] == ['top.q']
        assert resolved['resolved'] == 'top.q'
        assert 'top.top.q' in report['aliases']['top.q']

    def test_ast_path_uses_canonical_id(self, graph_health):
        _, _, ast, _ = graph_health
        paths = [n.path for n in walk_ast(ast.root)]
        assert all(not has_repeated_segment(p) for p in paths)
        aliases = [
            n.attributes.get('path_alias')
            for n in walk_ast(ast.root)
            if n.attributes.get('path_alias')
        ]
        # AST 在 body 层就把重复段收敛了；后续成员不再继承假前缀
        assert 'top.top' in aliases

    def test_symbol_path_source_report(self, graph_health):
        _, _, _, report = graph_health
        sources = report['sources']
        assert sources['netlist_nodes']['with_repeated_segment'] >= 1
        assert sources['edge_symbols']['with_repeated_segment'] >= 1
        # 重复前缀元数据仍能在来源侧看到，但没有污染最终图
        assert report['graph']['ids_with_repeated_segment'] == 0


class TestRiskScope:
    def test_risk_default_matches_raw_graph(self, graph_health):
        dg, _, _, _ = graph_health
        report = RiskAnalyzer(dg).analyze()
        assert report.total_nodes == dg.graph.number_of_nodes()
        assert report.total_edges == dg.graph.number_of_edges()
        assert report.graph_nodes == dg.graph.number_of_nodes()
        assert report.graph_edges == dg.graph.number_of_edges()
        assert report.graph_metrics['scope'] == 'all'
        assert report.graph_metrics['scope_filtered'] is False

    def test_risk_scope_filter_reports_both_counts(self, graph_health):
        dg, _, _, _ = graph_health
        report = RiskAnalyzer(dg, 'top').analyze()
        assert report.total_nodes == 4
        assert report.total_nodes < report.graph_nodes
        assert report.graph_nodes == dg.graph.number_of_nodes()
        assert report.graph_edges == dg.graph.number_of_edges()
        assert report.graph_metrics['scope'] == 'top'
        assert report.graph_metrics['scope_filtered'] is True

        exported = export_risk_json(report)
        assert exported['summary']['graph_nodes'] == dg.graph.number_of_nodes()
        assert exported['summary']['scope_filter'] == 'top'
