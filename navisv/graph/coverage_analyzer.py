"""
CoverageAnalyzer - 条件覆盖率分析

从 DesignGraph 提取的覆盖率分析逻辑:
- get_condition_coverage: 信号条件覆盖率
- analyze_condition_coverage: 批量条件覆盖率分析
- conditions_to_coverage_suggestions: 条件 → 可粘贴 covergroup 代码
"""

import re
from typing import Dict, Iterable, List, Any, Optional, Set

_SV_IDENT_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_$]*$')

# 这些词在条件字符串里常见，但不是可覆盖信号。
_SV_NON_SIGNAL_WORDS = frozenset({
    'always', 'begin', 'case', 'casex', 'casez', 'default', 'else', 'end',
    'endcase', 'endfunction', 'endgenerate', 'endmodule', 'function',
    'generate', 'if', 'inside', 'module', 'negedge', 'posedge', 'with',
    'true', 'false', 'null', 'and', 'or', 'not',
})

# 先吃掉带位宽/进制的字面量，避免 2'b00 被拆成信号 b00。
_TOKEN_RE = re.compile(r"""
    (?P<line_comment>//[^\n]*) |
    (?P<block_comment>/\*.*?\*/) |
    (?P<string>"(?:\\.|[^"\\])*") |
    (?P<based_literal>\d+(?:_\d+)*\s*'[sS]?[bBoOdDhH][0-9a-fA-F_xXzZ?]+) |
    (?P<unsized_literal>'[01xXzZ]) |
    (?P<number>\d+(?:_\d+)*(?:\.\d+)?(?:[eE][+-]?\d+)?) |
    (?P<escaped>\\[^\s]+) |
    (?P<ident>[A-Za-z_][A-Za-z0-9_$]*
        (?:\s*\.\s*[A-Za-z_][A-Za-z0-9_$]*)*
        (?:\s*\[[^\]]*\])?)
""".strip(), re.VERBOSE | re.DOTALL)


def _sanitize_identifier(raw: str, fallback: str) -> str:
    """把任意信号表达式转成合法的 SystemVerilog 标识符后缀。"""
    text = re.sub(r'[^A-Za-z0-9_$]+', '_', raw.lstrip('\\'))
    text = re.sub(r'_+', '_', text).strip('_')
    if not text:
        text = fallback
    return text


def _condition_comment(value: Any) -> str:
    """条件/赋值文本进 // 注释前压成单行。"""
    return ' '.join(str(value or '').split())


def _extract_condition_signals(condition: Any, clock: str) -> List[str]:
    """从条件表达式里抽取可覆盖信号，保留顺序并去重。

    只做词法级抽取，不做语义求值；因此结果标注为建议而非事实。
    """
    if not condition:
        return []
    text = str(condition)
    clock_leaf = clock.split('.')[-1]
    found: List[str] = []
    seen: Set[str] = set()

    for match in _TOKEN_RE.finditer(text):
        if match.lastgroup in ('line_comment', 'block_comment', 'string',
                               'based_literal', 'unsized_literal', 'number',
                               'other'):
            continue
        raw = match.group().strip()
        if match.lastgroup == 'ident':
            raw = re.sub(r'\s+', '', raw)
        if not raw or raw in _SV_NON_SIGNAL_WORDS:
            continue
        leaf = raw.split('.')[-1].split('[')[0].lstrip('\\')
        if leaf == clock_leaf:
            continue
        if raw not in seen:
            seen.add(raw)
            found.append(raw)

    return found


