#!/usr/bin/env python3
"""C7 机械门禁：契约不变量的反事实四件套。

模式：
  --mode repo        检查当前仓库（默认）；任何违规 rc=1
  --mode self-test   对每个检查器跑 true-positive / true-negative / mutation /
                     independent-oracle；任一期望不满足 rc=1
  --mode assert-status --check NAME --fixture clean|corrupt --expect pass|fail
                     单检查器断言（供 pytest 做跨进程 mutation 验证）

Mutation seam：环境变量 NAVISV_DISABLE_VALIDATORS=signal-resolution 等会关闭
对应检查逻辑；此时 --mode self-test 必须失败（证明测试不是空跑）。
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import networkx as nx

from navisv.graph.design_graph import DesignGraph
from navisv.validators import (
    VALIDATORS, oracle_f4_cleanup, oracle_graph_health,
    oracle_signal_resolution, validate_f4_cleanup, validate_graph_health,
    validate_signal_resolution,
)


def _graph(nodes):
    g = nx.MultiDiGraph()
    for node in nodes:
        g.add_node(node)
    return DesignGraph(g, {node: [] for node in nodes})


def _single_validator(name: str, fixture: str):
    """返回 (validator report, oracle 结论)，fixture=clean|corrupt。"""
    if name == 'signal-resolution':
        dg = _graph(['top.q'] if fixture == 'clean' else ['top.q', 'cpu.q'])
        report = validate_signal_resolution(dg, 'q', 'top.q')
        oracle = oracle_signal_resolution(dg.graph, 'q', 'top.q')
        return report, oracle
    if name == 'graph-health':
        dg = _graph(['top.q'] if fixture == 'clean' else ['top.q', 'top.top.q'])
        return validate_graph_health(dg), oracle_graph_health(dg.graph)
    if name == 'f4-cleanup':
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix='navisv_gate_'))
        target = tmp / 'cli.py'
        target.write_text(
            'print("clean")\n' if fixture == 'clean'
            else 'x = dg._signal_conditions\n',
            encoding='utf-8',
        )
        report = validate_f4_cleanup(tmp, dot_paths=['cli.py'], mangled_paths=[])
        return report, oracle_f4_cleanup(tmp, dot_paths=['cli.py'], mangled_paths=[])
    raise ValueError(f'unknown validator: {name}')


def _mutated(name: str) -> Dict[str, Any]:
    """显式关掉检查逻辑后，损坏输入必须不再被检出。"""
    if name == 'signal-resolution':
        dg = _graph(['top.q', 'cpu.q'])
        return validate_signal_resolution(dg, 'q', 'top.q', enabled=False)
    if name == 'graph-health':
        dg = _graph(['top.top.q'])
        return validate_graph_health(dg, enabled=False)
    if name == 'f4-cleanup':
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix='navisv_gate_'))
        (tmp / 'cli.py').write_text('x = dg._signal_conditions\n', encoding='utf-8')
        return validate_f4_cleanup(tmp, enabled=False,
                                   dot_paths=['cli.py'], mangled_paths=[])
    raise ValueError(f'unknown validator: {name}')


def self_test() -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    for name in VALIDATORS:
        tp, tp_oracle = _single_validator(name, 'corrupt')
        tn, tn_oracle = _single_validator(name, 'clean')
        mutation = _mutated(name)
        expectations = {
            'true_positive': tp['status'] == 'fail',
            'true_negative': tn['status'] == 'pass',
            'mutation': mutation['status'] == 'pass' and mutation['disabled'],
            'oracle_true_positive': tp_oracle is False,
            'oracle_true_negative': tn_oracle is True,
        }
        results.append({
            'check': name,
            'expectations': expectations,
            'ok': all(expectations.values()),
            'true_positive_status': tp['status'],
            'true_negative_status': tn['status'],
            'mutation_status': mutation['status'],
        })
    return {
        'status': 'ok' if all(r['ok'] for r in results) else 'fail',
        'mode': 'self-test',
        'disabled_validators': sorted(
            v.strip() for v in os.environ.get('NAVISV_DISABLE_VALIDATORS', '').split(',')
            if v.strip()
        ),
        'results': results,
    }


def repo_check() -> Dict[str, Any]:
    reports = [
        validate_f4_cleanup(ROOT),
        validate_graph_health(_graph(['top.a', 'top.q'])),
        validate_signal_resolution(_graph(['top.q']), 'q', 'top.q'),
    ]
    return {
        'status': 'ok' if all(r['status'] == 'pass' for r in reports) else 'fail',
        'mode': 'repo',
        'reports': reports,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['repo', 'self-test', 'assert-status'],
                        default='repo')
    parser.add_argument('--check', choices=list(VALIDATORS))
    parser.add_argument('--fixture', choices=['clean', 'corrupt'])
    parser.add_argument('--expect', choices=['pass', 'fail'])
    args = parser.parse_args()

    if args.mode == 'self-test':
        result = self_test()
    elif args.mode == 'repo':
        result = repo_check()
    else:
        if not (args.check and args.fixture and args.expect):
            parser.error('assert-status requires --check --fixture --expect')
        report, _ = _single_validator(args.check, args.fixture)
        matched = report['status'] == args.expect
        result = {
            'status': 'ok' if matched else 'fail',
            'mode': 'assert-status',
            'check': args.check,
            'fixture': args.fixture,
            'expected': args.expect,
            'actual': report['status'],
        }

    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
    return 0 if result['status'] == 'ok' else 1


if __name__ == '__main__':
    sys.exit(main())
