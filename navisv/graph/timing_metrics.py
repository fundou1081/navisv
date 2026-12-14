"""时序量化纯函数（T1）。

从结构图量化「寄存器/输入端口之间的纯组合链」长度。
只读取 DesignGraph 的公开属性与图数据，不缓存到实例，避免改变 pickle 兼容面。
"""

from collections import deque
from typing import Any, Deque, Dict, List, Set, Tuple

from navisv.contracts import TIMING_EDGE_KINDS

# 真实设计里组合环很多；默认限制单链展开深度，避免报告生成退化为全图枚举。
DEFAULT_MAX_HOPS = 16


def _is_sequential(dg, node: str) -> bool:
    return dg.node_attr(node).get('timing') == 'sequential'


def _is_input_port(dg, node: str) -> bool:
    attr = dg.node_attr(node)
    return attr.get('kind') == 'Port' and attr.get('direction') == 'In'


def _data_adjacency(graph) -> Dict[str, Set[str]]:
    """排除时钟/复位边后的邻接表；不改原图。"""
    adjacency: Dict[str, Set[str]] = {}
    for src, dst, data in graph.edges(data=True):
        if data.get('edge_kind') in TIMING_EDGE_KINDS:
            continue
        adjacency.setdefault(src, set()).add(dst)
    return adjacency


def analyze_combinational_chains(
    graph,
    dg,
    *,
    top_n: int = 5,
    max_hops: int = DEFAULT_MAX_HOPS,
) -> List[Dict[str, Any]]:
    """找出最长组合链，返回按 hops 降序的 top_n 条。

    定义：起点是寄存器输出或输入端口，终点是另一个寄存器；
    中间节点必须是非时序节点，边排除 clock/reset（``TIMING_EDGE_KINDS``）。

    每个 ``(source, target)`` 只保留最长的一条。``hops`` 与 ``node_count``
    口径和 P2-4 一致：hops = 边数，node_count = 节点数。
    """
    nodes = list(graph.nodes())
    sequential = {n for n in nodes if _is_sequential(dg, n)}
    sources = sequential | {n for n in nodes if _is_input_port(dg, n)}
    adjacency = _data_adjacency(graph)
    best: Dict[Tuple[str, str], List[str]] = {}

    for source in sources:
        # 每源独立 visited，避免组合环导致无限展开。
        visited: Set[str] = {source}
        queue: Deque[Tuple[str, List[str]]] = deque([(source, [source])])
        while queue:
            node, path = queue.popleft()
            if len(path) - 1 >= max_hops:
                continue
            for dst in adjacency.get(node, ()):
                if dst in visited or dst == source:
                    continue
                next_path = path + [dst]
                if dst in sequential:
                    key = (source, dst)
                    prior = best.get(key)
                    if prior is None or len(next_path) > len(prior):
                        best[key] = next_path
                    continue
                visited.add(dst)
                queue.append((dst, next_path))

    chains: List[Dict[str, Any]] = []
    for (source, target), path in best.items():
        chains.append({
            'source': source,
            'target': target,
            'hops': len(path) - 1,
            'node_count': len(path),
            'comb_nodes': max(0, len(path) - 2),
            'path': path,
        })
    chains.sort(key=lambda item: (-item['hops'], item['source'], item['target']))
    return chains[:max(0, top_n)]