def conditions_to_coverage_suggestions(
    conditions: Iterable[Dict[str, Any]],
    *,
    signal: str = 'signal',
    clock: str = 'clk',
    cg_name: Optional[str] = None,
    max_cross: int = 4,
) -> Dict[str, Any]:
    """把 navisv 条件记录转成可直接粘贴的 covergroup 建议。

    Args:
        conditions: CoverageAnalyzer.get_condition_coverage()['conditions'] 形态的列表。
        signal: 目标信号名，仅用于注释与默认 covergroup 命名。
        clock: covergroup 采样时钟。
        cg_name: 自定义 covergroup 名；省略时由 signal 生成。
        max_cross: cross 最多包含多少个 coverpoint。

    Returns:
        {
            'signal', 'covergroup', 'clock', 'code', 'signals',
            'coverpoints', 'cross', 'condition_count',
            'usable_condition_count', 'warnings'
        }
        code 为空串表示没有足够信息生成 covergroup；原因见 warnings。
    """
    cond_list = list(conditions or [])
    max_cross = max(1, int(max_cross))
    warnings: List[str] = []
    if cg_name and not _SV_IDENT_RE.match(cg_name):
        warnings.append(f'covergroup 名不合法，已改写: {cg_name}')
        cg_name = f'cg_{_sanitize_identifier(cg_name, "signal")}'
    signals: List[str] = []
    seen_signals: Set[str] = set()
    usable_conditions = 0

    for cond in cond_list:
        text = cond.get('condition', '') if isinstance(cond, dict) else str(cond)
        extracted = _extract_condition_signals(text, clock)
        if extracted:
            usable_conditions += 1
        elif text:
            warnings.append(f'条件无可覆盖信号，已跳过: {_condition_comment(text)}')
        for sig in extracted:
            if sig not in seen_signals:
                seen_signals.add(sig)
                signals.append(sig)

    result: Dict[str, Any] = {
        'signal': signal,
        'covergroup': cg_name or f'cg_{_sanitize_identifier(signal.split(".")[-1], "sig")}_conditions',
        'clock': clock,
        'code': '',
        'signals': signals,
        'coverpoints': [],
        'cross': None,
        'condition_count': len(cond_list),
        'usable_condition_count': usable_conditions,
        'warnings': warnings,
    }
    if not signals:
        warnings.append('没有可覆盖信号，未生成 covergroup')
        return result

    used_names: Set[str] = set()
    coverpoints: List[Dict[str, str]] = []
    for sig in signals:
        base = f'cp_{_sanitize_identifier(sig, "sig")}'
        name = base
        suffix = 2
        while name in used_names:
            name = f'{base}_{suffix}'
            suffix += 1
        used_names.add(name)
        coverpoints.append({'name': name, 'expression': sig})
    result['coverpoints'] = coverpoints

    lines = [
        f'// Generated by navisv for {_condition_comment(signal)}',
        f'// Source conditions: {len(cond_list)}',
        f'covergroup {result["covergroup"]} @(posedge {clock});',
    ]
    for index, cond in enumerate(cond_list, 1):
        text = cond.get('condition', '') if isinstance(cond, dict) else cond
        kind = cond.get('kind', 'unknown') if isinstance(cond, dict) else 'unknown'
        statement = cond.get('statement', '') if isinstance(cond, dict) else ''
        lines.append(f'    // [{index}:{kind}] {_condition_comment(text)}')
        if statement:
            lines.append(f'    //         -> {_condition_comment(statement)}')
    lines.append('')

    for cp in coverpoints:
        lines.append(f'    {cp["name"]}: coverpoint {cp["expression"]};')

    if len(coverpoints) >= 2:
        cross_name = f'cx_{_sanitize_identifier(result["covergroup"][3:] or "all", "all")}'
        if len(coverpoints) > max_cross:
            warnings.append(
                f'coverpoint 数 {len(coverpoints)} 超过 max_cross={max_cross}，cross 只取前 {max_cross} 个'
            )
        chosen = [cp['name'] for cp in coverpoints[:max_cross]]
        lines.append(f'    {cross_name}: cross {", ".join(chosen)};')
        result['cross'] = cross_name
    else:
        lines.append('')

    lines.append('endgroup')
    result['code'] = '\n'.join(line.rstrip() for line in lines) + '\n'
    return result


