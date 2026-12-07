"""C6 测试：确定性、证据台账、内容 hash 缓存、stale 文档修正。"""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pytest

from cli import _json_default, format_cli_json
from navisv.drivers.cache_manager import CacheManager
from navisv.graph_fingerprint import canonical_graph_hash, graph_fingerprint

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli.py'
COUNTER = ROOT / 'tests' / 'fixtures' / 'elk_counter.sv'
ARGS = SimpleNamespace(command='check', json=True)


def _run(*args, hash_seed=None):
    env = dict(os.environ)
    if hash_seed is not None:
        env['PYTHONHASHSEED'] = str(hash_seed)
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, timeout=180, env=env,
    )


class TestJsonDeterminism:
    def test_unordered_collection_is_rejected(self):
        with pytest.raises(TypeError, match='unordered collection'):
            _json_default({'b', 'a'})
        with pytest.raises(TypeError):
            format_cli_json(ARGS, {'signals': {'b', 'a'}})

    def test_key_order_is_canonical(self):
        a = format_cli_json(ARGS, {'z': 1, 'a': {'y': 2, 'b': 3}})
        b = format_cli_json(ARGS, {'a': {'b': 3, 'y': 2}, 'z': 1})
        assert a == b
        env = json.loads(a)
        assert list(env) == sorted(env)

    def test_double_build_is_byte_identical_across_hash_seeds(self):
        # 缓存日志已移到 stderr；不同 PYTHONHASHSEED 下 stdout 必须逐字节一致。
        first = _run('--json', 'registers', str(COUNTER), hash_seed=1)
        second = _run('--json', 'registers', str(COUNTER), hash_seed=987654)
        assert first.returncode == second.returncode == 0, first.stderr
        assert first.stdout == second.stdout
        assert first.stdout.lstrip().startswith(b'{')
        assert b'[cache' not in first.stdout

    def test_dot_json_is_stable_across_hash_seeds(self):
        first = _run('--json', 'dot', str(COUNTER), hash_seed=3)
        second = _run('--json', 'dot', str(COUNTER), hash_seed=777)
        assert first.returncode == second.returncode == 0, first.stderr
        assert first.stdout == second.stdout


class TestContentHashCache:
    def test_touch_does_not_change_key(self, tmp_path):
        src = tmp_path / 'a.sv'
        src.write_text('module a; endmodule\n')
        key1 = CacheManager._compute_cache_key([str(src)], [], {}, {})
        os.utime(src, (1_000_000, 1_000_000))
        key2 = CacheManager._compute_cache_key([str(src)], [], {}, {})
        assert key1 == key2

    def test_content_change_same_size_changes_key(self, tmp_path):
        src = tmp_path / 'a.sv'
        src.write_text('module a; endmodule\n')
        key1 = CacheManager._compute_cache_key([str(src)], [], {}, {})
        src.write_text('module b; endmodule\n')  # 长度不变
        key2 = CacheManager._compute_cache_key([str(src)], [], {}, {})
        assert key1 != key2

    def test_include_header_content_is_part_of_key(self, tmp_path):
        src = tmp_path / 'top.sv'
        src.write_text('module top; endmodule\n')
        inc = tmp_path / 'inc'
        inc.mkdir()
        header = inc / 'defs.svh'
        header.write_text('`define W 8\n')
        key1 = CacheManager._compute_cache_key([str(src)], [str(inc)], {}, {})
        header.write_text('`define W 16\n')
        key2 = CacheManager._compute_cache_key([str(src)], [str(inc)], {}, {})
        assert key1 != key2

    def test_source_key_ignores_mtime(self, tmp_path):
        src = tmp_path / 'a.sv'
        src.write_text('module a; endmodule\n')
        key1 = CacheManager._compute_source_key([str(src)])
        os.utime(src, (2_000_000, 2_000_000))
        assert CacheManager._compute_source_key([str(src)]) == key1


class TestCanonicalFingerprint:
    def test_insertion_order_does_not_matter(self):
        g1, g2 = nx.MultiDiGraph(), nx.MultiDiGraph()
        g1.add_edge('a', 'b', relation='drives')
        g1.add_edge('b', 'c', relation='drives')
        g2.add_edge('b', 'c', relation='drives')
        g2.add_edge('a', 'b', relation='drives')
        assert canonical_graph_hash(g1) == canonical_graph_hash(g2)

    def test_set_attribute_is_normalized(self):
        g1, g2 = nx.MultiDiGraph(), nx.MultiDiGraph()
        g1.add_node('n', clocks={'a', 'b'})
        g2.add_node('n', clocks={'b', 'a'})
        assert canonical_graph_hash(g1) == canonical_graph_hash(g2)

    def test_semantic_change_changes_hash(self):
        g1 = nx.MultiDiGraph()
        g1.add_edge('a', 'b', relation='drives')
        g2 = nx.MultiDiGraph()
        g2.add_edge('a', 'b', relation='controls')
        assert canonical_graph_hash(g1) != canonical_graph_hash(g2)

    def test_baseline_gate_passes(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'check_graph_fingerprint.py')],
            capture_output=True, text=True, timeout=60,
        )
        assert proc.returncode == 0, proc.stderr + proc.stdout
        assert json.loads(proc.stdout)['status'] == 'ok'
        assert graph_fingerprint(nx.MultiDiGraph())['fingerprint_version'] == '1.0'


class TestEvidenceLedger:
    def test_claims_file_is_well_formed(self):
        text = (ROOT / 'docs' / 'CLAIMS.md').read_text(encoding='utf-8')
        assert '证据等级' in text and '复现命令' in text
        rows = [line for line in text.splitlines()
                if line.startswith('| C-')]
        assert len(rows) >= 15
        for row in rows:
            cells = [c.strip() for c in row.strip().strip('|').split('|')]
            assert len(cells) == 5, row
            assert cells[2].strip('`') in {
                'fixture', 'snapshot', 'runtime', 'real-corpus', 'unverified'
            }, row
            assert cells[3].strip(), row

    def test_stale_references_are_gone(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        assert 'examples/opentitan_example.py' not in readme
        assert '# 759 个测试' not in readme
        assert (ROOT / 'examples' / 'e2e_rtl_to_coverage.sv').is_file()
        review = (ROOT / 'REVIEW.md').read_text(encoding='utf-8')
        assert '根本原因（2026-12-07 更正）' in review
        assert '当时的推测' in review
