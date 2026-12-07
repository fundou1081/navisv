"""C7: 可反事实验证的契约检查器。

每个检查器都有显式 `enabled` 开关（mutation seam）。机械门禁的自检会证明：
- true-positive：注入损坏后检查器必须报 fail；
- true-negative：干净输入必须报 pass；
- mutation：把检查逻辑关掉后，同一个损坏输入不再被检出；
- independent oracle：另一套实现独立给出同样结论。

环境变量 `NAVISV_DISABLE_VALIDATORS`（逗号分隔）可全局关闭指定检查器，
仅用于测试「关掉检查后测试必须变红」，生产门禁不得设置该变量。
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List

from navisv.path_utils import has_repeated_segment

DISABLE_ENV = 'NAVISV_DISABLE_VALIDATORS'
VALIDATORS = ('signal-resolution', 'graph-health', 'f4-cleanup')
# 与 tests/test_f4_cleanup.py 完全相同的两组口径：
# A 组禁止任何 `._signal_conditions` 直连；B 组禁止 name-mangled 私有访问。
# PathTracer / CoverageAnalyzer 里的 `self._signal_conditions` 是自己的属性，
# 不是 DesignGraph 私有旁路，因此只受 B 组约束（C7 修正过宽匹配）。
F4_DOT_SCAN_PATHS = (
    'cli.py',
    'navisv/drivers/design_driver.py',
    'scripts/probe_graph_health.py',
    'examples/01_signal_info.py',
    'examples/02_registers.py',
)
F4_MANGLED_SCAN_PATHS = (
    'navisv/graph/path_tracer.py',
    'navisv/graph/coverage_analyzer.py',
)


def is_disabled(name: str) -> bool:
    raw = os.environ.get(DISABLE_ENV, '')
    return name in {part.strip() for part in raw.split(',') if part.strip()}


def _active(name: str, enabled: bool) -> bool:
    return enabled and not is_disabled(name)


def _report(name: str, ok: bool, violations: List[str],
            evidence: Dict[str, Any], disabled: bool) -> Dict[str, Any]:
    return {
        'check': name,
        'status': 'pass' if ok else 'fail',
        'violations': sorted(violations),
        'evidence': evidence,
        'disabled': disabled,
    }


def validate_signal_resolution(dg, query: str, expected: str,
                               enabled: bool = True) -> Dict[str, Any]:
    """信号解析必须收敛到唯一规范 id，歧义/未命中都是违规。"""
    name = 'signal-resolution'
    disabled = not _active(name, enabled)
    if disabled:
        return _report(name, True, [], {'reason': 'check disabled'}, True)

    resolved = dg.canonicalize_signal(query)
    matches = list(resolved.get('matches') or [])
    violations = []
    if resolved.get('status') != 'found':
        violations.append(f"status={resolved.get('status')} for {query!r}")
    if matches != [expected]:
        violations.append(f'expected [{expected!r}], got {matches!r}')
    return _report(name, not violations, violations, {
        'query': query, 'expected': expected, 'resolved': resolved,
    }, False)


def validate_graph_health(dg, enabled: bool = True) -> Dict[str, Any]:
    """节点 id 不得含重复路径段（F3 规范化后的不变量）。"""
    name = 'graph-health'
    disabled = not _active(name, enabled)
    nodes = sorted((str(n) for n in dg.graph.nodes()), key=str)
    violations = []
    if not disabled:
        violations = [n for n in nodes if has_repeated_segment(n)]
    return _report(name, not violations, violations, {
        'node_count': len(nodes),
        'detector': 'navisv.path_utils.has_repeated_segment',
    }, disabled)


def validate_f4_cleanup(
    root: Path, enabled: bool = True,
    dot_paths: Iterable[str] = F4_DOT_SCAN_PATHS,
    mangled_paths: Iterable[str] = F4_MANGLED_SCAN_PATHS,
) -> Dict[str, Any]:
    """生产代码/示例不得直接访问 DesignGraph 私有字段（F4 清理不变量）。"""
    name = 'f4-cleanup'
    disabled = not _active(name, enabled)
    violations = []
    scanned = []
    if not disabled:
        for rel, token in (
            [(p, '._signal_conditions') for p in dot_paths]
            + [(p, '_DesignGraph__') for p in mangled_paths]
        ):
            path = Path(root) / rel
            if not path.is_file():
                violations.append(f'missing scan target: {rel}')
                continue
            scanned.append(rel)
            if token in path.read_text(encoding='utf-8'):
                violations.append(f'{rel}: forbidden {token}')
    return _report(name, not violations, violations, {
        'scanned': sorted(set(scanned)),
        'rules': {
            'dot_access': list(dot_paths),
            'mangled_access': list(mangled_paths),
        },
    }, disabled)


# ── Independent oracles：刻意不复用上面的实现 ──────────────────────────────

def oracle_signal_resolution(graph, query: str, expected: str) -> bool:
    """暴力枚举叶子名，不调用 canonicalize_signal。"""
    leaf = query.split('.')[-1]
    hits = [str(n) for n in graph.nodes() if str(n).split('.')[-1] == leaf]
    if query in graph:  # 精确匹配优先
        hits = [query]
    return hits == [expected]


def oracle_graph_health(graph) -> bool:
    """按 '.' 切分检查相邻重复段，不调用 path_utils。"""
    for node in graph.nodes():
        parts = str(node).split('.')
        if any(a == b for a, b in zip(parts, parts[1:])):
            return False
    return True


def oracle_f4_cleanup(
    root: Path,
    dot_paths: Iterable[str] = F4_DOT_SCAN_PATHS,
    mangled_paths: Iterable[str] = F4_MANGLED_SCAN_PATHS,
) -> bool:
    """用正则扫描，不复用 validate_f4_cleanup 的 substring 实现。"""
    patterns = [
        (p, re.compile(r'\._signal_conditions\b')) for p in dot_paths
    ] + [
        (p, re.compile(r'_DesignGraph__')) for p in mangled_paths
    ]
    for rel, pattern in patterns:
        path = Path(root) / rel
        if not path.is_file() or pattern.search(path.read_text(encoding='utf-8')):
            return False
    return True
