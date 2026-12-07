"""C5 测试：口径字段、只读安全、hint≠conclusion。"""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from navisv import DesignGraph
from navisv.contracts import PATH_MODES
from navisv.graph.eco_analyzer import Change
from navisv.graph.graphviz_exporter import dot_export_metadata
from navisv.graph.path_tracer import PathTracer
from navisv.graph.verify_mapper import SignalVerifyStatus, VerifyReport, export_verify_json

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'
COUNTER = ROOT / 'tests' / 'fixtures' / 'elk_counter.sv'


def _run(*args):
    proc = subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=120,
    )
    # envelope 是缩进美化过的多行 JSON，必须从首个 '{' 起整体解码。
    decoder = json.JSONDecoder()
    parsed = None
    text = proc.stdout
    start = text.find('{')
    if start >= 0:
        try:
            parsed = decoder.raw_decode(text[start:])[0]
        except ValueError:
            parsed = None
    return proc, parsed


class TestPathMode:
    def test_graph_path_has_mode(self):
        graph = nx.MultiDiGraph()
        graph.add_edge('top.a', 'top.b')
        traced = PathTracer(DesignGraph(graph)).trace_full_path('top.a', 'top.b')
        assert traced['source'] == 'graph'
        assert traced['mode'] == 'structural'
        assert traced['mode'] in PATH_MODES

    def test_netlist_unavailable_mode_is_unknown(self):
        graph = nx.MultiDiGraph()
        graph.add_edge('top.a', 'top.b')
        traced = PathTracer(DesignGraph(graph)).trace_path('top.a', 'top.b')
        assert traced['status'] == 'unknown'
        assert traced['mode'] == 'unknown'

    def test_netlist_path_mode_is_data(self):
        class FakeNetlist:
            def run_path_trace(self, src, dst):
                return {'success': True, 'stdout': 'value top.a[\nvalue top.b['}

        graph = nx.MultiDiGraph()
        graph.add_edge('top.a', 'top.b')
        traced = PathTracer(DesignGraph(graph), FakeNetlist()).trace_path('top.a', 'top.b')
        assert traced['source'] == 'netlist'
        assert traced['mode'] == 'data'
        assert traced['status'] == 'found'


class TestViewScope:
    def test_dot_json_declares_coverage(self):
        proc, parsed = _run('--json', 'dot', str(COUNTER))
        assert proc.returncode == 0, proc.stderr
        assert parsed['scope']['mode'] == 'bounded-view'
        assert parsed['scope']['truncated'] is False
        assert parsed['scope']['coverage']['total_nodes'] >= 1
        assert parsed['result']['content'].startswith('digraph')

    def test_metadata_detects_truncation(self):
        graph = nx.MultiDiGraph()
        for i in range(12):
            graph.add_edge(f'top.n{i}', f'top.n{(i + 1) % 12}')
        meta = dot_export_metadata(DesignGraph(graph), max_nodes=5, max_edges=3)
        assert meta['truncated'] is True
        assert meta['coverage']['checked_nodes'] == 5
        assert meta['coverage']['total_nodes'] == 12
        assert 'node limit 5' in meta['truncation_reason']


class TestReadOnlySafety:
    def test_output_cannot_overwrite_input(self, tmp_path):
        target = tmp_path / 'design.sv'
        target.write_text('module design; endmodule\n')
        proc, parsed = _run('--json', 'dot', str(target), '-o', str(target))
        assert proc.returncode == 1
        assert parsed['errors'][0]['error_code'] == 'E_INVALID_REQUEST'
        assert target.read_text() == 'module design; endmodule\n'

    def test_dry_run_does_not_write(self, tmp_path):
        out = tmp_path / 'risk.dot'
        proc, _ = _run('--json', 'dot', str(COUNTER), '-o', str(out), '--dry-run')
        assert proc.returncode == 0, proc.stderr
        assert '[dry-run]' in (proc.stdout + proc.stderr)
        assert not out.exists()

    def test_unknown_extension_rejected(self, tmp_path):
        out = tmp_path / 'risk.exe'
        proc, parsed = _run('--json', 'dot', str(COUNTER), '-o', str(out))
        assert proc.returncode == 1
        assert parsed['errors'][0]['error_code'] == 'E_INVALID_REQUEST'
        assert not out.exists()

    def test_readonly_command_leaves_source_dir_untouched(self, tmp_path):
        src_dir = tmp_path / 'src'
        src_dir.mkdir()
        design = src_dir / COUNTER.name
        shutil.copy2(COUNTER, design)
        (src_dir / 'notes.txt').write_text('unchanged\n')

        def fingerprint():
            return {
                str(p.relative_to(src_dir)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(src_dir.rglob('*')) if p.is_file()
            }

        before = fingerprint()
        proc, _ = _run('--json', 'registers', str(design))
        assert proc.returncode == 0, proc.stderr
        assert fingerprint() == before


class TestHintNotConclusion:
    def test_verify_coverage_mode_is_explicit(self):
        report = VerifyReport(module='top')
        report.signals.append(SignalVerifyStatus(
            signal='top.data', kind='State', timing='sequential',
            has_coverage=True, coverpoints=['cp_data'],
            coverage_mode='name-heuristic', coverage_hint=['cp_data'],
        ))
        exported = export_verify_json(report)
        signal = exported['signals'][0]
        assert signal['has_coverage'] is True
        assert signal['coverage_mode'] == 'name-heuristic'
        assert signal['coverage_hint'] == ['cp_data']

    def test_eco_module_guess_is_flagged(self):
        change = Change('a.x', 'x', 'new', '', 'y', 'top:1', 'top', module_guessed=True)
        assert change.module_guessed is True

    def test_elk_non_dataflow_view_declares_semantics(self, tmp_path):
        out = tmp_path / 'view.json'
        proc, _ = _run(
            '--json', 'elk', str(COUNTER), '--view', 'controlflow', '-o', str(out),
        )
        assert proc.returncode == 0, proc.stderr
        data = json.loads(out.read_text())
        assert 'dataflow-reuse' in data['result']['properties']['view_semantics']
