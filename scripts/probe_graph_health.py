#!/usr/bin/env python3
"""F3.1 图健康诊断（对应报告附录 A 的 probe_navisv_orphans.py）。

对比三种路径来源：
- netlist.nodes[].path
- netlist.edges[].symbol.path
- ASTNode.path

并输出构建后图的节点/边/孤儿节点/重复段 id/一名多 id/alias 统计。

用法:
    python scripts/probe_graph_health.py \
        --netlist /path/to/netlist.json \
        --ast-json /path/to/ast.json \
        [--source-file /path/to/top.sv ...]
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from navisv.graph.design_graph import DesignGraph
from navisv.graph.graph_builder import GraphBuilder
from navisv.parsers.ast_parser import ASTParser
from navisv.parsers.netlist_parser import NetlistParser
from navisv.path_utils import has_repeated_segment, leaf_name, normalize_path


def walk_ast(node):
    yield node
    for child in node.children:
        yield from walk_ast(child)


def build_from_files(netlist_json: str, ast_json: str,
                     source_files: Optional[List[str]] = None):
    """从已有 JSON 构建 DesignGraph，不需要重新跑 slang。"""
    netlist = NetlistParser(netlist_json).parse()
    ast = ASTParser(ast_json).parse()
    builder = GraphBuilder(
        ast, netlist,
        ast_json_path=ast_json,
        source_files=source_files or [],
    )
    graph = builder.build()
    dg = DesignGraph(graph, builder.signal_conditions, netlist_driver=None)
    return dg, netlist, ast


def analyze_graph(dg: DesignGraph, netlist=None, ast=None) -> Dict[str, Any]:
    """生成图健康报告。"""
    graph = dg.graph
    nodes = list(graph.nodes())
    isolated = [n for n in nodes if graph.degree(n) == 0]
    repeated = [n for n in nodes if has_repeated_segment(n)]

    leaf_map: Dict[str, List[str]] = defaultdict(list)
    for node in nodes:
        leaf_map[leaf_name(node)].append(node)
    multi_id = {
        leaf: sorted(paths)
        for leaf, paths in leaf_map.items()
        if len(paths) > 1
    }

    report: Dict[str, Any] = {
        'graph': {
            'nodes': len(nodes),
            'edges': graph.number_of_edges(),
            'isolated': len(isolated),
            'isolated_ids': sorted(isolated),
            'ids_with_repeated_segment': len(repeated),
            'repeated_ids': sorted(repeated),
            'leaf_names_with_multiple_ids': len(multi_id),
            'multi_id_examples': dict(sorted(multi_id.items())[:10]),
        },
        'aliases': {k: sorted(v) for k, v in dg.path_aliases.items()},
    }

    sources: Dict[str, Any] = {}
    if netlist is not None:
        netlist_paths = [n.path for n in netlist.nodes if n.path]
        symbol_paths = [
            e.symbol.get('path')
            for e in netlist.edges
            if e.symbol and e.symbol.get('path')
        ]
        canonical_netlist_paths = {normalize_path(p) for p in netlist_paths}
        sources['netlist_nodes'] = {
            'total': len(netlist_paths),
            'with_repeated_segment': sum(has_repeated_segment(p) for p in netlist_paths),
        }
        sources['edge_symbols'] = {
            'total': len(symbol_paths),
            'with_repeated_segment': sum(has_repeated_segment(p) for p in symbol_paths),
            'not_in_netlist_paths': sum(
                1 for p in symbol_paths
                if normalize_path(p) not in canonical_netlist_paths
            ),
        }
    if ast is not None and ast.root is not None:
        ast_paths = [n.path for n in walk_ast(ast.root) if n.path]
        sources['ast_nodes'] = {
            'total': len(ast_paths),
            'with_repeated_segment': sum(has_repeated_segment(p) for p in ast_paths),
        }
    if sources:
        report['sources'] = sources

    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--netlist', required=True, help='slang-netlist 的 netlist.json')
    parser.add_argument('--ast-json', required=True, help='slang --ast-json 输出')
    parser.add_argument('--source-file', action='append', default=[],
                        help='设计源文件（可重复，用于源码片段提取）')
    parser.add_argument('--gate', action='store_true',
                        help='C7: 作为门禁运行，出现重复段 id / 悬空边符号时 rc=1')
    args = parser.parse_args(argv)

    dg, netlist, ast = build_from_files(
        args.netlist, args.ast_json, args.source_file
    )
    report = analyze_graph(dg, netlist, ast)

    # C7: 诊断脚本升级为可阻断的门禁；status 字段让 CI/agent 无需解析数值。
    violations = []
    if args.gate:
        graph_stats = report['graph']
        if graph_stats['ids_with_repeated_segment']:
            violations.append(
                f"重复段 id: {graph_stats['repeated_ids'][:5]}"
            )
        edge_stats = report.get('sources', {}).get('edge_symbols')
        if edge_stats and edge_stats['not_in_netlist_paths']:
            violations.append(
                f"边符号不在 netlist 节点中: {edge_stats['not_in_netlist_paths']} 条"
            )
    report['status'] = 'fail' if violations else 'ok'
    if violations:
        report['violations'] = violations

    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    return 1 if violations else 0


if __name__ == '__main__':
    raise SystemExit(main())
