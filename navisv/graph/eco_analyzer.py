"""
ECO Impact Analyzer — 影响分析

输入模式:
  1. --diff <git_diff_file>       (git diff 格式)
  2. --before <old.sv> --after <new.sv>  (两版文件)

分析模式: --mode impact  — 改动信号的影响范围
"""

import re
import os
from typing import Dict, List, Set, Tuple, Optional, Any
from dataclasses import dataclass, field
from collections import deque


# ── 数据结构 ───────────────────────────────────────────────────────────

@dataclass
class Change:
    signal: str           # 信号完整路径
    short_name: str        # 信号简称
    change_type: str      # 'assigned' | 'removed' | 'modified' | 'new'
    old_driver: str        # 原驱动表达式
    new_driver: str        # 新驱动表达式
    location: str          # "module:line"
    module: str            # 所属模块
    module_guessed: bool = False  # C5: 模块名来自文件名启发式，不是图证据


@dataclass
class ImpactNode:
    node: str
    level: int             # 1=L1直接, 2=L2, 3=L3+
    via: str               # 经由哪个节点到达
    kind: str              # 'sequential' | 'combinational' | 'Port'
    cross_module: bool     # 是否跨模块
    is_clock_domain_cross: bool  # 是否跨时钟域
    affected_clocks: List[str] = field(default_factory=list)


@dataclass
class ImpactReport:
    changes: List[Change] = field(default_factory=list)
    l1_nodes: List[ImpactNode] = field(default_factory=list)
    l2_nodes: List[ImpactNode] = field(default_factory=list)
    l3plus_nodes: List[ImpactNode] = field(default_factory=list)
    cross_module_nodes: List[ImpactNode] = field(default_factory=list)
    total_affected: int = 0
    safe_paths: int = 0


@dataclass
# ── DiffParser ──────────────────────────────────────────────────────────

class DiffParser:
    """解析代码改动，提取信号变化"""

    ASSIGN_PAT = re.compile(
        r'\b([a-zA-Z_][a-zA-Z0-9_]*(?:\[[^\]]+\])?)\s*(?:<=?|=|:)\s*[^;]+'
    )

    def parse_diff_file(self, diff_path: str) -> List[Change]:
        with open(os.path.expanduser(diff_path)) as f:
            return self.parse_diff_text(f.read())

    def parse_diff_text(self, diff_text: str) -> List[Change]:
        changes = []
        current_file = ''
        current_module = ''
        prev_lines = {}  # line_num -> content for removed lines

        i = 0
        lines = diff_text.split('\n')
        while i < len(lines):
            line = lines[i]

            if line.startswith('+++ '):
                parts = line[4:].strip()
                if parts.startswith('a/'):
                    parts = parts[2:]
                if parts and parts != '/dev/null':
                    current_file = parts
                    current_module = self._guess_module(parts)

            elif line.startswith('@@ '):
                # Parse hunk header like @@ -10,7 +10,7 @@
                m = re.search(r'@@ -(\d+),?\d* \+(\d+),?\d* @@', line)
                if m:
                    pass  # line nums available if needed

            elif line.startswith('-') and not line.startswith('---'):
                content = line[1:].strip()
                if content:
                    for ch in self._extract_changes(content, 'removed', current_module, i+1):
                        changes.append(ch)

            elif line.startswith('+') and not line.startswith('+++'):
                content = line[1:].strip()
                if content:
                    for ch in self._extract_changes(content, 'new', current_module, i+1):
                        changes.append(ch)

            i += 1

        return changes[:20]  # 限制数量

    def parse_two_files(self, old_path: str, new_path: str) -> List[Change]:
        with open(os.path.expanduser(old_path)) as f:
            old_lines = f.readlines()
        with open(os.path.expanduser(new_path)) as f:
            new_lines = f.readlines()

        changes = []
        for i in range(min(len(old_lines), len(new_lines))):
            old_line = old_lines[i].strip()
            new_line = new_lines[i].strip()
            if old_line != new_line and old_line and new_line:
                sigs_old = self.ASSIGN_PAT.findall(old_line)
                sigs_new = self.ASSIGN_PAT.findall(new_line)
                for sig in sigs_new[:5]:
                    module = self._guess_module(old_path)
                    changes.append(Change(
                        signal=sig if '.' in sig else f"{module}.{sig}" if module else sig,
                        short_name=sig.split('.')[-1],
                        change_type='modified',
                        old_driver=old_line[:60],
                        new_driver=new_line[:60],
                        location=f"{module}:{i+1}",
                        module=module,
                        module_guessed=bool(module),
                    ))
        return changes[:20]

    def _extract_changes(self, line: str, change_type: str,
                        module: str, line_num: int) -> List[Change]:
        changes = []
        for match in self.ASSIGN_PAT.finditer(line):
            sig = match.group(1)
            expr = match.group(0)[:60]
            changes.append(Change(
                signal=sig if '.' in sig else f"{module}.{sig}" if module else sig,
                short_name=sig.split('.')[-1],
                change_type=change_type,
                old_driver=expr if change_type == 'removed' else '',
                new_driver=expr if change_type == 'new' else '',
                location=f"{module}:{line_num}",
                module=module,
                module_guessed=bool(module),
            ))
        return changes

    def _guess_module(self, filepath: str) -> str:
        basename = os.path.basename(filepath)
        if '.' in basename:
            name = basename.rsplit('.', 1)[0]
            for suffix in ('_tb', '_test', '_harness', '_driver'):
                if name.endswith(suffix):
                    name = name[:-len(suffix)]
            return name
        return basename


