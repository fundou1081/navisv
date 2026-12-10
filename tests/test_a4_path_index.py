"""A4.2 — 路径解析共享底层索引回归。

共享 SuffixIndex / score_by_scope 只提供查询能力；四入口的排序口径、
四态语义、strict 歧义与 unknown 契约必须保持原样（本测试锁定）。
"""
import networkx as nx

from navisv.path_utils import SuffixIndex, score_by_scope
from navisv.graph.design_graph import DesignGraph
from navisv.graph.signal_errors import AmbiguousSignalError


def test_a42_suffix_index_preserves_insertion_order():
    index = SuffixIndex(['top.b.q', 'top.a.q', 'top.q'])
    assert index.leaf_matches('q') == ['top.b.q', 'top.a.q', 'top.q']
    assert index.leaf_matches('missing') == []


def test_a42_suffix_matches_handles_multisegment_name():
    index = SuffixIndex(['top.u_b.q', 'other.q', 'top.q', 'top.u_b.q2'])
    assert index.suffix_matches('u_b.q') == ['top.u_b.q']
    assert sorted(index.suffix_matches('q')) == ['other.q', 'top.q', 'top.u_b.q']
    assert index.suffix_matches('') == []


def test_a42_score_by_scope_is_pure_and_unknown_on_tie():
    norm = lambda part: part.split('[', 1)[0]
    scope = ['a', 'u_b[0]']
    # a.u_b.q 命中 a+u_b 两段；a.other.q 与 a.q 都只命中 a 一段 → 不唯一 → None
    assert score_by_scope(['a.other.q', 'a.q'], scope, norm) is None
    # a.u_b.q 命中两段高于 a.other.q 的一段 → 唯一胜者
    assert score_by_scope(['a.u_b.q', 'a.other.q'], scope, norm) == 'a.u_b.q'
    # 同分 tie：两条路径都只命中 u_b 一段
    assert score_by_scope(['a.u_b.q', 'b.u_b.q'], ['u_b'], norm) is None
    assert score_by_scope(['a.u_b.q'], [], norm) is None
    assert score_by_scope([], scope, norm) is None


def _dg():
    graph = nx.MultiDiGraph()
    for node in ('top.q', 'top.u_b.q', 'top.z', 'top.u_b.z'):
        graph.add_node(node, kind='State', timing='sequential')
    return DesignGraph(graph, signal_conditions={
        'top.q': [{'condition': 'en', 'kind': 'if'}],
        'top.u_b.q': [{'condition': 'load', 'kind': 'if'}],
    })


def test_a42_canonicalize_keeps_ambiguous_and_sorted():
    result = _dg().canonicalize_signal('q')
    assert result['status'] == 'ambiguous'
    assert result['matches'] == ['top.q', 'top.u_b.q']


def test_a42_condition_key_keeps_strict_and_legacy_shortest():
    dg = _dg()
    # 默认保持旧行为：min(key=len)
    assert dg._find_condition_key('q') == 'top.q'
    try:
        dg._find_condition_key('q', strict=True)
    except AmbiguousSignalError as exc:
        assert exc.candidates == ['top.q', 'top.u_b.q']
    else:
        raise AssertionError('strict 参数必须抛 AmbiguousSignalError')


def test_a42_resolve_signal_path_keeps_all_matches():
    assert _dg().resolve_signal_path('q') == ['top.q', 'top.u_b.q']


def test_a42_index_lazy_singletons_survive_old_pickle_shape():
    dg = _dg()
    assert dg._node_suffix_index is None
    assert dg._condition_suffix_index is None
    first = dg._get_node_suffix_index()
    assert dg._get_node_suffix_index() is first
    # 模拟旧缓存对象缺字段：getattr 兜底仍可惰性构建
    del dg._node_suffix_index
    assert dg._get_node_suffix_index().leaf_matches('q') == ['top.q', 'top.u_b.q']
