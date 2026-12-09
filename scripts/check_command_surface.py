#!/usr/bin/env python3
"""命令面棘轮门禁（C0）。

机械检查：
1. cli.py 中注册的命令集合与 docs/command_surface_baseline.json 完全一致；
   新增/删除命令必须显式更新基线。
2. cli.py 的 JSON 序列化出口唯一：只允许 format_cli_json() 内出现 json.dumps。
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

    dumps = cli_text.count('json.dumps(')
    if dumps != 1:
        errors.append(
            f'cli.py must have exactly one json.dumps (format_cli_json), found {dumps}'
        )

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

    print(f'OK: {len(commands)} commands, single JSON serializer, contracts present')
    return 0


if __name__ == '__main__':
    sys.exit(main())
