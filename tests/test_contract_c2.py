"""C2 测试：unknown 四态、截断可观测、降级显式化。

全部用合成图/单测，不依赖 slang 二进制。
"""

import networkx as nx
import pytest

from navisv import DesignGraph
from navisv.contracts import E_TOOL_UNAVAILABLE
from navisv.graph.path_tracer import PathTracer
from navisv.graph.risk_analyzer import RiskAnalyzer, export_risk_json
from navisv.graph.signal_errors import SignalAnalysisUnavailableError
from navisv.graph.sva_aligner import SVAAligner


def _chain_graph():
    g = nx.MultiDiGraph()
    for a, b in [('top.a', 'top.b'), ('top.b', 'top.c'), ('top.c', 'top.d')]:
        g.add_edge(a, b)
    return DesignGraph(g)


class TestFourState:
    def test_healthy_graph_not_found(self):
        dg = DesignGraph(nx.MultiDiGraph())
        result = dg.canonicalize_signal('top.missing')
        assert result['status'] == 'not_found'

    def test_degraded_graph_is_unknown(self):
        dg = DesignGraph(
            nx.MultiDiGraph(),
            degraded=True,
            degradation_reason='netlist parse failed',
        )
        result = dg.canonicalize_signal('top.missing')
        assert result['status'] == 'unknown'
        assert 'netlist parse failed' in result['error']
        assert result['degraded'] is True

    def test_strict_query_raises_unavailable(self):
        dg = DesignGraph(nx.MultiDiGraph(), degraded=True, degradation_reason='broken')
        with pytest.raises(SignalAnalysisUnavailableError) as exc:
            dg.get_drivers('top.x', strict=True)
        assert exc.value.status == 'unknown'
        assert exc.value.to_dict()['error_code'] == E_TOOL_UNAVAILABLE


class TestTruncation:
    def test_depth_limit_is_reported(self):
        dg = _chain_graph()
        explained = dg.get_fanin_cone_explain('top.d', depth=1)
        assert explained['nodes'] == {'top.c'}
        assert explained['truncated'] is True
        assert 'depth limit' in explained['truncation_reason']

    def test_budget_limit_is_reported(self):
        dg = _chain_graph()
        explained = dg.get_fanin_cone_explain('top.d', depth=5, budget=1)
        assert explained['truncated'] is True
        assert 'work budget' in explained['truncation_reason']

    def test_complete_enumeration_not_truncated(self):
        dg = _chain_graph()
        explained = dg.get_fanin_cone_explain('top.d', depth=5)
        assert explained['nodes'] == {'top.a', 'top.b', 'top.c'}
        assert explained['truncated'] is False

    def test_legacy_cone_still_returns_set(self):
        dg = _chain_graph()
        assert isinstance(dg.get_fanin_cone('top.d'), set)


class TestExplicitDegradation:
    def test_path_tracer_without_driver_is_unknown(self):
        traced = PathTracer(_chain_graph()).trace_path('top.a', 'top.d')
        assert traced['status'] == 'unknown'
        assert traced['source'] == 'unavailable'

    def test_risk_centrality_failure_is_visible(self, monkeypatch):
        import navisv.graph.risk_analyzer as ra

        def boom(*args, **kwargs):
            raise RuntimeError('centrality bomb')

        monkeypatch.setattr(ra.nx, 'betweenness_centrality', boom)
        report = ra.RiskAnalyzer(_chain_graph()).analyze()
        assert report.degraded is True
        assert any('betweenness' in r for r in report.degradation_reasons)
        exported = export_risk_json(report)
        assert exported['degraded'] is True
        assert exported['degradation_reasons']

    def test_degraded_source_graph_propagates_to_risk(self):
        dg = DesignGraph(
            _chain_graph().graph, degraded=True, degradation_reason='parse failed',
        )
        report = RiskAnalyzer(dg).analyze()
        assert report.degraded is True
        assert any('parse failed' in r for r in report.degradation_reasons)

    def test_sva_align_sampling_is_exposed(self):
        metadata = SVAAligner(_chain_graph()).sampling_metadata()
        assert metadata['truncated'] is True
        assert metadata['coverage']['mode'] == 'sampled'
