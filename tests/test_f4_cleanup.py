"""F4: 清理与文档的回归测试。

用户要求“构造一些类似的测试场景来验证”：
- 内部调用零 DeprecationWarning（CLI / PathTracer / CoverageAnalyzer）
- 生产代码与示例不再直接访问 DesignGraph 私有字段
- 文档状态不再自相矛盾或虚构函数
- 7 条 issue 草稿与 FIX_PLAN 互链
"""

import sys
import warnings
from pathlib import Path

import networkx as nx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import cli
from navisv.graph.coverage_analyzer import CoverageAnalyzer
from navisv.graph.design_graph import DesignGraph
from navisv.graph.path_tracer import PathTracer


def _plain_design_graph():
    graph = nx.MultiDiGraph()
    graph.add_node('top.q')
    return DesignGraph(graph, {'top.q': [{'kind': 'plain', 'condition': ''}]})


class TestNoSelfDeprecation:
    def test_public_all_conditions_api_has_no_warning(self):
        dg = _plain_design_graph()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            conds = dg.get_all_signal_conditions()
        assert conds == {'top.q': [{'kind': 'plain', 'condition': ''}]}
        assert not [w for w in caught if '_signal_conditions' in str(w.message)]

    def test_external_private_access_still_warns(self):
        dg = _plain_design_graph()
        with pytest.warns(DeprecationWarning, match='_signal_conditions'):
            _ = dg._signal_conditions

    def test_path_tracer_and_coverage_analyzer_no_warning(self):
        dg = _plain_design_graph()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            PathTracer(dg)
            CoverageAnalyzer(dg)
        assert not [w for w in caught if '_signal_conditions' in str(w.message)]

    def test_cli_registers_no_deprecation_warning(self, monkeypatch, uart_rtl, capsys):
        monkeypatch.setattr(
            sys, 'argv',
            ['navisv', 'registers', uart_rtl.controller],
        )
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            cli.main()
        capsys.readouterr()
        offenders = [w for w in caught if '_signal_conditions' in str(w.message)]
        assert not offenders


class TestNoPrivateBypass:
    @pytest.mark.parametrize('relpath', [
        'cli.py',
        'navisv/drivers/design_driver.py',
        'scripts/probe_graph_health.py',
        'examples/01_signal_info.py',
        'examples/02_registers.py',
    ])
    def test_no_dot_private_conditions_access(self, relpath):
        text = (REPO_ROOT / relpath).read_text(encoding='utf-8')
        assert '._signal_conditions' not in text

    def test_graph_builder_main_uses_public_property(self):
        text = (REPO_ROOT / 'navisv/graph/graph_builder.py').read_text(encoding='utf-8')
        assert 'builder._signal_conditions' not in text

    @pytest.mark.parametrize('relpath', [
        'navisv/graph/path_tracer.py',
        'navisv/graph/coverage_analyzer.py',
    ])
    def test_no_name_mangled_access(self, relpath):
        text = (REPO_ROOT / relpath).read_text(encoding='utf-8')
        assert '_DesignGraph__' not in text


class TestDocConsistency:
    @pytest.mark.parametrize('relpath,stale_needles', [
        ('FEATURE_PLAN.md', [
            '每次 build() 从零解析',
            '| 条件覆盖率 | P2-2 | 中 | 待做 |',
            '| DOT Graph Visualization | P3-4 | 中 | 待做 |',
            '- [ ] Timing Report Generator (P3-3)',
        ]),
        ('ISSUES.md', [
            '信号名必须精确匹配',
            '每次 `build()` 从零解析',
        ]),
        ('docs/NEXT_PLAN.md', [
            '有 conditions_to_coverage_suggestions',
            'confidence 不显示',
            '| CDC 路径列表 | ❌ |',
            '| 时钟扇出统计 | ❌ |',
            '| uncertain 标记 | ❌ |',
        ]),
    ])
    def test_stale_claims_removed(self, relpath, stale_needles):
        text = (REPO_ROOT / relpath).read_text(encoding='utf-8')
        for needle in stale_needles:
            assert needle not in text, f'{relpath} 仍有过时描述: {needle}'

    def test_fix_plan_has_all_stage_records(self):
        plan = (REPO_ROOT / 'docs/FIX_PLAN_2026-12-04.md').read_text(encoding='utf-8')
        for heading in (
            '## 10. F0 执行记录',
            '## 11. F1 执行记录',
            '## 12. F2 执行记录',
            '## 13. F3 执行记录',
            '## 14. F4 执行记录',
        ):
            assert heading in plan


class TestIssueDrafts:
    def test_seven_local_drafts_linked_to_plan(self):
        drafts = (
            REPO_ROOT / 'docs/GITHUB_ISSUE_DRAFTS_2026-12-06.md'
        ).read_text(encoding='utf-8')
        for number in range(1, 8):
            assert f'## Draft {number} ' in drafts
        assert '不访问 GitHub、不创建真实 issue' in drafts

        plan = (REPO_ROOT / 'docs/FIX_PLAN_2026-12-04.md').read_text(encoding='utf-8')
        assert 'docs/GITHUB_ISSUE_DRAFTS_2026-12-06.md' in plan
