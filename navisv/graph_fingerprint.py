"""C6: 规范化图指纹（重构指纹 / 确定性基线）。

指纹只取决于图的语义内容（节点 id、节点属性、边端点与边属性），
不取决于 NetworkX 插入顺序、PYTHONHASHSEED、临时目录或构建耗时。

用途：
- 重构前后对同一语料比较指纹，判断语义是否漂移；
- 双次构建 byte-identical 回归的证据源；
- C7 机械门禁的输入。

注意：这是「规范化序列化」的指纹，不是编译结果的证明；真实语料证据等级
另见 docs/CLAIMS.md。
"""

import hashlib
import json
from typing import Any, Dict, Optional

FINGERPRINT_VERSION = '1.0'


def _stable(value: Any) -> Any:
    """把任意属性值转成可稳定序列化的形式（集合一律排序）。"""
    if isinstance(value, (set, frozenset)):
        return [_stable(v) for v in sorted(value, key=str)]
    if isinstance(value, dict):
        return {str(k): _stable(value[k]) for k in sorted(value, key=str)}
    if isinstance(value, (list, tuple)):
        return [_stable(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def canonical_graph_payload(graph) -> Dict[str, Any]:
    """生成排序稳定的图描述，供 hash / diff / 存档复用。"""
    nodes = [
        {'id': str(node), 'attributes': _stable(dict(graph.nodes[node]))}
        for node in sorted(graph.nodes, key=str)
    ]
    edges = []
    for u, v, key, data in graph.edges(keys=True, data=True):
        edges.append({
            'source': str(u),
            'target': str(v),
            'key': str(key),
            'attributes': _stable(dict(data)),
        })
    edges.sort(key=lambda e: (e['source'], e['target'], e['key'],
                              json.dumps(e['attributes'], sort_keys=True,
                                         ensure_ascii=False)))
    return {
        'fingerprint_version': FINGERPRINT_VERSION,
        'node_count': len(nodes),
        'edge_count': len(edges),
        'nodes': nodes,
        'edges': edges,
    }


def canonical_graph_hash(graph, dg=None) -> str:
    """返回图的 sha256 指纹；dg 参数可传 DesignGraph 实例。"""
    raw_graph = getattr(dg, 'graph', graph) if dg is not None else graph
    payload = canonical_graph_payload(raw_graph)
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(blob).hexdigest()


def graph_fingerprint(graph, dg=None) -> Dict[str, Any]:
    """可读的指纹报告（含计数与 hash），供门禁/台账引用。"""
    raw_graph = getattr(dg, 'graph', graph) if dg is not None else graph
    return {
        'fingerprint_version': FINGERPRINT_VERSION,
        'node_count': raw_graph.number_of_nodes(),
        'edge_count': raw_graph.number_of_edges(),
        'sha256': canonical_graph_hash(raw_graph),
    }
