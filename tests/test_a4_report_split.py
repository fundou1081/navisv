"""A4.1 — 大类职责拆分的最小安全步：Markdown 报告纯函数化。

DesignGraph 仍保留公开/兼容入口；纯函数可独立测试，且不改变 pickle 实例字段。
"""
import hashlib

from navisv.graph.design_graph import DesignGraph
from navisv.graph.report_formatters import format_timing_markdown


def _data():
    return {
        'summary': {
            'total_signals': 12, 'signals_with_timing': 8, 'clock_domains': 2,
            'registers': 3, 'async_paths': 1, 'cross_clock_paths': 1,
        },
        'clock_domains': {
            'top.clk': {
                'reset_kind': 'async',
                'registers': ['top.a.q', 'top.b.q', 'top.c.q'],
                'signals': ['top.n0', 'top.n1'],
            },
            'top.clk2': {
                'reset_kind': 'sync', 'registers': [], 'signals': ['top.m0'],
            },
        },
        'cross_clock_paths': [{
            'source': 'top.a.q', 'target': 'top.b.d',
            'source_clock': 'top.clk', 'target_clock': 'top.clk2',
        }],
    }


def test_a41_report_output_unchanged():
    """迁出后两种形态的输出摘要与迁出前基线一致。"""
    data = _data()
    full = format_timing_markdown(data)
    no_cdc = format_timing_markdown({**data, 'cross_clock_paths': []})
    assert hashlib.sha256(full.encode()).hexdigest() == (
        'f298c22e5cf0b911fc8a30b82d9045cd889a11c8bb6c5aed3635dc1487f1a60b'
    )
    assert hashlib.sha256(no_cdc.encode()).hexdigest() == (
        '687ebce810ff361cdd9f1bc9cbc69b13c31685fdecdb426d23cc5318199beaca'
    )
    assert '# Timing Report' in full and '## Cross-Clock Domain Paths' in full
    assert '## Cross-Clock Domain Paths' not in no_cdc


def test_a41_design_graph_keeps_compat_entry():
    """兼容入口返回与纯函数逐字节一致，且不新增实例字段。"""
    dg = DesignGraph.__new__(DesignGraph)
    data = _data()
    assert dg._generate_markdown_report(data) == format_timing_markdown(data)
    assert '_generate_markdown_report' not in dg.__dict__