class CoverageAnalyzer:
    """条件覆盖率分析"""

    def __init__(self, graph):
        """
        Args:
            graph: DesignGraph 实例
        """
        self.graph = graph

    def get_condition_coverage(self, signal: str) -> Dict[str, Any]:
        """
        获取信号的条件覆盖率分析

        Args:
            signal: 信号路径

        Returns:
            {
                'signal': signal,
                'total_conditions': int,
                'conditions': [
                    {
                        'kind': 'if'|'case'|'plain'|'ternary',
                        'condition': str,
                        'statement': str,
                        'location': str,
                        'is_redundant': bool,
                        'redundancy_reason': str or None
                    }
                ],
                'coverage_summary': {
                    'if_count': int,
                    'case_count': int,
                    'plain_count': int,
                    'ternary_count': int,
                    'redundant_count': int
                },
                'warnings': [str]  # 可能的死代码或问题
            }
        """
        result = {
            'signal': signal,
            'total_conditions': 0,
            'conditions': [],
            'coverage_summary': {
                'if_count': 0,
                'case_count': 0,
                'plain_count': 0,
                'ternary_count': 0,
                'redundant_count': 0
            },
            'warnings': []
        }

        condition_key = self.graph._find_condition_key(signal)
        if not condition_key:
            result['warnings'].append(f"Signal '{signal}' has no conditions")
            return result

        conds = self.graph.get_signal_conditions(condition_key)
        result['total_conditions'] = len(conds)

        # 统计条件类型
        kind_counts = {'if': 0, 'case': 0, 'plain': 0, 'ternary': 0}
        seen_conditions = {}  # 用于检测冗余

        for c in conds:
            kind = c.get('kind', 'unknown')
            condition = c.get('condition', '')
            statement = c.get('statement', '')
            location = c.get('location', {})

            # 统计
            if kind in kind_counts:
                kind_counts[kind] += 1

            # 检测冗余
            is_redundant = False
            redundancy_reason = None

            # 检查是否有相同的 condition + statement
            key = (condition, statement)
            if key in seen_conditions:
                is_redundant = True
                redundancy_reason = f"Duplicate condition-statement pair (first at index {seen_conditions[key]})"
            else:
                seen_conditions[key] = len(result['conditions'])

            # 检查是否有互斥的条件对
            if condition and 'else' not in condition.lower():
                negated = f"!{condition}" if not condition.startswith('!') else condition[1:]
                for i, existing in enumerate(result['conditions']):
                    if existing['condition'] == negated and existing['kind'] == kind:
                        # 这是一个 if/else 对，不是冗余
                        pass

            # 构建 location 字符串
            loc_str = ''
            if location:
                file_name = location.get('file', '')
                if '/' in file_name:
                    file_name = file_name.split('/')[-1]
                line = location.get('line', 0)
                col = location.get('column', 0)
                loc_str = f"{file_name}:{line}:{col}"

            cond_entry = {
                'kind': kind,
                'condition': condition,
                'statement': statement,
                'location': loc_str,
                'is_redundant': is_redundant,
                'redundancy_reason': redundancy_reason
            }
            result['conditions'].append(cond_entry)

            if is_redundant:
                kind_counts['redundant_count'] = kind_counts.get('redundant_count', 0) + 1

        result['coverage_summary'] = kind_counts

        # 分析警告
        if kind_counts['if'] > 5:
            result['warnings'].append("Signal has many if conditions, may need simplification")

        if kind_counts['case'] == 1 and kind_counts['plain'] > 2:
            result['warnings'].append("Single case condition with many plain assignments may indicate unmodeled states")

        # 检查是否有死代码风险
        # 如果有多个互斥的条件组合，可能有路径未被覆盖
        case_conditions = [c['condition'] for c in conds if c.get('kind') == 'case']
        if case_conditions:
            # 检查是否有 default case
            has_default = any('default' in c.get('statement', '').lower() for c in conds)
            if not has_default and len(case_conditions) < 5:
                result['warnings'].append("Case statement without explicit default may have unreachable states")

        return result

    def analyze_condition_coverage(self, signals: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        批量分析多个信号的条件覆盖率

        Args:
            signals: 信号列表, None 表示分析所有有条件的信号

        Returns:
            {
                'total_signals': int,
                'total_conditions': int,
                'signals_with_redundancy': int,
                'dead_code_signals': [str],
                'results': {signal: get_condition_coverage(signal)}
            }
        """
        if signals is None:
            signals = [s for s, c in self.graph.get_all_signal_conditions().items() if c]

        results = {}
        signals_with_redundancy = 0
        dead_code_signals = []
        total_conditions = 0

        for sig in signals:
            coverage = self.get_condition_coverage(sig)
            results[sig] = coverage

            total_conditions += coverage['total_conditions']

            # 检查冗余
            has_redundant = any(c.get('is_redundant', False) for c in coverage['conditions'])
            if has_redundant:
                signals_with_redundancy += 1

            # 检查死代码风险
            for warning in coverage['warnings']:
                if 'default' in warning or 'unreachable' in warning:
                    dead_code_signals.append(sig)
                    break

        return {
            'total_signals': len(signals),
            'total_conditions': total_conditions,
            'signals_with_redundancy': signals_with_redundancy,
            'dead_code_signals': dead_code_signals,
            'results': results
        }

    def suggest_coverage_code(
        self,
        signal: str,
        *,
        clock: str = 'clk',
        cg_name: Optional[str] = None,
        max_cross: int = 4,
    ) -> Dict[str, Any]:
        """给单个信号生成可粘贴的 covergroup 建议（P2-2）。"""
        coverage = self.get_condition_coverage(signal)
        return conditions_to_coverage_suggestions(
            coverage['conditions'],
            signal=signal,
            clock=clock,
            cg_name=cg_name,
            max_cross=max_cross,
        )

