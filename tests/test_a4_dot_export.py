"""A4.3 — DOT 导出归属统一后的契约回归。

两份 DOT 实现是**不同输出契约**（基础图 vs 风险/验证增强图），A4.3 只统一归属：
基础渲染从 design_graph.py 迁入 graphviz_exporter.py，DesignGraph 保留筛选入口。
本测试用固定图逐字节锁定基础导出，确保迁出没有改变任何输出。
"""
import hashlib
from pathlib import Path

import networkx as nx

from navisv.graph.design_graph import DesignGraph
from navisv.graph.graphviz_exporter import export_basic_dot, export_dg_dot

ROOT = Path(__file__).resolve().parents[1]


def _fixed_dg():
    graph = nx.MultiDiGraph()
    for node, kind, timing in [
        ('top.clk', 'Port', 'combinational'),
        ('top.d', 'Port', 'combinational'),
        ('top.en', 'Port', 'combinational'),
        ('top.n', 'Net', 'combinational'),
        ('top.q', 'State', 'sequential'),
        ('top.z', 'Net', 'combinational'),
    ]:
        graph.add_node(node, kind=kind, timing=timing)
    graph.add_edge('top.clk', 'top.q', edge_kind='PosEdge',
                   timing='sequential', relation='controls')
    graph.add_edge('top.d', 'top.n', edge_kind='None', timing='combinational')
    graph.add_edge('top.en', 'top.q', edge_kind='Condition',
                   condition='en', relation='controls')
    graph.add_edge('top.q', 'top.z', edge_kind='None', timing='sequential')
    conditions = {
        'top.q': [{
            'clock_domain': 'top.clk', 'reset_kind': 'async',
            'condition': 'en', 'kind': 'if',
        }],
    }
    return DesignGraph(graph, signal_conditions=conditions)


# 迁出前基线（固定图，sha256 逐字节锁定）
_BASELINE = {
    'full': 'de5cedb4bfa250de2a92c75cd802004b1a017fcc3f1aacfbad714abed2a89de6',
    'no_conditions': '8e4154627f175cd2203f770b78213fa12b60dd205ba83b21636b7eafb0be8dcb',
    'no_timing': 'cf087b09795ad3479a6f4d241e708b79fecf72e5adbd90c24d373a7da412887d',
}


def _digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def test_a43_basic_dot_output_unchanged():
    """委托后四种参数组合与迁出前逐字节一致。"""
    dg = _fixed_dg()
    assert _digest(dg.export_to_dot()) == _BASELINE['full']
    assert _digest(dg.export_to_dot(subgraph='top.*')) == _BASELINE['full']
    assert _digest(dg.export_to_dot(include_conditions=False)) == _BASELINE['no_conditions']
    assert _digest(dg.export_to_dot(include_timing=False)) == _BASELINE['no_timing']


def test_a43_direct_export_basic_dot_matches_delegation():
    """直接调用底层实现与 DesignGraph 委托入口输出一致。"""
    dg = _fixed_dg()
    direct = export_basic_dot(dg, list(dg.graph.nodes()))
    assert direct == dg.export_to_dot()
    assert direct.startswith('digraph design_graph {')


def test_a43_file_path_contract_preserved(tmp_path):
    """file_path 存在时写文件并返回 None；不存在时返回字符串。"""
    dg = _fixed_dg()
    path = tmp_path / 'basic.dot'
    assert dg.export_to_dot(file_path=str(path)) is None
    assert path.read_text(encoding='utf-8') == _fixed_dg().export_to_dot()


def test_a43_enhanced_dot_contract_unchanged():
    """CLI 实际使用的增强版仍是独立契约，不受基础导出迁移影响。"""
    dg = _fixed_dg()
    dot = export_dg_dot(dg, show_legend=True)
    assert dot.startswith('digraph navisv {')
    assert 'Legend' in dot
    assert 'navisv.graph.graphviz_exporter' not in dot


def test_a43_basic_renderer_has_single_home():
    """基础渲染字面量只在 graphviz_exporter 中出现，design_graph 仅保留入口。"""
    source = (ROOT / 'navisv' / 'graph' / 'design_graph.py').read_text(encoding='utf-8')
    exporter = (ROOT / 'navisv' / 'graph' / 'graphviz_exporter.py').read_text(encoding='utf-8')
    assert "'digraph design_graph {'" not in source
    assert "'digraph design_graph {'" in exporter
    assert 'export_basic_dot(' in source
    assert 'def export_basic_dot(' in exporter
