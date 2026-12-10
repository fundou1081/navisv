"""P2-1 — 跨模块虚线标注回归（DOT / Mermaid / ELK 三视图一致）。

口径：跨模块 = 节点路径第一段（top-level module）不同，统一由
``navisv.path_utils.is_cross_module`` 判定。DOT 早已 dashed，本测试锁定：
- Mermaid：跨模块边用虚线链接（-.-> / -.-），模块内边保持原样；
- ELK：边的 ``properties.cross_module`` 正确，viewer/SVG/Mermaid 导出画虚线；
- 非跨模块边逐字节不变（防止虚线口径外溢）。

全部用合成 networkx 图，不依赖 slang 二进制。
"""
import networkx as nx
import pytest

from navisv.path_utils import is_cross_module
from navisv.graph.graphviz_exporter import (
    _mermaid_link, export_dg_dot, export_risk_mermaid, export_verify_mermaid,
)
from navisv.graph.elk_exporter import ElkExporter
from navisv.tools.render_svg import _render_edge, _render_legend


# ── 共享判定 ───────────────────────────────────────────────────────────

class TestSharedDetector:
    def test_same_module(self):
        assert is_cross_module('top.u_a.q', 'top.u_b.d') is False
        assert is_cross_module('chip.cpu.q', 'chip.cpu.en') is False

    def test_different_top_level_module(self):
        # 口径 = 第一段（top-level）不同；同一 top 下的不同子模块不算跨模块
        assert is_cross_module('cpu.u_a.q', 'gpu.u_b.d') is True
        assert is_cross_module('gpu_cache_tag.q', 'gpu_cache_data.d') is True

    def test_degenerate_paths(self):
        # 与历史 _is_cross_module 一致：空串 split 后为 ['']，与非空首段不同 → True
        assert is_cross_module('', 'top.q') is True
        assert is_cross_module('top.q', '') is True
        assert is_cross_module('', '') is False

    def test_mermaid_link_override(self):
        """跨模块优先级高于线型语义；非跨模块原样返回。"""
        assert _mermaid_link('-->', False) == '-->'
        assert _mermaid_link('==>', False) == '==>'
        assert _mermaid_link('-->', True) == '-.->'
        assert _mermaid_link('==>', True) == '-.->'
        assert _mermaid_link('==', True) == '-.-'


# ── 测试图夹具 ─────────────────────────────────────────────────────────

class _DG:
    """最小 DesignGraph 替身：只提供 graph / node_attr。"""

    def __init__(self, graph):
        self.graph = graph

    def node_attr(self, node):
        return dict(self.graph.nodes[node])


def _cross_module_dg():
    """两个顶层模块 + 一条跨模块边 + 一条模块内边（同线型做对照）。

    用 combinational 线型：DOT 下它本就是 dashed，但跨模块会额外带「跨模块」
    标签；Mermaid 下组合边本是实线 -->，跨模块必须变 -.->，对照清晰。
    """
    g = nx.MultiDiGraph()
    g.add_node('m1.q', kind='State', timing='sequential', risk_level='low')
    g.add_node('m2.d', kind='Net', timing='combinational', risk_level='high')
    g.add_node('m2.en', kind='Net', timing='combinational', risk_level='low')
    # 跨模块：m1 -> m2
    g.add_edge('m1.q', 'm2.d', key=0, timing='combinational',
               edge_kind='assign', relation='assign', condition='')
    # 模块内：m2 -> m2（同线型，仅 first segment 相同）
    g.add_edge('m2.en', 'm2.d', key=0, timing='combinational',
               edge_kind='assign', relation='assign', condition='')
    return _DG(g)


# ── DOT（既有语义，锁定不回退）─────────────────────────────────────────

class TestDot:
    def test_cross_module_is_dashed(self):
        dot = export_dg_dot(_cross_module_dg(), show_legend=False)
        cross_line = [l for l in dot.splitlines() if '"m1.q" -> "m2.d"' in l][0]
        assert 'style="dashed"' in cross_line
        assert '跨模块' in cross_line

    def test_intra_module_has_no_cross_label(self):
        # 组合边在 DOT 里本就是 dashed，不存在「是否虚线」的区分；
        # 跨模块的可见标志是额外的「跨模块」标签，模块内边不应带该标签。
        dot = export_dg_dot(_cross_module_dg(), show_legend=False)
        inner_line = [l for l in dot.splitlines() if '"m2.en" -> "m2.d"' in l][0]
        assert '跨模块' not in inner_line


