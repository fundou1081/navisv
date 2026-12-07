#!/usr/bin/env python3
"""C8: 完成契约的可执行门禁（docs/COMPLETION_CHECKLIST.md）。

只读校验；任一条件缺失 rc=1。可由 CI / 发布前手动调用。
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from navisv.command_tiers import load_tiers, validate_tiers  # noqa: E402

REQUIRED_SECTIONS = (
    '语义契约影响说明',
    '测试结果',
    '门禁结果',
    '证据台账',
    '真实语料',
    '独立审查',
    '发布状态',
)


def main() -> int:
    errors = []

    # 1. 分层注册表
    baseline_path = ROOT / 'docs' / 'command_surface_baseline.json'
    tiers_path = ROOT / 'docs' / 'command_tiers.json'
    if not baseline_path.is_file() or not tiers_path.is_file():
        errors.append('missing command registry files')
    else:
        commands = json.loads(baseline_path.read_text(encoding='utf-8'))['commands']
        errors.extend(validate_tiers(commands, load_tiers(tiers_path)))

    # 2. 证据台账：每行 5 列、等级封闭、有复现命令
    claims_path = ROOT / 'docs' / 'CLAIMS.md'
    if not claims_path.is_file():
        errors.append('missing docs/CLAIMS.md')
    else:
        levels = {'fixture', 'snapshot', 'runtime', 'real-corpus', 'unverified'}
        rows = [line for line in claims_path.read_text(encoding='utf-8').splitlines()
                if line.startswith('| C-')]
        if len(rows) < 10:
            errors.append('CLAIMS ledger has too few rows')
        for row in rows:
            cells = [c.strip() for c in row.strip().strip('|').split('|')]
            if len(cells) != 5 or cells[2].strip('`') not in levels or not cells[3].strip():
                errors.append(f'malformed CLAIMS row: {row[:80]}')

    # 3. 独立审查原文存档
    reviews = sorted((ROOT / 'docs').glob('INDEPENDENT_REVIEW_*.md'))
    if not reviews:
        errors.append('missing independent review artifact')
    else:
        text = reviews[-1].read_text(encoding='utf-8')
        if '原文' not in text or text.count('```') < 8:
            errors.append('independent review lacks verbatim source excerpts')

    # 4. 完成记录
    record_path = ROOT / 'docs' / 'COMPLETION_RECORD_2026-12-07.md'
    if not record_path.is_file():
        errors.append('missing completion record')
    else:
        record = record_path.read_text(encoding='utf-8')
        for section in REQUIRED_SECTIONS:
            if section not in record:
                errors.append(f'completion record missing section: {section}')
        if 'unverified' not in record.lower():
            errors.append('completion record must mark unverified items explicitly')

    # 5. 计划阶段记录齐全
    plan_path = ROOT / 'docs' / 'CONTRACT_FIX_PLAN_2026-12-06.md'
    if plan_path.is_file():
        plan = plan_path.read_text(encoding='utf-8')
        for stage in ('C0', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7', 'C8'):
            if f'**{stage} 完成**' not in plan:
                errors.append(f'plan missing completion record: {stage}')

    # 6. 机械门禁与 diff 卫生
    gate = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_all.py')],
        capture_output=True, text=True, cwd=ROOT, timeout=180,
    )
    if gate.returncode != 0:
        errors.append(f'check_all.py failed: {gate.stdout[-200:]}')

    diff = subprocess.run(
        ['git', 'diff', '--check'], capture_output=True, text=True, cwd=ROOT,
    )
    if diff.returncode != 0 or diff.stdout.strip():
        errors.append(f'git diff --check not clean: {diff.stdout[:200]}')

    result = {'status': 'ok' if not errors else 'fail', 'errors': errors}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == '__main__':
    sys.exit(main())
