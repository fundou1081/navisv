"""C4 测试：canonical ID 全链路与单一概念权威。"""

import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from navisv import DesignGraph
from navisv.contracts import (
    CLOCK_EDGE_KINDS, DATA_EDGE_EXCLUDED, RESET_EDGE_KINDS, TIMING_EDGE_KINDS,
)
from navisv.graph.signal_errors import AmbiguousSignalError

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'


class TestCanonicalIdentity:
    def test_default_api_resolves_alias(self):
        graph = nx.MultiDiGraph()
        graph.add_edge('top.src', 'top.q')
        graph.nodes['top.q']['attributes'] = {'aliases': ['top.top.q']}
        dg = DesignGraph(graph)

        assert dg.resolve_path_alias('top.top.q') == 'top.q'
        # strict=False 是默认 API，也必须走 alias，不再把旧 id 当新信号
        assert dg.get_drivers('top.top.q') == ['top.src']
        assert dg.has_node('top.top.q') is True

    def test_strict_alias_and_unknown_still_distinct(self):
        graph = nx.MultiDiGraph()
        graph.add_node('top.q', attributes={'aliases': ['top.top.q']})
        dg = DesignGraph(graph)
        assert dg.canonicalize_signal('top.top.q')['status'] == 'found'
        assert dg.canonicalize_signal('top.missing')['status'] == 'not_found'


class TestConditionAmbiguity:
    @pytest.fixture
    def dg(self):
        graph = nx.MultiDiGraph()
        conditions = {'top.cpu.x': [], 'top.gpu.x': []}
        return DesignGraph(graph, conditions)

    def test_default_keeps_legacy_shortest_match(self, dg):
        # 兼容旧行为：默认不抛，取最短（两个等长时取先出现的）
        assert dg.get_all_conditions('x') == []

    def test_strict_reports_ambiguity(self, dg):
        with pytest.raises(AmbiguousSignalError) as exc:
            dg.get_all_conditions('x', strict=True)
        assert set(exc.value.candidates) == {'top.cpu.x', 'top.gpu.x'}

    def test_unique_match_still_works(self, dg):
        assert dg.get_all_conditions('top.cpu.x', strict=True) == []


class TestSingleConceptAuthority:
    def test_edge_kind_constants(self):
        assert CLOCK_EDGE_KINDS == frozenset({'PosEdge'})
        assert RESET_EDGE_KINDS == frozenset({'NegEdge'})
        assert TIMING_EDGE_KINDS == CLOCK_EDGE_KINDS | RESET_EDGE_KINDS
        assert DATA_EDGE_EXCLUDED is TIMING_EDGE_KINDS

    def test_risk_analyzer_has_no_inline_edge_literals(self):
        source = (ROOT / 'navisv' / 'graph' / 'risk_analyzer.py').read_text()
        assert "'PosEdge'" not in source
        assert "'NegEdge'" not in source

    def test_export_risk_dot_names_are_disambiguated(self):
        risk = (ROOT / 'navisv' / 'graph' / 'risk_analyzer.py').read_text()
        viz = (ROOT / 'navisv' / 'graph' / 'graphviz_exporter.py').read_text()
        assert 'def export_risk_dot_from_report(' in risk
        assert 'def export_risk_dot(' in viz
        assert 'def export_risk_dot(' not in risk

    def test_risk_cli_still_runs_after_rename(self):
        proc = subprocess.run(
            [sys.executable, str(CLI), '--json', 'risk',
             str(ROOT / 'tests' / 'fixtures' / 'elk_counter.sv')],
            capture_output=True, text=True, timeout=120,
        )
        assert proc.returncode == 0, proc.stderr
        assert '"degraded": false' in proc.stdout
