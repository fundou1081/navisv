"""C7 测试：反事实四件套 + 机械门禁 + CI 接线。

不依赖 slang：所有图都是内存合成图，所有门禁都是本地脚本。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from navisv.graph.design_graph import DesignGraph
from navisv.validators import (
    VALIDATORS, oracle_f4_cleanup, oracle_graph_health,
    oracle_signal_resolution, validate_f4_cleanup, validate_graph_health,
    validate_signal_resolution,
)

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / 'scripts' / 'check_contract_invariants.py'
ALL_GATES = ROOT / 'scripts' / 'check_all.py'


def _gate(*args, env_extra=None):
    env = dict(os.environ)
    env.pop('NAVISV_DISABLE_VALIDATORS', None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(GATE), *args],
        capture_output=True, text=True, timeout=120, env=env,
    )


def _graph(nodes):
    g = nx.MultiDiGraph()
    for node in nodes:
        g.add_node(node)
    return DesignGraph(g, {node: [] for node in nodes})


class TestMechanicalGates:
    def test_repo_gate_passes(self):
        proc = _gate('--mode', 'repo')
        assert proc.returncode == 0, proc.stdout
        assert json.loads(proc.stdout)['status'] == 'ok'

    def test_all_gates_pass(self):
        proc = subprocess.run(
            [sys.executable, str(ALL_GATES)],
            capture_output=True, text=True, timeout=180, cwd=ROOT,
        )
        assert proc.returncode == 0, proc.stdout
        summary = json.loads(proc.stdout)
        assert summary['status'] == 'ok'
        assert len(summary['gates']) == 4

    def test_self_test_has_all_four_counterfactuals(self):
        proc = _gate('--mode', 'self-test')
        assert proc.returncode == 0, proc.stdout
        result = json.loads(proc.stdout)
        assert len(result['results']) == 3
        for item in result['results']:
            assert set(item['expectations']) == {
                'true_positive', 'true_negative', 'mutation',
                'oracle_true_positive', 'oracle_true_negative',
            }
            assert all(item['expectations'].values()), item


class TestCounterfactuals:
    @pytest.mark.parametrize('check', list(VALIDATORS))
    def test_true_positive_and_true_negative(self, check):
        good = _gate('--mode', 'assert-status', '--check', check,
                     '--fixture', 'clean', '--expect', 'pass')
        bad = _gate('--mode', 'assert-status', '--check', check,
                    '--fixture', 'corrupt', '--expect', 'fail')
        assert good.returncode == 0, good.stdout
        assert bad.returncode == 0, bad.stdout

    @pytest.mark.parametrize('check', list(VALIDATORS))
    def test_mutation_makes_gate_red(self, check):
        """关掉检查逻辑后 self-test 必须失败——证明检查是有效负载。"""
        proc = _gate('--mode', 'self-test',
                     env_extra={'NAVISV_DISABLE_VALIDATORS': check})
        assert proc.returncode == 1, proc.stdout
        result = json.loads(proc.stdout)
        assert result['status'] == 'fail'
        offender = next(r for r in result['results'] if r['check'] == check)
        assert offender['ok'] is False
        assert offender['true_positive_status'] == 'pass'  # 损坏输入不再被检出

    def test_independent_oracle_still_detects_when_validator_disabled(self, tmp_path,
                                                                      monkeypatch):
        """检查器被关掉时，独立实现仍应判定为坏——oracle 不共享实现。"""
        monkeypatch.setenv('NAVISV_DISABLE_VALIDATORS', 'signal-resolution,graph-health,f4-cleanup')

        ambiguous = _graph(['top.q', 'cpu.q'])
        assert validate_signal_resolution(ambiguous, 'q', 'top.q')['status'] == 'pass'
        assert oracle_signal_resolution(ambiguous.graph, 'q', 'top.q') is False

        dirty = _graph(['top.top.q'])
        assert validate_graph_health(dirty)['status'] == 'pass'
        assert oracle_graph_health(dirty.graph) is False

        (tmp_path / 'cli.py').write_text('x = dg._signal_conditions\n')
        assert validate_f4_cleanup(tmp_path, dot_paths=['cli.py'],
                                   mangled_paths=[])['status'] == 'pass'
        assert oracle_f4_cleanup(tmp_path, dot_paths=['cli.py'],
                                 mangled_paths=[]) is False


class TestProbeGraphHealthGate:
    def test_gate_exit_code(self, monkeypatch, capsys):
        import scripts.probe_graph_health as probe

        clean = _graph(['top.a', 'top.q'])
        dirty = _graph(['top.top.q', 'top.q'])

        monkeypatch.setattr(probe, 'build_from_files',
                            lambda *a, **k: (clean, None, None))
        assert probe.main(['--netlist', 'x', '--ast-json', 'y', '--gate']) == 0
        assert json.loads(capsys.readouterr().out)['status'] == 'ok'

        monkeypatch.setattr(probe, 'build_from_files',
                            lambda *a, **k: (dirty, None, None))
        assert probe.main(['--netlist', 'x', '--ast-json', 'y', '--gate']) == 1
        report = json.loads(capsys.readouterr().out)
        assert report['status'] == 'fail'
        assert report['violations']


class TestCIWiring:
    def test_workflow_runs_gates_and_mutation(self):
        workflow = (ROOT / '.github' / 'workflows' / 'contract-gate.yml').read_text()
        assert 'scripts/check_all.py' in workflow
        assert 'NAVISV_DISABLE_VALIDATORS' in workflow
        assert 'python -m pytest' in workflow