# ── ImpactAnalyzer ────────────────────────────────────────────────────

class ECOImpactAnalyzer:
    """BFS fan-out 影响分析"""

    def __init__(self, design_graph):
        self.dg = design_graph
        self.G = design_graph.graph

    def analyze(self, changes: List[Change], max_depth: int = 3) -> ImpactReport:
        report = ImpactReport(changes=changes)

        changed_nodes = []
        for ch in changes:
            matched = self._find_matching_nodes(ch.signal)
            changed_nodes.extend(matched)

        if not changed_nodes:
            return report

        visited = {}
        queue = deque()

        for node in changed_nodes:
            visited[node] = (1, node)
            queue.append((node, 1, node))

        while queue:
            current, level, via = queue.popleft()
            if level >= max_depth:
                continue

            for _, dst, data in self.G.out_edges(current, data=True):
                if dst in visited:
                    continue

                next_level = level + 1
                visited[dst] = (next_level, current)
                queue.append((dst, next_level, current))

        for node, (level, via) in visited.items():
            if node in changed_nodes:
                continue

            attr = self.dg.node_attr(node)
            kind = attr.get('kind', 'Net')

            cross_mod = self._is_cross_module(
                changed_nodes[0] if changed_nodes else node, node)

            affected_clocks = []
            for src, _, data in self.G.in_edges(node, data=True):
                if data.get('edge_kind') in ('PosEdge', 'NegEdge'):
                    affected_clocks.append(src)

            imp = ImpactNode(
                node=node, level=level, via=via, kind=kind,
                cross_module=cross_mod, is_clock_domain_cross=False,
                affected_clocks=affected_clocks,
            )

            if level == 1:
                report.l1_nodes.append(imp)
            elif level == 2:
                report.l2_nodes.append(imp)
            else:
                report.l3plus_nodes.append(imp)

            if cross_mod:
                report.cross_module_nodes.append(imp)

        report.total_affected = len(visited) - len(changed_nodes)
        return report

    def _find_matching_nodes(self, signal: str) -> List[str]:
        result = []
        if signal in self.G:
            result.append(signal)

        short = signal.split('.')[-1]
        for node in self.G.nodes:
            if node.endswith(short) and node not in result:
                if len(result) < 10:
                    result.append(node)

        if not result:
            for node in self.G.nodes:
                if signal in node and node not in result:
                    if len(result) < 5:
                        result.append(node)
        return result

    def _is_cross_module(self, src: str, dst: str) -> bool:
        sp = src.split('.')
        dp = dst.split('.')
        return sp[0] != dp[0] if sp and dp else False


# ── CLI ────────────────────────────────────────────────────────────────

def _impact_to_dict(report: ImpactReport) -> Dict[str, Any]:
    """A1.1：把影响报告转成可 JSON 化的业务数据（集合排序，C6）。"""
    def node(n: ImpactNode) -> Dict[str, Any]:
        return {
            'node': n.node,
            'level': n.level,
            'via': n.via,
            'kind': n.kind,
            'cross_module': bool(n.cross_module),
            'is_clock_domain_cross': bool(n.is_clock_domain_cross),
            'affected_clocks': sorted(n.affected_clocks),
        }

    return {
        'mode': 'impact',
        'changes': [
            {
                'signal': c.signal,
                'short_name': c.short_name,
                'change_type': c.change_type,
                'old_driver': c.old_driver,
                'new_driver': c.new_driver,
                'location': c.location,
                'module': c.module,
                'module_guessed': bool(c.module_guessed),
            }
            for c in report.changes
        ],
        'l1_nodes': [node(n) for n in report.l1_nodes],
        'l2_nodes': [node(n) for n in report.l2_nodes],
        'l3plus_nodes': [node(n) for n in report.l3plus_nodes],
        'cross_module_nodes': [node(n) for n in report.cross_module_nodes],
        'total_affected': report.total_affected,
        'safe_paths': report.safe_paths,
    }


