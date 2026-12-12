#!/usr/bin/env python3
"""命令面棘轮门禁（C0）。

机械检查：
1. cli.py 中注册的命令集合与 docs/command_surface_baseline.json 完全一致；
   新增/删除命令必须显式更新基线。
2. navisv/runtime.py 的 JSON 序列化出口唯一：只允许 format_cli_json() 内出现 json.dumps；
   cli.py 只再导出，graph handler 只从 runtime 导入（A3 分层门禁）。
3. navisv/contracts.py 定义封闭的 ERROR_CODES / STATUSES / SCHEMA_VERSION。

只读脚本；失败返回 1，成功返回 0。
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CLI = ROOT / 'cli.py'
RUNTIME = ROOT / 'navisv' / 'runtime.py'
GRAPH_DIR = ROOT / 'navisv' / 'graph'
BASELINE = ROOT / 'docs' / 'command_surface_baseline.json'
CONTRACTS = ROOT / 'navisv' / 'contracts.py'


def main() -> int:
    errors = []

    cli_text = CLI.read_text(encoding='utf-8')
    commands = set(re.findall(r"sub\.add_parser\('([a-z][a-z0-9-]*)'", cli_text))
    if not BASELINE.exists():
        errors.append(f'missing baseline: {BASELINE}')
    else:
        baseline = json.loads(BASELINE.read_text(encoding='utf-8'))
        expected = set(baseline.get('commands', []))
        added = sorted(commands - expected)
        removed = sorted(expected - commands)
        if added:
            errors.append(
                f'new commands not in baseline: {added}; '
                'update docs/command_surface_baseline.json'
            )
        if removed:
            errors.append(
                f'commands removed from baseline: {removed}; '
                'update docs/command_surface_baseline.json'
            )
        if baseline.get('schema_version') != '1.0':
            errors.append('baseline schema_version drift; bump explicitly')

    # A3.1: 唯一序列化实现下沉到 runtime.py；cli.py 不得再有 json.dumps。
    if not RUNTIME.exists():
        errors.append(f'missing runtime module: {RUNTIME}')
        runtime_text = ''
    else:
        runtime_text = RUNTIME.read_text(encoding='utf-8')
    dumps = runtime_text.count('json.dumps(')
    if dumps != 1 or 'def format_cli_json(' not in runtime_text:
        errors.append(
            f'runtime.py must have exactly one json.dumps inside format_cli_json, found {dumps}'
        )
    if cli_text.count('json.dumps(') != 0:
        errors.append('cli.py must not serialize JSON directly; use navisv.runtime')
    if 'from navisv.runtime import' not in cli_text:
        errors.append('cli.py must re-export runtime helpers from navisv.runtime')

    # A3.3: 建图模板必须收敛到 runtime.design_session；
    # 已注册但无 handler 的命令必须显式拒绝（A1.3）。
    # V/C 裁剪移除了 dot/mermaid/elk/cdc 四条命令及其 handler，下限从 21 调到 17。
    sessions = cli_text.count('with design_session(')
    if sessions < 17:
        errors.append(f'expected >= 17 design_session() call sites, found {sessions}')
    if 'tempfile.mkdtemp(' in cli_text:
        errors.append('cli.py still creates ad-hoc temp build directories')
    if 'has no dispatch handler' not in cli_text:
        errors.append('main() must explicitly reject registered commands without a handler')

    # A3.1: graph 层不得反向依赖 cli 或包门面；统一从 runtime 取公共服务。
    for path in sorted(GRAPH_DIR.glob('*.py')):
        src = path.read_text(encoding='utf-8')
        for banned in ('from cli import', 'import cli', 'from navisv import'):
            if banned in src:
                errors.append(f'{path.relative_to(ROOT)} has reverse dependency: {banned}')
    # V/C 裁剪：cdc_analyzer.py 已移除，clock-stats(时序) 与 eco(impact) 保留。
    for name in ('clock_stats.py', 'eco_analyzer.py'):
        src = (GRAPH_DIR / name).read_text(encoding='utf-8')
        if 'from navisv.runtime import' not in src:
            errors.append(f'{name} must import CLI helpers from navisv.runtime')
        if 'design_session(' not in src:
            errors.append(f'{name} must use the shared design_session runner')

    # A3.4: 三处时钟推断不得再硬编码边类型字面量（cdc_analyzer 已裁剪）。
    for name in ('ast_analyzer.py', 'temporal_analyzer.py', 'clock_stats.py'):
        src = (GRAPH_DIR / name).read_text(encoding='utf-8')
        if 'EDGE_KINDS' not in src:
            errors.append(f'{name} must use edge-kind constants from contracts')
        for banned in ("== 'PosEdge'", "== 'NegEdge'",
                       "('PosEdge', 'NegEdge')", "event.get('edge', 'PosEdge')"):
            if banned in src:
                errors.append(f'{name} still hardcodes edge kind: {banned}')

    # C8/F2 + A1.2: 防止「不经过 json.dumps 也能把原始内容打到 stdout」的旁路。
    # A1.2 补入图文本形态：dot/mermaid/graph 的序列化结果不得绕过 envelope。
    raw_bypasses = (
        'print(f.read())', 'print(dot)', 'print(mermaid)',
        'print(mermaid_content)', 'print(dot_content)',
        'print(_export_temporal_dot(', 'print(_export_temporal_mermaid(',
        'print(_export_sva_align_dot(', 'print(_export_sva_align_mermaid(',
        'print(_write_output(', 'print(graph_text)', 'print(dot_text)',
    )
    for raw in raw_bypasses:
        if raw in cli_text:
            errors.append(
                f'cli.py has a raw stdout bypass of the JSON envelope: {raw}'
            )

    # A1.2: _resolve_format 必须让 --json 优先于 --format，
    # 且 _write_output 必须在 --json 下拒绝裸输出。用函数体文本做机械检查。
    def _func_body(name):
        match = re.search(
            rf'^def {name}\(', cli_text, re.MULTILINE)
        if not match:
            errors.append(f'cli.py missing function {name}()')
            return ''
        following = re.search(r'^def ', cli_text[match.end():], re.MULTILINE)
        end = match.end() + (following.start() if following else len(cli_text))
        return cli_text[match.start():end]

    format_body = _func_body('_resolve_format')
    if format_body:
        json_at = format_body.find("getattr(args, 'json', False)")
        fmt_at = format_body.find("args.format")
        if json_at < 0:
            errors.append('_resolve_format() has no --json priority guard')
        elif fmt_at >= 0 and json_at > fmt_at:
            errors.append('_resolve_format() lets --format override --json')

    write_body = _func_body('_write_output')
    if write_body and "getattr(args, 'json', False)" not in write_body:
        errors.append('_write_output() has no --json stdout guard')

    contracts = CONTRACTS.read_text(encoding='utf-8')
    for token in ('SCHEMA_VERSION', 'ERROR_CODES', 'STATUSES', 'make_envelope'):
        if token not in contracts:
            errors.append(f'contracts.py missing {token}')

    # C8: 每条命令必须且只能属于一个已定义层级。
    from navisv.command_tiers import load_tiers, validate_tiers
    tiers_path = ROOT / 'docs' / 'command_tiers.json'
    if not tiers_path.exists():
        errors.append('missing docs/command_tiers.json')
    else:
        errors.extend(validate_tiers(sorted(commands), load_tiers(tiers_path)))

    if errors:
        for err in errors:
            print(f'FAIL: {err}', file=sys.stderr)
        return 1

    print(f'OK: {len(commands)} commands, single JSON serializer in runtime, contracts present')
    return 0


if __name__ == '__main__':
    sys.exit(main())
