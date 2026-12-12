#!/usr/bin/env python3
"""真实语料回归检查：gpgpum（第三方仓库，不入库）。

用途：
  1. 把 ai4chipc/gpgpum 的 RTL 生成可编译 filelist（含生成的 gpu_config_pkg）；
  2. 跑 navisv 命令矩阵，检查 --json 契约（envelope 合法、rc 与 ok 一致、无裸 traceback）；
  3. 用独立 oracle 探针复现已记录的不准确项（时钟域误归属、缓存日志口径、check lint-only）。

默认（观察模式）：打印报告，已知问题存在不算脚本失败；出现新的契约违规才 rc=1。
--expect-fixed：已知问题任何一条仍复现则 rc=1（修复后验收用）。
--all：额外跑 ast / registers / info / trace 等慢命令（每次可能 80s+）。

示例：
  python3 scripts/check_real_corpus.py --repo ../gpgpum
  python3 scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI = REPO_ROOT / 'bin' / 'navisv'

# V/C 裁剪：cdc 命令已移除；clock-stats 属时序，保留。
QUICK_COMMANDS = ['check', 'clock-stats']
ALL_COMMANDS = QUICK_COMMANDS + ['ast', 'registers', 'info', 'trace']

CLOCK_FIXTURE = """// plantree R1: scoped signal resolution fixture (v2)
module sub_a (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b0; else q <= d;
  end
endmodule
module sub_b (
  input logic clk, rst_n, d,
  output logic q
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 1'b1; else q <= d;
  end
endmodule
module top (
  input logic clk_a, rst_a, da, output logic qa,
  input logic clk_b, rst_b, db, output logic qb
);
  sub_a u_a (.clk(clk_a), .rst_n(rst_a), .d(da), .q(qa));
  sub_b u_b (.clk(clk_b), .rst_n(rst_b), .d(db), .q(qb));
endmodule
"""


def run(cmd, env=None, timeout=600, cwd=None):
    started = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, env=env,
                           timeout=timeout, cwd=cwd)
        return {
            'rc': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr,
            'elapsed_s': round(time.time() - started, 2),
        }
    except subprocess.TimeoutExpired:
        return {'rc': 'timeout', 'stdout': '', 'stderr': 'timeout',
                'elapsed_s': timeout}


def check_envelope(rec):
    """返回 (valid, violations)。"""
    problems = []
    try:
        d = json.loads(rec['stdout'])
    except Exception as exc:
        return False, ['stdout 非 JSON: %s' % exc]
    if not isinstance(d, dict) or 'schema_version' not in d or 'ok' not in d:
        return False, ['stdout 缺少 envelope 字段']
    if rec['rc'] != (0 if d['ok'] else 1):
        problems.append('rc=%s 与 ok=%s 不一致' % (rec['rc'], d['ok']))
    if 'Traceback (most recent call last)' in rec['stderr']:
        problems.append('stderr 出现裸 traceback')
    return True, problems


def prepare_corpus(repo: Path, out: Path):
    p4 = repo / 'gpgpu-p4'
    if not (p4 / 'scripts' / 'gen_config.py').is_file():
        raise SystemExit('gpgpu-p4/scripts/gen_config.py 不存在: %s' % p4)
    out.mkdir(parents=True, exist_ok=True)
    gen = run([sys.executable, 'scripts/gen_config.py', 'minimal', '--outdir', str(out)],
              env=dict(os.environ), timeout=120, cwd=str(p4))
    if gen['rc'] != 0:
        raise SystemExit('生成配置包失败: %s' % gen['stderr'][-500:])
    pkg = out / 'minimal' / 'rtl' / 'gpu_config_pkg.sv'
    if not pkg.is_file():
        raise SystemExit('缺少生成的 gpu_config_pkg.sv')
    sources = sorted(str(p) for p in (p4 / 'rtl').rglob('*.sv'))
    filelist = out / 'minimal.f'
    filelist.write_text('\n'.join([str(pkg)] + sources) + '\n', encoding='utf-8')
    return filelist, len(sources) + 1


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repo', default=str(REPO_ROOT.parent / 'gpgpum'),
                    help='gpgpum 仓库路径（默认 ../gpgpum）')
    ap.add_argument('--out', default='/tmp/gpgpu-nav-check', help='构建产物目录')
    ap.add_argument('--all', action='store_true', help='包含慢命令')
    ap.add_argument('--expect-fixed', action='store_true',
                    help='已知问题仍复现则 rc=1')
    ap.add_argument('--json', action='store_true', help='只输出 JSON 报告')
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    out = Path(args.out).resolve()
    filelist, n_sources = prepare_corpus(repo, out)

    env = dict(os.environ)
    env.setdefault('NAVISV_SLANG_BIN',
                   str(Path.home() / 'my_dv_proj' / 'slang' / 'slang'))
    env.setdefault('NAVISV_NETLIST_BIN',
                   str(Path.home() / 'my_dv_proj' / 'slang-netlist' / 'build' /
                       'tools' / 'driver' / 'slang-netlist'))

    commands = ALL_COMMANDS if args.all else QUICK_COMMANDS
    observations = []
    new_violations = []
    for name in commands:
        argv = [sys.executable, str(CLI), '--json', name, '-F', str(filelist),
                '--single-unit']
        if name == 'check':
            argv += ['--top', 'gpu_top']
        if name == 'info':
            argv += ['gpu_top.dcr_data']
        if name == 'trace':
            argv += ['gpu_top.dcr_data', 'gpu_top.busy']
        rec = run(argv, env=env)
        valid, violations = check_envelope(rec)
        observations.append({
            'command': name, 'rc': rec['rc'], 'envelope_valid': valid,
            'ok': (json.loads(rec['stdout']).get('ok') if valid else None),
            'elapsed_s': rec['elapsed_s'],
            'stderr_tail': rec['stderr'][-300:],
        })
        # P1-1 / P1-2 是已知问题，单独登记；其他违规视为新问题。
        if violations and name not in ('clock-stats', 'ast'):
            new_violations.append({'command': name, 'violations': violations})

    issues = {}

    # P1-1: clock-stats 在 filelist 下 traceback（cdc 命令已随 C 树移除）
    bad = [o['command'] for o in observations
           if o['command'] in ('clock-stats',) and not o['envelope_valid']]
    issues['P1-1-cdc-clock-stats-traceback'] = {
        'present': bool(bad), 'evidence': bad,
    }

    # P1-2: ast 缓存命中后找不到 ast.json（仅在 --all 时执行）
    ast = next((o for o in observations if o['command'] == 'ast'), None)
    issues['P1-2-ast-cache-missing-file'] = {
        'present': bool(ast and (ast['rc'] != 0 or ast['ok'] is False)),
        'evidence': ast,
    }

    # P1-3: 两模块同名 clk 的寄存器归属与漏报
    fixture = out / 'navisv_clock_resolution.sv'
    fixture.write_text(CLOCK_FIXTURE, encoding='utf-8')
    rec = run([sys.executable, str(CLI), '--json', 'registers', str(fixture)], env=env)
    clock_issue = False
    registers = []
    if rec['rc'] == 0:
        try:
            registers = json.loads(rec['stdout'])['result']
            by_signal = {r['signal']: r for r in registers}
            clock_issue = (
                len(registers) < 2
                or by_signal.get('top.u_b.q', {}).get('clock') != 'top.u_b.clk'
                or by_signal.get('top.u_a.q', {}).get('clock') != 'top.u_a.clk'
            )
        except Exception:
            clock_issue = True
    issues['P1-3-cross-module-clock-resolution'] = {
        'present': clock_issue, 'registers': registers,
    }

    # P2-1: 命中缓存仍重建图 + 日志宣称不符（静态探针，避免 80s 慢跑）
    src = (REPO_ROOT / 'navisv' / 'drivers' / 'design_driver.py').read_text(encoding='utf-8')
    start = src.find('def _load_from_cache')
    end = src.find('def _save_to_cache', start)
    hit_branch = src[start:end] if start >= 0 and end > start else ''
    issues['P2-1-cache-log-mismatch'] = {
        'present': ('跳过 slang+解析+图构建' in hit_branch
                    and 'self._build_graph()' in hit_branch),
        'evidence': '_load_from_cache() 命中分支打印“跳过图构建”但仍调用 _build_graph()',
    }

    # P2-2: check 只有 lint-only，未在 envelope 标明
    cli_src = (REPO_ROOT / 'cli.py').read_text(encoding='utf-8')
    start = cli_src.find('def run_check')
    end = cli_src.find('def run_tools', start)
    check_branch = cli_src[start:end] if start >= 0 and end > start else ''
    issues['P2-2-check-lint-only-undeclared'] = {
        'present': ('check_mode' not in check_branch or 'elaborated' not in check_branch),
        'evidence': 'run_check() 必须在 scope/result 声明 lint-only 与 elaborated=false',
    }

    report = {
        'corpus': {'repo': str(repo), 'sources': n_sources,
                   'filelist': str(filelist)},
        'commands': observations,
        'known_issues': issues,
        'new_violations': new_violations,
        'summary': {
            'known_present': [k for k, v in issues.items() if v['present']],
            'new_violation_count': len(new_violations),
        },
    }
    out_f = out / 'real_corpus_report.json'
    out_f.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    if not args.json:
        print('gpgpum 真实语料检查：%d 个源文件，%d 条命令' % (n_sources, len(observations)))
        for o in observations:
            print('  %-12s rc=%-4s envelope=%-5s %.2fs' %
                  (o['command'], o['rc'], o['envelope_valid'], o['elapsed_s']))
        print('已知问题：', ', '.join(report['summary']['known_present']) or '无')
        print('新增违规：', report['summary']['new_violation_count'])
        print('报告：', out_f)

    if new_violations:
        return 1
    if args.expect_fixed and report['summary']['known_present']:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