def run_eco(args):
    """ECO 影响分析 CLI（A1.1：统一 envelope / rc / -o / --dry-run）。"""
    from navisv.runtime import (
        _output_path_error, _write_text_safe, design_session,
        format_cli_json, report_failure,
    )
    from navisv.contracts import E_HANDLER_FAILED, E_INVALID_REQUEST, E_TOOL_UNAVAILABLE

    slang_bin = os.environ.get('NAVISV_SLANG_BIN', '~/my_dv_proj/slang/slang')
    if not os.path.exists(os.path.expanduser(slang_bin)):
        return report_failure(args, 'slang not found', E_TOOL_UNAVAILABLE)

    mode = getattr(args, 'mode', 'impact') or 'impact'
    if mode != 'impact':
        return report_failure(args, f'未知模式: {mode}', E_INVALID_REQUEST)
    if not (getattr(args, 'diff', None)
            or (getattr(args, 'before', None) and getattr(args, 'after', None))):
        return report_failure(
            args, '需要 --diff 或 --before+--after', E_INVALID_REQUEST)

    try:
        data, report = _run_impact_mode(args)
        text = _format_impact_report(report)
    except Exception as e:
        return report_failure(args, str(e), E_HANDLER_FAILED)

    error = _output_path_error(args)
    if error:
        return report_failure(args, error, E_INVALID_REQUEST)

    if getattr(args, 'output', None):
        _write_text_safe(args.output, text, args, label='ECO 报告已保存')
    elif not getattr(args, 'json', False):
        print(text)

    if getattr(args, 'json', False):
        print(format_cli_json(args, data, scope={'eco_mode': mode}))
    return {'success': True, 'report': data}


def _run_impact_mode(args):
    """影响分析模式：返回 (data, report)，输出由 run_eco 统一处理。"""
    from navisv.runtime import design_session

    parser = DiffParser()
    if getattr(args, 'diff', None):
        changes = parser.parse_diff_file(args.diff)
    else:
        changes = parser.parse_two_files(args.before, args.after)

    if not changes:
        raise ValueError('未检测到信号改动')

    with design_session(args, prefix='navisv_eco_') as dd:
        max_depth = getattr(args, 'depth', 3) or 3
        analyzer = ECOImpactAnalyzer(dd.design_graph)
        report = analyzer.analyze(changes, max_depth=max_depth)
        return _impact_to_dict(report), report


def _format_impact_report(report: ImpactReport) -> str:
    """A1.1：文本报告生成纯字符串（不直接 print），供 -o / 文本模式共用。"""
    lines = []
    lines.append(f'\n{"=" * 70}')
    lines.append('ECO 影响分析报告')
    lines.append(f'{"=" * 70}')
    lines.append(f'  改动信号数: {len(report.changes)}')
    lines.append(f'  L1 直接影响: {len(report.l1_nodes)} 个节点')
    lines.append(f'  L2 间接影响: {len(report.l2_nodes)} 个节点')
    lines.append(f'  L3+ 深层影响: {len(report.l3plus_nodes)} 个节点')
    lines.append(f'  跨模块影响: {len(report.cross_module_nodes)} 个节点')
    lines.append(f'  总受影响: {report.total_affected} 个节点')

    if report.l1_nodes:
        lines.append('\nL1 直接下游:')
        for n in report.l1_nodes[:10]:
            short = n.node.split('.')[-1][:25]
            via = n.via.split('.')[-1][:20] if n.via else '-'
            cross = ' [X]' if n.cross_module else ''
            lines.append(f'    {short:<25} via {via:<20}{cross}')

    if report.l2_nodes:
        lines.append('\nL2 间接下游:')
        for n in report.l2_nodes[:10]:
            short = n.node.split('.')[-1][:25]
            via = n.via.split('.')[-1][:20] if n.via else '-'
            lines.append(f'    {short:<25} via {via}')

    if report.cross_module_nodes:
        lines.append('\n跨模块影响:')
        for n in report.cross_module_nodes[:10]:
            lines.append(f'    {n.node.split(".")[-1]}')

    return '\n'.join(lines)
