"""C1 测试: 信号名大小写不敏感解析（精确优先 + 唯一回退 + 歧义显式）。

设计口径：
- 大小写敏感命中始终优先，旧行为零变化；
- 仅当敏感匹配全部失败时，按 精确 → 通配 → 前缀 → 叶子名 顺序回退；
- 回退命中多个候选时报 ambiguous，不静默挑一个；
- 返回真实节点大小写，CLI 的「解析为」提示保持不变。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from navisv import AmbiguousSignalError, DesignGraph
from navisv.config import NETLIST_BIN, SLANG_BIN

NAVISV_ROOT = Path(__file__).resolve().parent.parent
CLI = NAVISV_ROOT / 'cli.py'
HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)
requires_tools = pytest.mark.skipif(
    not HAS_TOOLS, reason='slang / slang-netlist 二进制不可用',
)


@pytest.fixture
def dg():
    graph = nx.MultiDiGraph()
    graph.add_edge('top.cpu.a', 'top.cpu.result')
    graph.add_edge('top.gpu.b', 'top.gpu.result')
    return DesignGraph(graph)


def _run_cli(*args):
    proc = subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=120,
    )
    parsed = None
    decoder = json.JSONDecoder()
    for index, line in enumerate(proc.stdout.splitlines()):
        if not line.lstrip().startswith(('[', '{')):
            continue
        try:
            parsed, _ = decoder.raw_decode('\n'.join(proc.stdout.splitlines()[index:]))
            break
        except ValueError:
            continue
    return proc, parsed


class TestCaseInsensitiveCanonicalize:
    def test_exact_uppercase_path(self, dg):
        res = dg.canonicalize_signal('TOP.CPU.RESULT')
        assert res['status'] == 'found'
        assert res['matches'] == ['top.cpu.result']
        assert res['case_insensitive'] is True

    def test_exact_case_wins(self):
        graph = nx.MultiDiGraph()
        graph.add_edge('top.Data', 'top.sink')
        graph.add_edge('top.data', 'top.sink2')
        case_dg = DesignGraph(graph)
        exact = case_dg.canonicalize_signal('top.Data')
        assert exact['status'] == 'found'
        assert exact['matches'] == ['top.Data']
        assert 'case_insensitive' not in exact

        ambiguous = case_dg.canonicalize_signal('top.DATA')
        assert ambiguous['status'] == 'ambiguous'
        assert set(ambiguous['matches']) == {'top.Data', 'top.data'}

    def test_prefix_uppercase(self, dg):
        res = dg.canonicalize_signal('TOP.CPU')
        assert res['status'] in ('found', 'ambiguous')
        assert set(res['matches']) == {'top.cpu.a', 'top.cpu.result'}

    def test_leaf_uppercase_ambiguous(self, dg):
        res = dg.canonicalize_signal('RESULT')
        assert res['status'] == 'ambiguous'
        assert set(res['matches']) == {'top.cpu.result', 'top.gpu.result'}

    def test_wildcard_uppercase(self, dg):
        res = dg.canonicalize_signal('TOP.*.RESULT')
        assert res['status'] == 'ambiguous'
        assert set(res['matches']) == {'top.cpu.result', 'top.gpu.result'}

    def test_missing_signal_still_not_found(self, dg):
        res = dg.canonicalize_signal('RDATA_XX')
        assert res['status'] == 'not_found'
        assert res['matches'] == []

    def test_legacy_alias_uppercase(self):
        graph = nx.MultiDiGraph()
        graph.add_node(
            'top.new.q', path='top.new.q',
            attributes={'aliases': ['top.old.q']},
        )
        alias_dg = DesignGraph(graph)
        res = alias_dg.canonicalize_signal('TOP.OLD.Q')
        assert res['status'] == 'found'
        assert res['matches'] == ['top.new.q']
        assert res['case_insensitive'] is True


class TestCaseInsensitiveQueries:
    def test_non_strict_drivers_resolve(self, dg):
        assert dg.get_drivers('TOP.CPU.RESULT') == ['top.cpu.a']

    def test_strict_ambiguous_still_raises(self, dg):
        with pytest.raises(AmbiguousSignalError):
            dg.get_drivers('RESULT', strict=True)

    def test_condition_keys_resolve(self):
        cond_dg = DesignGraph(
            nx.MultiDiGraph(),
            {'top.q': [{'condition': 'en', 'kind': 'if'}]},
        )
        assert cond_dg.resolve_signal_path('TOP.Q') == ['top.q']
        assert cond_dg.get_signal_conditions('TOP.Q') == [
            {'condition': 'en', 'kind': 'if'},
        ]
        pairs = cond_dg.get_condition_pairs('TOP.Q')
        assert pairs and pairs[0]['condition'] == 'en'


class TestCaseInsensitiveCli:
    @pytest.fixture(autouse=True)
    def _isolated_cache(self, tmp_path, monkeypatch):
        monkeypatch.setenv('NAVISV_CACHE_DIR', str(tmp_path / 'cache'))

    @requires_tools
    def test_uppercase_unique_leaf_autoresolves(self, uart_rtl):
        proc, parsed = _run_cli(
            '--json', 'fanin-cone', uart_rtl.controller, 'BUSY',
        )
        assert proc.returncode == 0, proc.stderr[:500]
        assert '解析为' in proc.stderr
        assert parsed['status'] == 'ok'
