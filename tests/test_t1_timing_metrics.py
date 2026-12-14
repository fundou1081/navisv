"""T1: 最长组合链量化回归。"""

import json
import sys
from pathlib import Path

import networkx as nx
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cli
from navisv.graph.design_graph import DesignGraph
from navisv.graph.path_tracer import PathTracer
from navisv.graph.report_formatters import format_timing_markdown
from navisv.graph.timing_metrics import analyze_combinational_chains


def _design_graph():
    graph = nx.MultiDiGraph()
    graph.add_node('top.clk', kind='Port', direction='In', timing='comb')
    graph.add_node('top.i', kind='Port', direction='In', timing='comb')
    for name in ('top.a', 'top.b', 'top.c', 'top.d'):
        graph.add_node(name, timing='comb')
    graph.add_node('top.q1', timing='sequential')
    graph.add_node('top.q2', timing='sequential')

    for src, dst in (
        ('top.i', 'top.a'),
        ('top.a', 'top.b'),
        ('top.b', 'top.c'),
        ('top.c', 'top.q1'),
        ('top.q1', 'top.d'),
        ('top.d', 'top.q2'),
        ('top.b', 'top.a'),  # 组合环：必须被 visited 截断
    ):
        graph.add_edge(src, dst, edge_kind='drives')
    graph.add_edge('top.clk', 'top.q1', edge_kind='PosEdge')

    return DesignGraph(graph, {node: [] for node in graph.nodes})


class TestCombinationalChains:
    def test_longest_chain_and_clock_edge_exclusion(self):
        dg = _design_graph()
        chains = analyze_combinational_chains(dg.graph, dg)
        assert chains
        top = chains[0]
        assert (top['source'], top['target']) == ('top.i', 'top.q1')
        assert top['hops'] == 4
        assert top['node_count'] == 5
        assert top['comb_nodes'] == 3
        assert top['path'] == ['top.i', 'top.a', 'top.b', 'top.c', 'top.q1']
        assert all(chain['source'] != 'top.clk' for chain in chains)
        assert all(chain['hops'] <= 4 for chain in chains)

    def test_max_hops_limits_traversal(self):
        dg = _design_graph()
        chains = analyze_combinational_chains(dg.graph, dg, max_hops=2)
        assert chains
        assert all(chain['hops'] <= 2 for chain in chains)
        assert any(chain['target'] == 'top.q2' for chain in chains)

    def test_no_data_edges_returns_empty(self):
        graph = nx.MultiDiGraph()
        graph.add_node('top.q', timing='sequential')
        dg = DesignGraph(graph, {'top.q': []})
        assert analyze_combinational_chains(graph, dg) == []

    def test_report_carries_chain_metrics(self):
        report = PathTracer(_design_graph()).generate_timing_report()
        assert report['summary']['longest_comb_hops'] == 4
        assert report['summary']['longest_comb_nodes'] == 5
        assert report['summary']['comb_chain_max_hops'] == 16
        assert report['comb_chains'][0]['target'] == 'top.q1'
        assert 'LONGEST COMBINATIONAL CHAINS' in report['report_text']
        assert 'hops=4 nodes=5 comb_nodes=3' in report['report_text']

    def test_markdown_includes_new_section(self):
        report = PathTracer(_design_graph()).generate_timing_report()
        markdown = format_timing_markdown(report)
        assert '## Longest Combinational Chains' in markdown
        assert '| Longest Comb Chain Hops | 4 |' in markdown
        assert '| i | q1 | 4 | 5 | 3 |' in markdown


class TestTimingCLI:
    def test_json_envelope_exposes_comb_chains(self, monkeypatch, capsys):
        dg = _design_graph()

        class _DummyDD:
            design_graph = dg

        class _DummySession:
            def __enter__(self):
                return _DummyDD()

            def __exit__(self, *args):
                return False

        monkeypatch.setattr(cli, 'check_tools', lambda: None)
        monkeypatch.setattr(cli, 'design_session', lambda *a, **k: _DummySession())
        monkeypatch.setattr(
            sys, 'argv', ['navisv', '--json', 'timing', 'dummy.sv'],
        )
        assert cli.main() == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload['ok'] is True
        assert payload['result']['summary']['longest_comb_hops'] == 4
        assert payload['result']['comb_chains'][0]['source'] == 'top.i'


@pytest.mark.parametrize('top_n', [0, 1, 10])
def test_top_n_is_respected(top_n):
    dg = _design_graph()
    assert len(analyze_combinational_chains(dg.graph, dg, top_n=top_n)) <= top_n
