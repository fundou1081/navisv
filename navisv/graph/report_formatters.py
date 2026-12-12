"""时序报告的纯格式化函数（A4.1 最小安全拆分）。

从 ``DesignGraph._generate_markdown_report`` 抽出：只依赖传入的 data，
不读取任何图/条件状态，因此可独立测试，也不会改变 DesignGraph 的
pickle 实例字段（旧缓存可直接恢复）。
"""

from typing import Dict


def format_timing_markdown(data: Dict) -> str:
    """把 ``PathTracer.generate_timing_report()`` 的结果格式化为 Markdown。

    输入输出与迁出前的 ``DesignGraph._generate_markdown_report`` 逐字节一致。
    """
    lines = ["# Timing Report\n", "## Summary\n"]
    s = data['summary']
    lines.extend([
        "| Metric | Value |",
        "|---------|-------|",
        f"| Total Signals | {s['total_signals']} |",
        f"| Signals with Timing | {s['signals_with_timing']} |",
        f"| Clock Domains | {s['clock_domains']} |",
        f"| Registers | {s['registers']} |",
        f"| Async Paths | {s['async_paths']} |",
        f"| Cross-Clock Paths | {s['cross_clock_paths']} |",
        "",
    ])
    lines.append("## Clock Domains\n")
    for clk, info in data['clock_domains'].items():
        lines.append(f"### {clk} (reset={info['reset_kind']})\n")
        lines.append(f"- Registers: {len(info['registers'])}")
        lines.append(f"- Combinational: {len(info['signals'])}")
        if info['registers']:
            examples = '`, `'.join(x.split('.')[-1] for x in info['registers'][:5])
            lines.append(f"- Examples: `{examples}`")
        lines.append("")
    if data['cross_clock_paths']:
        lines.append("## Cross-Clock Domain Paths\n")
        lines.extend([
            "| Source | Target | Source Clock | Target Clock |",
            "|--------|--------|--------------|---------------|",
        ])
        for path in data['cross_clock_paths'][:10]:
            lines.append(
                f"| {path['source'].split('.')[-1]} | {path['target'].split('.')[-1]} "
                f"| {path['source_clock']} | {path['target_clock']} |"
            )
        lines.append("")
    return '\n'.join(lines)
