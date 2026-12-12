"""C8 测试：命令分层、独立审查存档、完成契约可执行。"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import cli
from navisv.command_tiers import TIERS, load_tiers, validate_tiers
from navisv.contracts import E_INVALID_REQUEST, E_UNSUPPORTED_OP

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'


def _run(*args):
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=120,
    )


class TestCommandTiers:
    def test_registry_covers_every_command(self):
        baseline = json.loads(
            (ROOT / 'docs' / 'command_surface_baseline.json').read_text()
        )
        registry = load_tiers()
        assert validate_tiers(baseline['commands'], registry) == []
        assert set(registry['commands']) == set(baseline['commands'])
        assert set(registry['tier_definitions']) == TIERS

    def test_gate_rejects_missing_tier(self):
        baseline = json.loads(
            (ROOT / 'docs' / 'command_surface_baseline.json').read_text()
        )
        registry = load_tiers()
        registry['commands'].pop('trace')
        errors = validate_tiers(baseline['commands'], registry)
        assert errors and any('trace' in e for e in errors)

    def test_gate_rejects_unknown_tier(self):
        baseline = json.loads(
            (ROOT / 'docs' / 'command_surface_baseline.json').read_text()
        )
        registry = load_tiers()
        registry['commands']['trace'] = 'secret-tier'
        assert validate_tiers(baseline['commands'], registry)

    def test_capabilities_exposes_tiers(self):
        proc = _run('--json', 'capabilities')
        assert proc.returncode == 0, proc.stderr
        manifest = json.loads(proc.stdout)['result']
        assert manifest['tiers'] == sorted(TIERS)
        assert len(manifest['command_tiers']) == len(manifest['commands'])

    def test_unregistered_command_is_rejected_at_runtime(self, monkeypatch, capsys):
        monkeypatch.setattr(cli, 'tier_for', lambda command: None)
        monkeypatch.setattr(sys, 'argv', ['navisv', '--json', 'capabilities'])
        assert cli.main() == 1
        envelope = json.loads(capsys.readouterr().out)
        assert envelope['errors'][0]['error_code'] == E_INVALID_REQUEST

    def test_experimental_command_is_isolated(self, monkeypatch, capsys):
        monkeypatch.setattr(cli, 'tier_for', lambda command: 'exp')
        monkeypatch.setattr(sys, 'argv', ['navisv', '--json', 'capabilities'])
        assert cli.main() == 1
        envelope = json.loads(capsys.readouterr().out)
        assert envelope['errors'][0]['error_code'] == E_UNSUPPORTED_OP

        capsys.readouterr()
        monkeypatch.setattr(
            sys, 'argv',
            ['navisv', '--json', '--allow-experimental', 'capabilities'],
        )
        assert cli.main() == 0
        assert json.loads(capsys.readouterr().out)['ok'] is True


class TestReviewRemediation:
    """独立审查 P1/P2 发现的修复，必须能被机械回归锁住。"""

    def test_no_raw_stdout_json_bypass(self):
        source = (ROOT / 'cli.py').read_text(encoding='utf-8')
        for raw in ('print(f.read())', 'print(dot)', 'print(mermaid)',
                    'print(mermaid_content)', 'print(dot_content)'):
            assert raw not in source, raw
        import inspect
        assert 'format_cli_json' in inspect.getsource(cli.run_ast)
        # V 树裁剪：run_elk 已移除；改用保留的 run_risk 锁定 envelope 出口。
        assert 'format_cli_json' in inspect.getsource(cli.run_risk)
        assert 'if args.json:' in inspect.getsource(cli.run_tools)
        assert 'if args.json:' in inspect.getsource(cli.run_cache)

    def test_tools_and_cache_json_are_envelopes(self):
        for argv in (('--json', 'tools'), ('--json', 'cache', 'info')):
            proc = _run(*argv)
            # 无 slang 的 runner 上 `tools` 会按契约返回 ok=false / rc=1；
            # 这里锁住的是「stdout 永远是 envelope 且 rc 与 ok 一致」，
            # 而不是本机是否装了工具链（C1 失败语义）。
            payload = json.loads(proc.stdout)
            assert payload['schema_version'] == '1.0'
            assert payload['ok'] is (proc.returncode == 0)
            assert payload['op'] in ('tools', 'cache')
            if not payload['ok']:
                assert payload['errors'] and payload['status'] == 'error'
            if payload['op'] == 'cache':
                # cache info 是纯本地只读操作，不应依赖外部工具链
                assert payload['ok'] is True, payload

    def test_rc_mapping_has_no_handwritten_return_one(self):
        import inspect
        assert 'return 1' not in inspect.getsource(cli.main)

    def test_coverage_conclusion_source_is_exported(self):
        from navisv.graph.verify_mapper import (
            SignalVerifyStatus, VerifyReport, export_verify_json,
        )
        report = VerifyReport(module='top')
        report.signals.append(SignalVerifyStatus(
            signal='top.data', kind='State', timing='sequential',
            has_coverage=True, coverpoints=['cp_data'],
            coverage_mode='name-heuristic',
            coverage_conclusion_source='name-heuristic',
        ))
        exported = export_verify_json(report)['signals'][0]
        assert exported['coverage_conclusion_source'] == 'name-heuristic'
        assert SignalVerifyStatus(
            signal='x', kind='State', timing='sequential',
        ).coverage_conclusion_source == 'none'

    def test_policy_describes_defensive_tier_fallback(self):
        registry = json.loads(
            (ROOT / 'docs' / 'command_tiers.json').read_text()
        )
        assert 'registry_drift' in registry['policy']
        assert 'argparse' in registry['policy']['unknown_subcommand']


class TestIndependentReview:
    def test_review_artifact_is_archived(self):
        reviews = sorted((ROOT / 'docs').glob('INDEPENDENT_REVIEW_*.md'))
        assert reviews, '缺少独立审查存档'
        text = reviews[-1].read_text(encoding='utf-8')
        assert '原文' in text
        assert text.count('```') >= 8
        assert '未验证' in text or 'unverified' in text.lower()


class TestCompletionContract:
    def test_checklist_and_record_exist(self):
        checklist = (ROOT / 'docs' / 'COMPLETION_CHECKLIST.md').read_text()
        record = (ROOT / 'docs' / 'COMPLETION_RECORD_2026-12-07.md').read_text()
        for section in ('语义契约影响说明', '测试结果', '门禁结果',
                        '证据台账', '真实语料', '独立审查', '发布状态'):
            assert section in record, section
        assert checklist.count('- [ ]') >= 10

    def test_completion_gate_passes(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'check_completion.py')],
            capture_output=True, text=True, timeout=180, cwd=ROOT,
        )
        assert proc.returncode == 0, proc.stdout
        assert json.loads(proc.stdout)['status'] == 'ok'