# ── Mermaid（P2-1 新增虚线）────────────────────────────────────────────

class TestMermaid:
    def test_risk_cross_module_edge_is_dashed(self):
        mmd = export_risk_mermaid(_cross_module_dg())
        cross = [l for l in mmd.splitlines() if l.strip().startswith('q ')]
        assert cross, mmd
        assert '-.->' in cross[0]
        assert '[跨]' in cross[0]

    def test_risk_intra_module_edge_stays_solid(self):
        mmd = export_risk_mermaid(_cross_module_dg())
        inner = [l for l in mmd.splitlines() if 'en ' in l and 'd' in l and '[跨]' not in l]
        assert inner, mmd
        assert ' -.-> ' not in inner[0]
        assert '-->' in inner[0]

    def test_verify_cross_module_edge_is_dashed(self):
        mmd = export_verify_mermaid(_cross_module_dg())
        cross = [l for l in mmd.splitlines() if 'q ' in l and '[跨]' in l]
        assert cross, mmd
        assert '-.->' in cross[0]

    def test_verify_intra_module_edge_stays_solid(self):
        mmd = export_verify_mermaid(_cross_module_dg())
        inner = [l for l in mmd.splitlines() if 'en ' in l and '[跨]' not in l]
        assert inner, mmd
        assert ' -.-> ' not in inner[0]

    def test_no_cross_module_module_prefix_unchanged(self):
        """同顶层模块下不同子模块不算跨模块（口径=第一段）。"""
        dg = _DG(nx.MultiDiGraph())
        dg.graph.add_node('chip.u_a.q', kind='State', timing='sequential')
        dg.graph.add_node('chip.u_b.d', kind='Net', timing='combinational')
        dg.graph.add_edge('chip.u_a.q', 'chip.u_b.d', key=0, timing='combinational')
        mmd = export_risk_mermaid(dg)
        edge_lines = [l for l in mmd.splitlines() if 'q ' in l and 'd' in l]
        assert edge_lines
        assert all('[跨]' not in l and ' -.-> ' not in l for l in edge_lines)


# ── ELK（P2-1 新增属性 + 下游虚线）────────────────────────────────────

class TestElk:
    def _elk_json(self):
        return ElkExporter().from_design_graph(_cross_module_dg()).to_elk_json()

    def test_cross_module_property(self):
        data = self._elk_json()
        edges = {(e['sources'][0], e['targets'][0]): e for e in data['edges']}
        cross = edges[('m1.q', 'm2.d')]
        inner = edges[('m2.en', 'm2.d')]
        assert cross['properties']['cross_module'] is True
        assert inner['properties']['cross_module'] is False

    def test_labels_unchanged(self):
        """P2-1 不改 ELK label 文本，保持既有输出字节不变。"""
        data = self._elk_json()
        for edge in data['edges']:
            assert not any('跨' in lbl['text'] for lbl in edge['labels'])

    def test_svg_edge_dashed_only_for_cross_module(self):
        edge = {'properties': {'timing': 'combinational', 'cross_module': True},
                'sections': [{'startPoint': {'x': 0, 'y': 0},
                              'endPoint': {'x': 10, 'y': 0}, 'bendPoints': []}]}
        out = '\n'.join(_render_edge(edge, 0, 0))
        assert 'stroke-dasharray="6,3"' in out
        edge['properties']['cross_module'] = False
        out2 = '\n'.join(_render_edge(edge, 0, 0))
        assert 'stroke-dasharray' not in out2

    def test_svg_legend_has_cross_module(self):
        legend = '\n'.join(_render_legend(800, 400, 20))
        assert 'Cross-module' in legend
        assert 'stroke-dasharray="6,3"' in legend


# ── viewer 资源（inline stroke + CSS 兜底 + 详情）──────────────────────

class TestViewerAssets:
    def test_viewer_js_renders_dashed_cross_module(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        js = (root / 'navisv' / 'data' / 'elk_viewer.js').read_text(encoding='utf-8')
        assert 'cross_module' in js
        assert 'stroke-dasharray="6,3"' in js
        # Mermaid 导出同样用虚线
        assert "isCross ? '-.->'" in js

    def test_viewer_css_has_cross_module_class(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        css = (root / 'navisv' / 'data' / 'elk_viewer.css').read_text(encoding='utf-8')
        assert '.edge.cross-module' in css
        assert 'stroke-dasharray' in css
