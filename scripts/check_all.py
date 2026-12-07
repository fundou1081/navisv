#!/usr/bin/env python3
"""C7: 所有机械门禁的统一入口（CI 用）。

    python scripts/check_all.py            # 全部门禁
    python scripts/check_all.py --list     # 只打印门禁清单

任一门禁 rc!=0 → 汇总 rc=1。门禁都不依赖 slang / 真实语料，可在纯净环境跑。
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

GATES = (
    ('command-surface', 'scripts/check_command_surface.py', []),
    ('graph-fingerprint', 'scripts/check_graph_fingerprint.py', []),
    ('invariants-repo', 'scripts/check_contract_invariants.py', ['--mode', 'repo']),
    ('invariants-self-test', 'scripts/check_contract_invariants.py',
     ['--mode', 'self-test']),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='只列门禁')
    args = parser.parse_args()

    if args.list:
        print('\n'.join(name for name, _ in GATES))
        return 0

    results = []
    for name, script, extra in GATES:
        proc = subprocess.run(
            [sys.executable, str(ROOT / script), *extra],
            capture_output=True, text=True, cwd=ROOT, timeout=180,
        )
        results.append({
            'gate': name,
            'returncode': proc.returncode,
            'status': 'ok' if proc.returncode == 0 else 'fail',
            'stderr_tail': proc.stderr.strip()[-300:],
        })

    summary = {
        'status': 'ok' if all(r['status'] == 'ok' for r in results) else 'fail',
        'gates': results,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True))
    return 0 if summary['status'] == 'ok' else 1


if __name__ == '__main__':
    sys.exit(main())
