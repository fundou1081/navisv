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


class TestReadOnlySafety:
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
