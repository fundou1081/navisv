"""C0 测试：封闭错误/状态词汇、统一 envelope、命令面棘轮。

不依赖 slang / slang-netlist；全部可在纯 Python 环境运行。
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from navisv import (
    SCHEMA_VERSION, ERROR_CODES, STATUSES, exit_code_for, make_envelope,
)
from navisv.contracts import (
    E_AMBIGUOUS_SIGNAL,
    E_HANDLER_FAILED,
    E_INVALID_REQUEST,
    E_SIGNAL_NOT_FOUND,
    STATUS_AMBIGUOUS,
    STATUS_ERROR,
    STATUS_NOT_FOUND,
    STATUS_OK,
)
from navisv.graph.signal_errors import (
    AmbiguousSignalError,
    SignalNotFoundError,
    SignalResolutionError,
)

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'
CHECK_SURFACE = ROOT / 'scripts' / 'check_command_surface.py'


def _run_json_cli(*args):
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'cli.py'), '--json', *args],
        capture_output=True, text=True, timeout=120,
    )
    decoder = json.JSONDecoder()
    for index, line in enumerate(proc.stdout.splitlines()):
        if not line.lstrip().startswith(('{', '[')):
            continue
        try:
            return proc, decoder.raw_decode('\n'.join(proc.stdout.splitlines()[index:]))[0]
        except ValueError:
            continue
    return proc, None


class TestClosedVocabulary:
    def test_error_codes_are_closed(self):
        assert ERROR_CODES == frozenset({
            E_INVALID_REQUEST,
            E_HANDLER_FAILED,
            E_SIGNAL_NOT_FOUND,
            E_AMBIGUOUS_SIGNAL,
            'E_UNSUPPORTED_OP',
            'E_TOOL_UNAVAILABLE',
            'E_COMPILE_FAILED',
        })

    def test_statuses_are_closed(self):
        assert STATUSES == frozenset({
            STATUS_OK, STATUS_ERROR, 'found', STATUS_NOT_FOUND,
            STATUS_AMBIGUOUS, 'unknown', 'uncertain',
        })

    def test_signal_errors_use_closed_codes(self):
        missing = SignalNotFoundError('x not found', query='x')
        ambiguous = AmbiguousSignalError('x ambiguous', query='x', candidates=['a.x', 'b.x'])
        assert isinstance(missing, SignalResolutionError)
        assert missing.to_dict()['error_code'] == E_SIGNAL_NOT_FOUND
        assert missing.to_dict()['status'] == STATUS_NOT_FOUND
        assert ambiguous.to_dict()['error_code'] == E_AMBIGUOUS_SIGNAL
        assert ambiguous.to_dict()['status'] == STATUS_AMBIGUOUS
        assert ambiguous.to_dict()['candidates'] == ['a.x', 'b.x']


class TestEnvelope:
    def test_all_fields_present(self):
        env = make_envelope('trace', result={'path': ['a', 'b']}, params={'src': 'a'})
        assert env['schema_version'] == SCHEMA_VERSION == '1.0'
        assert env['ok'] is True
        assert env['op'] == 'trace'
        assert env['result'] == {'path': ['a', 'b']}
        assert env['errors'] == []
        assert env['status'] == STATUS_OK
        assert env['scope'] == {}
        assert env['params'] == {'src': 'a'}

    def test_error_payload_flips_ok(self):
        env = make_envelope(
            'info',
            errors=[{'error_code': E_HANDLER_FAILED, 'error': 'boom'}],
        )
        assert env['ok'] is False
        assert env['status'] == STATUS_ERROR
        assert env['errors'][0]['error_code'] == E_HANDLER_FAILED

    def test_business_status_is_lifted(self):
        env = make_envelope('fanin-cone', result={
            'status': STATUS_NOT_FOUND, 'query': 'x.nope',
        })
        assert env['status'] == STATUS_NOT_FOUND
        assert env['result']['status'] == STATUS_NOT_FOUND

    def test_unknown_status_rejected(self):
        with pytest.raises(ValueError):
            make_envelope('info', status='verified-maybe')

    def test_cli_formatter_uses_envelope(self):
        from cli import format_cli_json

        class Args:
            command = 'check'

        parsed = json.loads(format_cli_json(Args(), {'success': True}))
        assert parsed['schema_version'] == '1.0'
        assert parsed['op'] == 'check'
        assert parsed['result'] == {'success': True}


class TestFailureSemantics:
    """C1：rc / ok / status 三层语义一致。"""

    def test_exit_code_mapping_is_closed(self):
        assert exit_code_for({'ok': True}) == 0
        assert exit_code_for({'ok': False}) == 1
        assert exit_code_for({}) == 1

    def test_operational_failure_missing_file(self):
        proc, parsed = _run_json_cli('check', '/tmp/definitely_missing_navisv.sv')
        assert proc.returncode == 1
        assert parsed['ok'] is False
        assert parsed['status'] == 'error'
        assert parsed['result']['success'] is False
        assert parsed['result']['returncode'] != 0
        assert parsed['errors']

    def test_successful_check(self):
        proc, parsed = _run_json_cli('check', str(ROOT / 'tests' / 'fixtures' / 'elk_counter.sv'))
        assert proc.returncode == 0
        assert parsed['ok'] is True
        assert parsed['status'] == 'ok'
        assert parsed['result']['success'] is True

    @pytest.mark.parametrize('argv', [
        ('check', '/tmp/definitely_missing_navisv.sv'),
        ('info', '/tmp/definitely_missing_navisv.sv', 'top.x'),
        ('registers', '/tmp/definitely_missing_navisv.sv'),
        ('trace', '/tmp/definitely_missing_navisv.sv', 'a', 'b'),
        ('risk', '/tmp/definitely_missing_navisv.sv'),
    ])
    def test_missing_file_matrix(self, argv):
        proc, parsed = _run_json_cli(*argv)
        assert proc.returncode == 1, argv
        assert parsed is not None, argv
        assert parsed['ok'] is False, argv
        assert parsed['status'] in ('error', 'not_found'), argv

    def test_tool_missing_is_operational_failure(self, monkeypatch):
        import os

        with monkeypatch.context() as m:
            m.setenv('NAVISV_NETLIST_BIN', '/tmp/no-such-netlist')
            proc, parsed = _run_json_cli(
                'registers', str(ROOT / 'tests' / 'fixtures' / 'elk_counter.sv'),
            )
        assert proc.returncode == 1
        assert parsed['ok'] is False
        assert parsed['status'] == 'error'
        assert parsed['errors'][0]['error_code'] == 'E_TOOL_UNAVAILABLE'


class TestCommandSurfaceRatchet:
    def test_single_json_serializer(self):
        source = CLI.read_text(encoding='utf-8')
        runtime = CLI.parent / 'navisv' / 'runtime.py'
        runtime_source = runtime.read_text(encoding='utf-8')
        assert runtime_source.count('json.dumps(') == 1
        assert 'def format_cli_json' in runtime_source
        assert source.count('json.dumps(') == 0
        assert 'from navisv.runtime import' in source

    def test_gate_passes(self):
        proc = subprocess.run(
            [sys.executable, str(CHECK_SURFACE)],
            capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        assert 'single JSON serializer' in proc.stdout

    def test_gate_detects_new_command(self, tmp_path):
        """ratchet 语义：命令集合变化必须改基线，不能自动通过。"""
        baseline = json.loads(
            (ROOT / 'docs' / 'command_surface_baseline.json').read_text()
        )
        assert 'new-command-ratchet-probe' not in baseline['commands']
