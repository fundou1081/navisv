"""A3 回归：runtime 分层、统一建图 runner 与边类型常量口径。"""

import json
import subprocess
import sys
from pathlib import Path

import cli
import navisv.runtime as runtime

ROOT = Path(__file__).resolve().parent.parent
GRAPH = ROOT / 'navisv' / 'graph'
CLI = ROOT / 'cli.py'
COUNTER = ROOT / 'tests' / 'fixtures' / 'elk_counter.sv'


def test_a31_cli_reexports_runtime_helpers():
    for name in ('cli_envelope', 'format_cli_json', 'report_failure',
                 'build_design_driver', '_resolve_design_input',
                 '_output_path_error', '_write_text_safe'):
        assert getattr(cli, name) is getattr(runtime, name), name


def test_a31_no_reverse_dependency_from_graph_to_cli():
    for path in sorted(GRAPH.glob('*.py')):
        source = path.read_text(encoding='utf-8')
        assert 'from cli import' not in source, path.name
        assert 'import cli' not in source, path.name
        assert 'from navisv import' not in source, path.name


def test_a31_handlers_import_runtime():
    for name in ('cdc_analyzer.py', 'clock_stats.py', 'eco_analyzer.py'):
        source = (GRAPH / name).read_text(encoding='utf-8')
        assert 'from navisv.runtime import' in source, name
        assert 'design_session(' in source, name


def test_a33_build_templates_converged():
    source = CLI.read_text(encoding='utf-8')
    assert source.count('with design_session(') >= 21
    assert 'tempfile.mkdtemp(' not in source
    assert 'has no dispatch handler' in source


def test_a34_edge_kind_constants_used():
    for name in ('ast_analyzer.py', 'temporal_analyzer.py',
                 'cdc_analyzer.py', 'clock_stats.py'):
        source = (GRAPH / name).read_text(encoding='utf-8')
        assert 'EDGE_KINDS' in source, name
        assert "== 'PosEdge'" not in source, name
        assert "== 'NegEdge'" not in source, name
        assert "('PosEdge', 'NegEdge')" not in source, name


def _run(*args):
    proc = subprocess.run(
        [sys.executable, str(CLI), '--json', *args],
        capture_output=True, text=True, timeout=120,
    )
    decoder = json.JSONDecoder()
    start = proc.stdout.find('{')
    parsed = decoder.raw_decode(proc.stdout[start:])[0] if start >= 0 else None
    return proc, parsed


def test_a33_cli_commands_still_return_envelopes():
    for command, tail in (
        ('registers', [str(COUNTER)]),
        ('info', [str(COUNTER), 'counter.clk']),
    ):
        proc, parsed = _run(command, *tail)
        assert parsed is not None, (command, proc.stdout, proc.stderr)
        assert parsed['op'] == command
        assert parsed['schema_version'] == '1.0'
