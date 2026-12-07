#!/usr/bin/env python3
"""C6/C7 门禁：规范化图指纹基线校验。

指纹来自一个固定的合成图（无需 slang），用于检测「图语义序列化」本身的漂移；
若 canonical payload 规则变化，`--update` 显式更新基线，默认任何漂移都失败。

    python scripts/check_graph_fingerprint.py            # 校验
    python scripts/check_graph_fingerprint.py --update  # 有意变更后更新基线
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import networkx as nx

from navisv.graph_fingerprint import (
    FINGERPRINT_VERSION, canonical_graph_hash, graph_fingerprint,
)

BASELINE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'docs', 'graph_fingerprint_baseline.json',
)


def reference_graph():
    """固定语义的合成图；插入顺序被刻意打乱以检验规范化。"""
    g = nx.MultiDiGraph()
    g.add_node('top.z', kind='Port', clocks={'clk_b', 'clk_a'}, rank=3)
    g.add_node('top.a', kind='Port', direction='In')
    g.add_node('top.q', kind='State', timing='sequential')
    g.add_edge('top.a', 'top.q', key='d0', relation='drives', condition='enable')
    g.add_edge('top.q', 'top.z', key='d1', relation='drives')
    g.add_edge('top.a', 'top.z', key='c0', relation='controls', edge_kind='PosEdge')
    return g


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--update', action='store_true', help='显式更新基线')
    args = parser.parse_args()

    graph = reference_graph()
    report = graph_fingerprint(graph)
    report['baseline_source'] = 'scripts/check_graph_fingerprint.py:reference_graph()'

    if args.update:
        with open(BASELINE, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False, sort_keys=True)
            f.write('\n')
        print(f'UPDATED: {BASELINE} -> {report["sha256"]}')
        return 0

    if not os.path.isfile(BASELINE):
        print(f'FAIL: missing baseline {BASELINE}', file=sys.stderr)
        return 1
    with open(BASELINE, encoding='utf-8') as f:
        expected = json.load(f)

    mismatches = [
        key for key in ('fingerprint_version', 'node_count', 'edge_count', 'sha256')
        if expected.get(key) != report.get(key)
    ]
    if mismatches:
        print(json.dumps({
            'status': 'fail',
            'mismatches': mismatches,
            'expected': {k: expected.get(k) for k in mismatches},
            'actual': {k: report.get(k) for k in mismatches},
        }, indent=2))
        return 1

    print(json.dumps({
        'status': 'ok',
        'fingerprint_version': FINGERPRINT_VERSION,
        'sha256': report['sha256'],
        'canonical_graph_hash': canonical_graph_hash(graph),
    }, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
