"""C3 测试：机器可读 capabilities、显式不支持项与限制文档。"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from navisv.contracts import E_INVALID_REQUEST, E_UNSUPPORTED_OP, ERROR_CODES

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'


def _run(*args):
    proc = subprocess.run(
        [sys.executable, str(CLI), '--json', *args],
        capture_output=True, text=True, timeout=60,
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


class TestCapabilities:
    def test_manifest_is_machine_readable(self):
        proc, parsed = _run('capabilities')
        assert proc.returncode == 0
        assert parsed['ok'] is True
        assert parsed['op'] == 'capabilities'
        manifest = parsed['result']
        assert manifest['schema_version'] == '1.0'
        assert 'capabilities' in manifest['commands']
        assert 'trace' in manifest['commands']
        assert manifest['source'] == 'docs/command_surface_baseline.json'
        assert set(manifest['error_codes']) == set(ERROR_CODES)
        unsupported = {item['op'] for item in manifest['unsupported_ops']}
        assert {'auto-discover', 'slang-arg-passthrough',
                'incremental-build', 'real-corpus-ibex'} <= unsupported

    def test_unsupported_op_is_explicit(self):
        proc, parsed = _run('capabilities', 'auto-discover')
        assert proc.returncode == 1
        assert parsed['ok'] is False
        assert parsed['errors'][0]['error_code'] == E_UNSUPPORTED_OP

    def test_unknown_op_is_invalid_request(self):
        proc, parsed = _run('capabilities', 'no-such-op')
        assert proc.returncode == 1
        assert parsed['errors'][0]['error_code'] == E_INVALID_REQUEST

    def test_known_op_is_supported(self):
        proc, parsed = _run('capabilities', 'trace')
        assert proc.returncode == 0
        assert parsed['result'] == {'op': 'trace', 'supported': True}

    def test_manifest_matches_command_baseline(self):
        baseline = json.loads(
            (ROOT / 'docs' / 'command_surface_baseline.json').read_text()
        )
        proc, parsed = _run('capabilities')
        assert parsed['result']['commands'] == baseline['commands']

    def test_gate_still_passes(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'check_command_surface.py')],
            capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode == 0, proc.stderr


class TestKnownLimitations:
    def test_limitations_are_explicit(self):
        text = (ROOT / 'docs' / 'KNOWN_LIMITATIONS.md').read_text(encoding='utf-8')
        for token in ('E_UNSUPPORTED_OP', 'E_TOOL_UNAVAILABLE', 'E_SIGNAL_NOT_FOUND',
                      '--single-unit', 'truncated', 'sampled'):
            assert token in text
