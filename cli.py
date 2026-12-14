#!/usr/bin/env python3
# cli.py - navisv 命令行工具

"""
navisv CLI - SystemVerilog 语义导航工具

用法:
    navisv info <file> <signal>     # 获取信号完整信息
    navisv registers <file>         # 报告所有寄存器
    navisv ast <file>               # 生成 AST JSON
    navisv tools                    # 检查依赖工具

环境变量:
    NAVISV_SLANG_BIN    slang 二进制路径
    NAVISV_NETLIST_BIN  slang-netlist 二进制路径
    NAVISV_CACHE_DIR    缓存目录

示例:
    navisv info design.sv top.clk
    navisv registers design.sv
    navisv tools
    navisv --json info design.sv top.clk
"""

import argparse
import json
import sys
import os

from navisv.config import check_tools
from navisv.contracts import (
    E_HANDLER_FAILED, E_INVALID_REQUEST, E_TOOL_UNAVAILABLE,
    E_UNSUPPORTED_OP, ERROR_CODES, SCHEMA_VERSION, STATUSES,
    STATUS_ERROR, exit_code_for,
)
from navisv.graph.signal_errors import (
    SignalNotFoundError, AmbiguousSignalError, SignalAnalysisUnavailableError,
)
from navisv.command_tiers import TIERS, load_tiers, tier_for
# A3.1: 运行时基础设施的唯一实现在 navisv.runtime；cli 只做再导出，
# 使 graph handler 不必反向依赖 cli（见 check_command_surface.py 门禁）。
from navisv.runtime import (
    _json_default, _output_path_error, _resolve_design_input, _write_text_safe,
    build_design_driver, cli_envelope, design_session, format_cli_json,
    report_failure,
)


def _coverage_normalize(args, files, filelist):
    """A3.3：coverage 的 argparse 位置参数歧义修正，交给统一 runner 回调。"""
    if not args.signal and not filelist and len(files) > 1:
        if not os.path.isfile(files[-1]):
            args.signal = files.pop()
    return files, filelist


CAPABILITIES_BASELINE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    'docs', 'command_surface_baseline.json',
)

# 显式不支持项：请求时必须返回 E_UNSUPPORTED_OP，不能静默返回空。
UNSUPPORTED_OPS = {
    'auto-discover': (
        '自动扫描同目录/include 已在 6f56dd7 删除；请用 --filelist 显式指定'
    ),
    'slang-arg-passthrough': (
        '没有通用 --slang-arg；新增 slang 开关需显式接线'
    ),
    'incremental-build': (
        '只有整图级 hash 缓存；不支持只重建变化模块的细粒度增量'
    ),
    'real-corpus-ibex': (
        'Ibex/OpenTitan 真实语料不在发布物中，无法在任意环境复现'
    ),
}


def _load_command_registry():
    """从命令面基线读取已注册命令（单一真相源）。"""
    with open(CAPABILITIES_BASELINE, encoding='utf-8') as f:
        return json.load(f)


def run_capabilities(args):
    """机器可读能力清单 (C3/P4)。"""
    registry = _load_command_registry()
    commands = list(registry.get('commands', []))

    if args.op:
        op = args.op
        if op in UNSUPPORTED_OPS:
            return report_failure(
                args, f'op "{op}" is not supported: {UNSUPPORTED_OPS[op]}',
                E_UNSUPPORTED_OP,
            )
        if op not in commands:
            return report_failure(
                args, f'unknown op "{op}"', E_INVALID_REQUEST,
            )
        data = {'op': op, 'supported': True}
    else:
        data = {
            'schema_version': SCHEMA_VERSION,
            'commands': commands,
            'unsupported_ops': [
                {'op': op, 'reason': reason}
                for op, reason in sorted(UNSUPPORTED_OPS.items())
            ],
            'error_codes': sorted(ERROR_CODES),
            'statuses': sorted(STATUSES),
            'command_tiers': load_tiers().get('commands', {}),
            'tier_definitions': load_tiers().get('tier_definitions', {}),
            'tiers': sorted(TIERS),
            'source': 'docs/command_surface_baseline.json',
        }

    if getattr(args, 'json', False):
        print(format_cli_json(args, data))
    else:
        if args.op:
            print(f'{args.op}: supported')
        else:
            print(f'navisv capabilities (schema {SCHEMA_VERSION})')
            print(f'  已注册命令: {len(commands)}')
            print(f'  显式不支持项: {len(UNSUPPORTED_OPS)}')
            print('  不支持项: ' + ', '.join(sorted(UNSUPPORTED_OPS)))
    return {'success': True}


def _early_failure(args, message, error_code):
    """C8/F9：前置校验也走唯一 rc 映射，不手写 return 1。"""
    return exit_code_for(cli_envelope(args, report_failure(args, message, error_code)))


def add_single_unit_option(p: argparse.ArgumentParser) -> None:
    """给接受设计文件的子命令添加编译单元开关 (默认 False, 行为不变)。"""
    p.add_argument(
        '--single-unit', action=argparse.BooleanOptionalAction, default=False,
        help='将所有设计文件视为同一编译单元 (跨文件宏/真实设计需要, 默认关闭)',
    )


def resolve_cli_signal(dg, signal: str) -> str:
    """CLI 查询入口：严格解析信号名。

    未命中/歧义抛异常（由 main() 统一输出候选并非 0 退出）；
    唯一叶子名匹配自动解析到真实节点 id 并在 stderr 提示。
    """
    resolution = dg.canonicalize_signal(signal)
    if resolution['status'] == 'not_found':
        raise SignalNotFoundError(
            resolution['error'], query=signal, status='not_found',
        )
    if resolution['status'] == 'unknown':
        raise SignalAnalysisUnavailableError(
            resolution['error'], query=signal, status='unknown',
        )
    if resolution['status'] == 'ambiguous':
        raise AmbiguousSignalError(
            resolution['error'], query=signal,
            candidates=resolution['matches'], status='ambiguous',
        )
    canonical = resolution['matches'][0]
    if canonical != signal:
        print(f"提示: 信号 '{signal}' 解析为 '{canonical}'", file=sys.stderr)
    return canonical


def format_signal_info(info, verbose=False):
    """格式化信号信息"""
    signal = info.get('signal', 'unknown')

    # 标题
    print(f"\n{'='*60}")
    print(f"信号: {signal}")
    print(f"{'='*60}")

    # 基本属性
    if info.get('target_kind'):
        kinds = info.get('target_kind', set())
        print(f"  类型: {', '.join(sorted(kinds)) if kinds else 'unknown'}")

    clocks = info.get('clock_domain', set())
    if clocks:
        print(f"  时钟域: {', '.join(sorted(clocks))}")

    resets = info.get('reset_kind', set())
    if resets:
        print(f"  Reset类型: {', '.join(sorted(resets))}")

    # 驱动源
    drivers = info.get('drivers', [])
    if drivers:
        print(f"\n  驱动源 ({len(drivers)}):")
        for d in drivers[:5]:
            print(f"    - {d.get('from', 'unknown')}")
            if d.get('condition'):
                print(f"      条件: {d['condition']}")
        if len(drivers) > 5:
            print(f"    ... 还有 {len(drivers) - 5} 个")

    # 负载
    loads = info.get('loads', [])
    if loads:
        print(f"\n  负载 ({len(loads)}):")
        for l in loads[:5]:
            print(f"    - {l.get('to', 'unknown')}")
        if len(loads) > 5:
            print(f"    ... 还有 {len(loads) - 5} 个")

    # 条件列表
    conditions = info.get('conditions', [])
    if conditions:
        print(f"\n  条件 ({len(conditions)}):")
        for c in conditions[:5]:
            kind = c.get('kind', '')
            cond = c.get('condition', '')
            stmt = c.get('statement', '')
            if len(stmt) > 40:
                stmt = stmt[:40] + '...'
            print(f"    - [{kind}] {cond} → {stmt}")
        if len(conditions) > 5:
            print(f"    ... 还有 {len(conditions) - 5} 个")


def run_info(args):
    """获取信号完整信息"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        signal = resolve_cli_signal(dg, args.signal)
        info = dg.get_signal_info(signal, source=args.source or 'both')

        if args.json:
            print(format_cli_json(args, info))
        else:
            format_signal_info(info)

        return {'success': True, 'info': info}
def run_registers(args):
    """报告所有寄存器"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        registers = []
        for sig, conds in sorted(dg.get_all_signal_conditions().items()):
            kinds = set(c.get('target_kind') for c in conds if c.get('target_kind'))
            if 'register_output' in kinds:
                clocks = sorted(c.get('clock_domain') for c in conds if c.get('clock_domain'))
                resets = sorted(c.get('reset_kind') for c in conds if c.get('reset_kind'))
                registers.append({
                    'signal': sig,
                    'clock': clocks[0] if clocks else '-',
                    'reset': resets[0] if resets else 'none',
                })

        if args.json:
            print(format_cli_json(args, registers))
        else:
            print(f"\n寄存器列表 ({len(registers)} 个):\n")
            print(f"  {'信号':<35} {'时钟':<10} {'Reset':<8}")
            print(f"  {'-'*35} {'-'*10} {'-'*8}")
            for r in sorted(registers, key=lambda x: x['signal']):
                short = r['signal'].split('.')[-1]
                print(f"  {short:<35} {r['clock']:<10} {r['reset']:<8}")

            # 统计
            async_cnt = sum(1 for r in registers if r['reset'] == 'async')
            sync_cnt = sum(1 for r in registers if r['reset'] == 'sync')
            none_cnt = sum(1 for r in registers if r['reset'] == 'none')
            print(f"\n  统计: async={async_cnt}, sync={sync_cnt}, no_reset={none_cnt}")

        return {'success': True, 'registers': registers}
def run_ast(args):
    """生成 AST JSON"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:

        # P1-2：缓存命中时 driver 会把 output_dir 指向缓存目录，原临时目录
        # 里没有 ast.json。必须从 driver 实际使用的目录读取。
        ast_json = os.path.join(dd.output_dir, 'ast.json')
        if not os.path.isfile(ast_json):
            return report_failure(args, f'AST JSON 未生成: {ast_json}', E_HANDLER_FAILED)

        with open(ast_json, encoding='utf-8') as f:
            raw = f.read()
        data = json.loads(raw)

        error = _output_path_error(args)
        if error:
            return report_failure(args, error, E_INVALID_REQUEST)
        if args.output:
            _write_text_safe(args.output, raw, args, label='AST 已保存')

        if args.json:
            # 独立审查 F2：AST 原文必须收进 envelope.result，不能裸 print JSON。
            print(format_cli_json(args, data))
        else:
            print(f"AST 已生成: {ast_json}")
            print(f"大小: {len(raw)} bytes")

        return {'success': True, 'ast_json': ast_json, 'output': args.output}
def run_check(args):
    """检查源码编译状态"""
    from navisv.drivers import SlangDriver

    # 处理 filelist 参数
    if args.filelist:
        result = SlangDriver.compile_check(
            filelist=args.filelist,
            include_dirs=args.include or [],
            std=args.std or '1800-2017',
            top=args.top,
            ignore_unknown_modules=args.ignore_unknown,
            single_unit=args.single_unit,
        )
    else:
        files = args.file if isinstance(args.file, list) else [args.file]
        result = SlangDriver.compile_check(
            files=files,
            include_dirs=args.include or [],
            std=args.std or '1800-2017',
            top=args.top,
            ignore_unknown_modules=args.ignore_unknown,
            single_unit=args.single_unit,
        )

    # P2-2：check 只做 lint，不检查 package/module 闭合性；口径必须进 envelope。
    result['mode'] = 'lint-only'
    result['elaborated'] = False
    check_scope = {'check_mode': 'lint-only', 'elaborated': False}

    if args.json:
        print(format_cli_json(args, result, scope=check_scope))
    else:
        print("[check] lint-only：仅语法检查，未做 elaborate（package/module 闭合性未验证）")
        if result['success']:
            print("\n✅ 编译检查通过 (error=0, warning={warning})".format(warning=result['warning_count']))
        else:
            print("\n❌ 编译检查失败")
            print(f"   error: {result['error_count']}, warning: {result['warning_count']}")

            if result['errors']:
                print("\n   错误详情:")
                for e in result['errors'][:10]:
                    file = e.get('file', '')
                    line = e.get('line', '?')
                    # 简化文件路径显示
                    if '/' in file:
                        file = file.split('/')[-1]
                    msg = e.get('message', '')[:60]
                    print(f"     {file}:{line} - {msg}")

                if len(result['errors']) > 10:
                    print(f"     ... 还有 {len(result['errors']) - 10} 个错误")

    return result


def run_tools(args):
    """检查依赖工具（C8/F3：--json 也走 envelope）。"""
    from navisv.config import SLANG_BIN, NETLIST_BIN

    errors = check_tools() or []
    result = {
        'slang_bin': SLANG_BIN,
        'netlist_bin': NETLIST_BIN,
        'available': not errors,
        'errors': errors,
    }
    if args.json:
        print(format_cli_json(args, result))
        if errors:
            return {'success': False, 'errors': errors}
        return {'success': True}

    print(f"\n工具路径:")
    print(f"  SLANG_BIN: {SLANG_BIN}")
    print(f"  NETLIST_BIN: {NETLIST_BIN}")
    if errors:
        print(f"\n状态: ❌")
        for e in errors:
            print(f"  - {e}")
        return {'success': False, 'errors': errors}
    print(f"\n状态: ✅ 所有工具可用")
    return {'success': True}


def run_cache(args):
    """缓存管理: info / clear / sweep（C8/F3：--json 也走 envelope）。"""
    from navisv.drivers.cache_manager import CacheManager

    action = args.action
    if action == 'info':
        stats = CacheManager.cache_stats()
        if args.json:
            print(format_cli_json(args, stats))
            return {'success': True, 'action': action}
        print(f"\n=== navisv 缓存状态 ===")
        print(f"缓存目录: {stats.get('cache_dir', 'N/A')}")
        print(f"数据库:  {stats.get('db_path', 'N/A')}")
        print(f"缓存条目: {stats.get('entries', 0)}")
        size_kb = (stats.get('size_bytes', 0) or 0) // 1024
        print(f"数据大小: {size_kb} KB")
        return {'success': True, 'action': action}

    if action == 'clear':
        count = CacheManager.clear_cache()
    else:  # sweep
        count = CacheManager.sweep(max_age_days=args.days)

    result = {'action': action, 'removed': count}
    if args.json:
        print(format_cli_json(args, result))
    elif action == 'clear':
        print(f"\n已清除 {count} 条缓存")
    else:
        print(f"\n已清除 {count} 条过期缓存 (>{args.days}天)")
    return {'success': True, **result}


def main():
    parser = argparse.ArgumentParser(
        prog='navisv',
        description='navisv - SystemVerilog 语义导航工具',
    )
    parser.add_argument('--json', '-j', action='store_true', help='输出 JSON 格式 (等价于 --format json)')
    parser.add_argument('--format', '-f', choices=['text', 'json'],
                        help='输出格式: text(默认), json')
    parser.add_argument('--output', '-o', help='输出文件路径')
    parser.add_argument('--dry-run', action='store_true',
                        help='预览写操作，不实际写文件 (C5)')
    parser.add_argument('--allow-experimental', action='store_true',
                        help='显式允许调用 exp 层实验命令 (C8，默认拒绝)')
    parser.add_argument('--include', '-I', action='append', help='include 目录')

    sub = parser.add_subparsers(dest='command', required=True)

    # navisv info <file> <signal>
    p = sub.add_parser('info', help='获取信号完整信息')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('signal', help='信号路径')
    p.add_argument('--source', '-s', choices=['ast', 'netlist', 'both'],
                   default='both', help='数据源')

    # navisv registers <file>
    p = sub.add_parser('registers', help='报告所有寄存器')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)

    # navisv ast <file>
    p = sub.add_parser('ast', help='生成 AST JSON')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)

    # navisv tools
    p = sub.add_parser('tools', help='检查依赖工具')

    # navisv cache [info|clear|sweep]
    p = sub.add_parser('cache', help='缓存管理')
    p.add_argument('action', nargs='?', default='info',
                   choices=['info', 'clear', 'sweep'],
                   help='info=显示统计, clear=清除所有, sweep=清除7天前')
    p.add_argument('--days', type=float, default=7, help='sweep 模式下的过期天数 (默认: 7)')

    # navisv trace <file> <src> <dst>
    p = sub.add_parser('trace', help='路径追踪')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('src', help='起始信号')
    p.add_argument('dst', help='目标信号')

    # navisv batch-trace <file> <path1> <path2> ...
    p = sub.add_parser('batch-trace', help='批量路径追踪')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('paths', nargs='+', help='路径对,格式: src->dst')

    # navisv timing <file>
    p = sub.add_parser('timing', help='时序报告')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)

    # navisv fanout <file> <signal>
    p = sub.add_parser('fanout', help='Fan-out 时序分析')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('signal', help='信号路径')

    # navisv coverage <file> [signal]
    p = sub.add_parser('coverage', help='条件覆盖率分析')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('signal', nargs='?', help='信号路径 (省略则批量分析)')
    p.add_argument('--emit-covergroup', action='store_true',
                   help='单信号模式下附带可粘贴的 covergroup 代码 (P2-2)')
    p.add_argument('--covergroup-clock', default='clk',
                   help='covergroup 采样时钟 (默认 clk)')

    # navisv dot <file>
    # navisv check <file> or <filelist>
    p = sub.add_parser('check', help='检查源码编译状态')
    p.add_argument('file', nargs='*', help='设计文件 (可多个, 或与 -F 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径')
    add_single_unit_option(p)
    p.add_argument('--std', '-s', help='语言标准 (1800-2017, 1800-2023, latest)')
    p.add_argument('--top', '-t', help='顶层模块名')
    p.add_argument('--ignore-unknown', '-i', action='store_true', help='忽略未知模块')

    # navisv fanin-cone <file> <signal>
    p = sub.add_parser('fanin-cone', help='Fan-in 锥分析')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('signal', help='信号路径')
    p.add_argument('--depth', '-d', type=int, help='深度 (默认 3)')

    # navisv constraints <file>
    p = sub.add_parser('constraints', help='列出所有 class 和 constraint')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--verbose', '-v', action='store_true', help='显示约束体内容')

    # navisv cvar <file> <variable>
    p = sub.add_parser('cvar', help='Q1: 变量在哪些 constraint 中')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('variable', help='变量路径 (如 pkg.Class.var)')
    p.add_argument('--composition', '-c', action='store_true', help='包含组合关系')
    p.add_argument('--verbose', '-v', action='store_true', help='显示约束体')

    # navisv ccons <file> <constraint>
    p = sub.add_parser('ccons', help='Q2: 约束影响哪些变量')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('constraint', help='约束路径 (如 pkg.Class.constraint)')

    # navisv crel <file> <var1> <var2>
    p = sub.add_parser('crel', help='Q3: 两变量间的约束关系')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('var1', help='变量1路径')
    p.add_argument('var2', help='变量2路径')

    # navisv cg-list <file>
    p = sub.add_parser('cg-list', help='列出所有 covergroup/coverpoint/bins')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--verbose', '-v', action='store_true', help='显示 bins 详情')

    # navisv cg-check <file> <variable> <cg> <cp>
    p = sub.add_parser('cg-check', help='bin-constraint 一致性检查')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('variable', help='变量路径')
    p.add_argument('cg', help='covergroup 名')
    p.add_argument('cp', help='coverpoint 名')

    # navisv cg-quality <file> <variable> <cg> <cp> [--type data|control]
    p = sub.add_parser('cg-quality', help='coverage 质量评估')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('variable', nargs='?', help='变量路径 (省略则 cg 级别评估)')
    p.add_argument('cg', nargs='?', help='covergroup 名')
    p.add_argument('cp', nargs='?', help='coverpoint 名')
    p.add_argument('--type', '-t', choices=['data', 'control'], default='data', help='信号类型')

    # navisv temporal <file> <src> <dst>
    p = sub.add_parser('temporal', help='时序关系分析')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('src', nargs='?', help='源信号 (省略则批量分析)')
    p.add_argument('dst', nargs='?', help='目标信号')
    p.add_argument('--depth', '-d', type=int, default=3, help='寄存器链深度')

    # navisv sva-align <file>
    p = sub.add_parser('sva-align', help='SVA 时序对齐检查')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--min-latency', '-l', type=int, default=1, help='最小延迟级数')
    p.add_argument('--limit', '-n', type=int, default=20, help='显示数量')

    # navisv verify-map <file>
    p = sub.add_parser('verify-map', help='模块验证覆盖率地图')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--module', '-m', help='模块前缀 (省略则自动检测)')
    p.add_argument('--limit', '-n', type=int, default=50, help='未覆盖信号显示数量')

    # navisv clock-stats <file>
    p = sub.add_parser('clock-stats', help='时钟/复位 fan-out 统计')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--module', '-m', help='模块前缀 (省略则自动检测)')
    p.add_argument('--format', '-f', choices=['text', 'json'], default='text',
                    help='输出格式')

    # navisv eco <file>
    p = sub.add_parser('eco', help='ECO 影响分析 (diff 或 before/after)')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--diff', help='git diff 文件路径')
    p.add_argument('--before', help='改动前文件路径')
    p.add_argument('--after', help='改动后文件路径')
    p.add_argument('--mode', choices=['impact'], default='impact',
                    help='分析模式: impact=影响范围')
    p.add_argument('--depth', type=int, default=3, help='最大影响深度 (默认 3)')
    p.add_argument('--include', '-I', action='append', help='include 目录')

    # navisv risk <file>
    p = sub.add_parser('risk', help='信号风险/复杂度分析')
    p.add_argument('file', nargs='*', help='设计文件 (单/多个, 与 --filelist 互斥)')
    p.add_argument('--filelist', '-F', help='filelist 文件路径 (与 file 互斥)')
    add_single_unit_option(p)
    p.add_argument('--module', '-m', help='模块前缀 (省略则统计全图)')
    p.add_argument('--limit', '-n', type=int, default=20, help='高风险信号显示数量')

    # navisv capabilities [op]
    p = sub.add_parser('capabilities', help='机器可读能力清单 (JSON)')
    p.add_argument('op', nargs='?', help='可选：查询某个 op 是否支持')

    # C5: 写操作开关同时支持「子命令前」与「子命令后」两种写法。
    # default=SUPPRESS 保证子命令未显式给出时不覆盖顶层解析结果。
    for _sub_parser in sub.choices.values():
        _existing = {
            s for _action in _sub_parser._actions for s in _action.option_strings
        }
        if '--output' in _existing:
            for _action in _sub_parser._actions:
                if '--output' in _action.option_strings:
                    _action.default = argparse.SUPPRESS
        else:
            _sub_parser.add_argument(
                '--output', '-o', default=argparse.SUPPRESS,
                help='输出文件路径 (也可写在子命令前)',
            )
        if '--dry-run' not in _existing:
            _sub_parser.add_argument(
                '--dry-run', action='store_true', default=argparse.SUPPRESS,
                help='预览写操作，不实际写文件 (C5)',
            )

    args = parser.parse_args()

    # C5: 输出路径校验前置——任何编译/建图之前拒绝危险目标。
    _out_error = _output_path_error(args)
    if _out_error:
        return _early_failure(args, _out_error, E_INVALID_REQUEST)

    # C8: 命令分层承诺——未登记命令拒绝，exp 层默认隔离。
    _tier = tier_for(args.command)
    if _tier is None:
        return _early_failure(
            args,
            f'command "{args.command}" is not registered in docs/command_tiers.json',
            E_INVALID_REQUEST,
        )
    if _tier == 'exp' and not getattr(args, 'allow_experimental', False):
        return _early_failure(
            args,
            f'command "{args.command}" is experimental; pass --allow-experimental',
            E_UNSUPPORTED_OP,
        )

    try:
        result = None  # handler 原始返回值；C1 统一用于推导 rc
        if args.command == 'info':
            result = run_info(args)
        elif args.command == 'registers':
            result = run_registers(args)
        elif args.command == 'ast':
            result = run_ast(args)
        elif args.command == 'tools':
            result = run_tools(args)
        elif args.command == 'cache':
            result = run_cache(args)
        elif args.command == 'check':
            result = run_check(args)
        elif args.command == 'trace':
            result = run_trace(args)
        elif args.command == 'batch-trace':
            result = run_batch_trace(args)
        elif args.command == 'timing':
            result = run_timing(args)
        elif args.command == 'fanout':
            result = run_fanout(args)
        elif args.command == 'coverage':
            result = run_coverage(args)
        elif args.command == 'fanin-cone':
            result = run_fanin_cone(args)
        elif args.command == 'constraints':
            result = run_constraints(args)
        elif args.command in ('cvar', 'ccons', 'crel'):
            result = run_constraint_query(args)
        elif args.command == 'cg-list':
            result = run_cg_list(args)
        elif args.command == 'cg-check':
            result = run_cg_check(args)
        elif args.command == 'cg-quality':
            result = run_cg_quality(args)
        elif args.command == 'temporal':
            result = run_temporal(args)
        elif args.command == 'sva-align':
            result = run_sva_align(args)
        elif args.command == 'verify-map':
            result = run_verify_map(args)
        elif args.command == 'clock-stats':
            from navisv.graph.clock_stats import run_clock_stats as run_clock_stats_fn
            result = run_clock_stats_fn(args)
        elif args.command == 'eco':
            from navisv.graph.eco_analyzer import run_eco as run_eco_fn
            result = run_eco_fn(args)
        elif args.command == 'risk':
            result = run_risk(args)
        elif args.command == 'capabilities':
            result = run_capabilities(args)
        else:
            # A1.3：已注册但无分发分支必须显式失败，不能静默 rc=0。
            return _early_failure(
                args,
                f'command "{args.command}" has no dispatch handler',
                E_INVALID_REQUEST,
            )
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        candidates = getattr(e, 'candidates', None)
        if candidates:
            print("候选信号:", file=sys.stderr)
            for candidate in candidates[:10]:
                print(f"  - {candidate}", file=sys.stderr)
            if len(candidates) > 10:
                print(f"  ... 还有 {len(candidates) - 10} 个", file=sys.stderr)
        error_payload = e.to_dict() if hasattr(e, 'to_dict') else {
            'error_code': E_HANDLER_FAILED,
            'error': str(e),
        }
        status = getattr(e, 'status', None) or STATUS_ERROR
        if args.json:
            print(format_cli_json(args, errors=[error_payload], status=status))
        # C8/F9：异常路径也走唯一 rc 映射。
        return exit_code_for(cli_envelope(args, errors=[error_payload], status=status))

    # C1：handler 返回值 -> envelope -> rc，唯一映射；例外清单当前为空。
    return exit_code_for(cli_envelope(args, result))


def run_trace(args):
    """路径追踪"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        src = resolve_cli_signal(dg, args.src)
        dst = resolve_cli_signal(dg, args.dst)
        result = dg.trace_full_path(src, dst)

        if args.json:
            print(format_cli_json(args, result))
        else:
            if result['success']:
                # P2-4: 逐跳标注。hop_index 是进入该节点的边序号（1-based），起点节点无入边。
                hops = result['summary'].get('hops')
                if hops is None:  # 兼容旧缓存/旧对象缺字段
                    hops = max(0, len(result['path']) - 1)
                segments = []
                for n in result['path']:
                    name = n['signal'].split('.')[-1]
                    hop = (n.get('edge') or {}).get('hop_index')
                    segments.append(f"{name}[hop={hop}]" if hop is not None else name)
                print(f"\n路径 ({hops} 跳): {' → '.join(segments)}")
                # M1: 接口绑定走的是哪组 modport，文本与 JSON 保持一致。
                interface_hops = []
                for n in result['path']:
                    edge = n.get('edge') or {}
                    if edge.get('via') == 'interface':
                        label = f"{edge.get('interface')} ({edge.get('modport')})"
                        if label not in interface_hops:
                            interface_hops.append(label)
                if interface_hops:
                    print(f"经接口: {' → '.join(interface_hops)}")
                print(f"成功: ✅")
                print(f"跳数 (边数): {hops}  |  节点数: {result['summary'].get('path_length', len(result['path']))}")
                print(f"寄存器数: {result['summary'].get('register_count', 0)}")
                print(f"跨时钟域: {result['summary'].get('cross_clock', False)}")
                conf = result['summary'].get('path_confidence', {})
                if conf:
                    print(f"置信度: {conf.get('score', 0):.3f}")
            else:
                print(f"\n路径追踪失败 ❌")
                print(f"  from: {args.src}")
                print(f"  to: {args.dst}")

        return result
def run_batch_trace(args):
    """批量路径追踪"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        # 解析路径对
        path_specs = []
        for pair in args.paths:
            parts = pair.split('->')
            if len(parts) == 2:
                path_specs.append((
                    resolve_cli_signal(dg, parts[0].strip()),
                    resolve_cli_signal(dg, parts[1].strip()),
                ))

        result = dg.trace_paths_batch(path_specs)

        if args.json:
            print(format_cli_json(args, result))
        else:
            summary = result['summary']
            print(f"\n批量路径追踪结果:")
            print(f"  总路径数: {summary['total_paths']}")
            print(f"  成功: {summary['successful_paths']}")
            print(f"  失败: {summary['failed_paths']}")

            for i, p in enumerate(result['paths']):
                status = "✅" if p['success'] else "❌"
                src_short = p['from'].split('.')[-1]
                dst_short = p['to'].split('.')[-1]
                if p['success']:
                    conf = p['summary'].get('path_confidence', {}).get('score', '?')
                    hops = p['summary'].get('hops')
                    if hops is None:
                        hops = max(0, len(p.get('path', [])) - 1)
                    print(f"  {status} {src_short} → {dst_short} (conf={conf}, hops={hops})")
                else:
                    print(f"  {status} {src_short} → {dst_short}")

        return result
def run_timing(args):
    """时序报告"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        report = dg.generate_timing_report(format=args.format or 'text')

        if args.json:
            print(format_cli_json(args, report))
        else:
            if args.format == 'markdown':
                md = dg._generate_markdown_report(report)
                print(md)
            else:
                print(report.get('report_text', ''))

        return report
def run_fanout(args):
    """Fan-out 时序分析"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        signal = resolve_cli_signal(dg, args.signal)
        loads = dg.get_loads_with_timing(signal)

        if args.json:
            print(format_cli_json(args, loads))
        else:
            print(f"\n信号 {args.signal.split('.')[-1]} 的 fan-out ({len(loads)} 负载):\n")

            # 分类
            registers = [l for l in loads if l['timing'].get('target_kind') == 'register_output']
            combinational = [l for l in loads if l['timing'].get('target_kind') == 'combinational']
            cross_clock = [l for l in loads if l.get('cross_clock')]

            print(f"  寄存器负载: {len(registers)}")
            print(f"  组合逻辑负载: {len(combinational)}")
            print(f"  跨时钟域: {len(cross_clock)}")

            if loads:
                print(f"\n  负载详情:")
                for l in loads[:10]:
                    tgt = l['signal'].split('.')[-1]
                    clk = l['timing'].get('clock_domain', '?')
                    clk_short = clk.split('.')[-1] if clk else '?'
                    kind = l['timing'].get('target_kind', '?')
                    cc = " ⚠️ 跨时钟域" if l.get('cross_clock') else ""
                    print(f"    → {tgt} [{clk_short}] {kind}{cc}")

                if len(loads) > 10:
                    print(f"    ... 还有 {len(loads) - 10} 个")

        return {'success': True, 'loads': loads}
def run_coverage(args):
    """条件覆盖率分析"""
    # 与 design_session 的回调同口径：coverage 的 file/signal 都是位置参数，
    # 先做一次归一化再判断 --emit-covergroup，避免把信号误判成缺失。
    if not getattr(args, 'filelist', None):
        files, _ = _coverage_normalize(
            args,
            list(getattr(args, 'file', []) or []),
            None,
        )
        args.file = files

    if getattr(args, 'emit_covergroup', False) and not getattr(args, 'signal', None):
        return report_failure(
            args, '--emit-covergroup 需要指定单个 signal', E_INVALID_REQUEST
        )

    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_', normalize_files=_coverage_normalize) as dd:
        dg = dd.design_graph

        if args.signal:
            # 单信号分析
            signal = resolve_cli_signal(dg, args.signal)
            coverage = dg.get_condition_coverage(signal)

            suggestion = None
            if getattr(args, 'emit_covergroup', False):
                from navisv.graph.coverage_analyzer import conditions_to_coverage_suggestions
                suggestion = conditions_to_coverage_suggestions(
                    coverage['conditions'],
                    signal=signal,
                    clock=getattr(args, 'covergroup_clock', 'clk'),
                )

            if args.json:
                if suggestion is not None:
                    coverage = dict(coverage, covergroup_suggestion=suggestion)
                print(format_cli_json(args, coverage))
            else:
                sig = args.signal.split('.')[-1]
                print(f"\n信号 {sig} 的条件覆盖率:")
                print(f"  总条件数: {coverage['total_conditions']}")

                s = coverage['coverage_summary']
                print(f"  if: {s.get('if', 0)}, case: {s.get('case', 0)}, plain: {s.get('plain', 0)}, ternary: {s.get('ternary', 0)}")

                if coverage['conditions']:
                    print(f"\n  条件详情:")
                    for c in coverage['conditions']:
                        kind = c['kind']
                        cond = c['condition'][:30] if c['condition'] else ''
                        stmt = c['statement'][:40] if c['statement'] else ''
                        print(f"    [{kind}] {cond} → {stmt}")

                if coverage['warnings']:
                    print(f"\n  警告:")
                    for w in coverage['warnings']:
                        print(f"    ⚠️ {w}")

                if suggestion is not None:
                    print(f"\n  Covergroup 建议:")
                    if suggestion['code']:
                        print(suggestion['code'].rstrip())
                    for w in suggestion['warnings']:
                        print(f"    ⚠️ {w}")
        else:
            # 批量分析
            analysis = dg.analyze_condition_coverage()

            if args.json:
                print(format_cli_json(args, analysis))
            else:
                print(f"\n条件覆盖率批量分析:")
                print(f"  总信号数: {analysis['total_signals']}")
                print(f"  总条件数: {analysis['total_conditions']}")
                print(f"  有冗余的信号: {analysis['signals_with_redundancy']}")
                print(f"  可能有死代码的信号: {len(analysis['dead_code_signals'])}")

                if analysis['dead_code_signals']:
                    print(f"\n  死代码风险信号:")
                    for sig in analysis['dead_code_signals'][:5]:
                        print(f"    - {sig.split('.')[-1]}")

        return {'success': True}
def run_fanin_cone(args):
    """Fan-in 锥分析"""
    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        depth = args.depth or 3
        signal = resolve_cli_signal(dg, args.signal)
        explained = dg.get_fanin_cone_explain(signal, depth=depth)
        cone = explained['nodes']
        scope = {
            'depth': depth,
            'truncated': explained['truncated'],
            'truncation_reason': explained['truncation_reason'],
            'coverage': explained['coverage'],
        }

        if args.json:
            print(format_cli_json(args, sorted(cone), scope=scope))
        else:
            if explained['truncated']:
                print(
                    f"警告: fan-in 锥被截断 ({explained['truncation_reason']})",
                    file=sys.stderr,
                )
            sig = args.signal.split('.')[-1]
            print(f"\n信号 {sig} 的 fan-in 锥 (深度 {depth}):")
            print(f"  影响信号数: {len(cone)}")
            for s in sorted(cone)[:20]:
                print(f"    ← {s.split('.')[-1]}")
            if len(cone) > 20:
                print(f"    ... 还有 {len(cone) - 20} 个")

        return {'success': True}
# ========== 注册新命令到 main() ==========

# 在 main() 函数的 subparsers 定义之后添加:


def run_constraints(args):
    """列出所有类和约束"""
    with design_session(args, prefix='navisv_cli_') as dd:
        cg = dd.constraint_graph
        if not cg:
            return report_failure(args, 'ConstraintGraph 未构建')

        if args.json:
            classes = cg.get_classes()
            result = []
            for cls in classes:
                cons = cg.get_constraints_in_class(cls['full_path'])
                vars_list = cg.get_variables_in_class(cls['full_path'])
                result.append({
                    'class': cls['name'],
                    'full_path': cls['full_path'],
                    'base_class': cls.get('base_class'),
                    'variables': vars_list,
                    'constraints': cons,
                })
            print(format_cli_json(args, result))
        else:
            classes = cg.get_classes()
            print(f'\n类 ({len(classes)}):')
            for cls in classes:
                chain = cg.get_inheritance_chain(cls['full_path'])
                chain_str = ' -> '.join(c.split('.')[-1] for c in chain)
                print(f'  {cls["name"]}')
                if len(chain) > 1:
                    print(f'    继承: {chain_str}')

                vars_list = cg.get_variables_in_class(cls['full_path'])
                if vars_list:
                    print(f'    变量 ({len(vars_list)}):')
                    for v in vars_list:
                        rm = v.get('rand_mode', 'none')
                        bw = v.get('bit_width', '')
                        bw_str = f' [{bw}b]' if bw else ''
                        tc = v.get('type_class', '')
                        tc_str = f' -> {tc.split(".")[-1]}' if tc else ''
                        print(f'      {v["name"]:20s} {rm:6s}{bw_str}{tc_str}')

                cons = cg.get_constraints_in_class(cls['full_path'])
                if cons:
                    print(f'    约束 ({len(cons)}):')
                    for c in cons:
                        flags = []
                        if c.get('has_soft'):
                            flags.append('soft')
                        if c.get('is_conditional'):
                            flags.append('cond')
                        flag_str = f' [{",".join(flags)}]' if flags else ''
                        print(f'      {c["name"]}{flag_str}')
                        if args.verbose:
                            body = c.get('constraint_body', '')
                            for line in body.split('; '):
                                print(f'        {line}')

        return {'success': True}
def run_constraint_query(args):
    """Q1: 变量在哪些约束中 / Q2: 约束影响哪些变量 / Q3: 变量关系"""
    with design_session(args, prefix='navisv_cli_') as dd:
        cg = dd.constraint_graph
        if not cg:
            return report_failure(args, 'ConstraintGraph 未构建')

        if args.command == 'cvar':
            # Q1: 变量在哪些约束中
            cons = cg.get_constraints_for_variable(
                args.variable,
                include_composition=args.composition,
            )
            if args.json:
                print(format_cli_json(args, cons))
            else:
                var_name = args.variable.split('.')[-1]
                print(f'\n变量 {var_name} 的约束 ({len(cons)}):')
                for c in cons:
                    cls = c['class_name'].split('.')[-1]
                    acc = f' via {c["access_path"]}' if c.get('access_path') else ''
                    br = c.get('bit_range')
                    br_str = f' [{br[0]}:{br[1]}]' if br else ''
                    cond = ' [cond]' if c.get('is_conditional') else ''
                    print(f'\n  {cls}::{c["constraint_name"]}{br_str}{cond}{acc}')
                    if c.get('context'):
                        print(f'    context: {c["context"]}')
                    if c.get('direct_exprs'):
                        for expr in c['direct_exprs']:
                            print(f'    expr: {expr}')
                    if args.verbose and c.get('constraint_body'):
                        print(f'    body: {c["constraint_body"]}')

        elif args.command == 'ccons':
            # Q2: 约束影响哪些变量
            vars_list = cg.get_variables_in_constraint(args.constraint)
            if args.json:
                print(format_cli_json(args, vars_list))
            else:
                cons_name = args.constraint.split('.')[-1]
                print(f'\n约束 {cons_name} 影响的变量 ({len(vars_list)}):')
                for v in vars_list:
                    acc = f' via {v["access_path"]}' if v.get('access_path') else ''
                    br = v.get('bit_range')
                    br_str = f' [{br[0]}:{br[1]}]' if br else ''
                    print(f'  {v["name"]}{br_str}{acc}')

        elif args.command == 'crel':
            # Q3: 变量关系
            rel = cg.get_constraint_relationship(args.var1, args.var2)
            if args.json:
                print(format_cli_json(args, rel))
            else:
                shared = rel['shared_constraints']
                print(f'\n变量关系:')
                print(f'  {args.var1.split(".")[-1]} <-> {args.var2.split(".")[-1]}')
                if shared:
                    print(f'  共享约束 ({len(shared)}):')
                    for name in shared:
                        print(f'    - {name}')
                else:
                    print(f'  无共享约束')

        return {'success': True}
def run_cg_list(args):
    """列出所有 covergroup/coverpoint/bins"""
    with design_session(args, prefix='navisv_cli_') as dd:
        cg = dd.covergroups
        if not cg:
            return report_failure(args, 'CovergroupAnalyzer 未构建')

        if args.json:
            cgs = cg.get_covergroups()
            result = []
            for info in cgs:
                cps = cg.get_coverpoints(info['name'])
                cp_data = []
                for cp in cps:
                    bins = cg.get_bins(info['name'], cp['name'])
                    cp_data.append({**cp, 'bins': bins})
                crosses = cg.get_crosses(info['name'])
                result.append({**info, 'coverpoints': cp_data, 'crosses': crosses})
            print(format_cli_json(args, result))
        else:
            cgs = cg.get_covergroups()
            print(f'\nCoverGroup ({len(cgs)}):')
            for info in cgs:
                print(f'  {info["name"]} (loc={info["location"]})')
                cps = cg.get_coverpoints(info['name'])
                for cp in cps:
                    bins = cg.get_bins(info['name'], cp['name'])
                    print(f'    {cp["name"]}: {len(bins)} bins')
                    if args.verbose:
                        for b in bins:
                            kind_str = f' [{b["kind"]}]' if b['kind'] != 'Bins' else ''
                            wild = ' [wildcard]' if b.get('is_wildcard') else ''
                            deflt = ' [default]' if b.get('is_default') else ''
                            vals = ', '.join(f'{lo}:{hi}' if lo != hi else str(lo) for lo, hi in b.get('values', []))
                            print(f'      {b["name"]}{kind_str}{wild}{deflt} = {vals}')
                crosses = cg.get_crosses(info['name'])
                for c in crosses:
                    print(f'    cross {c["name"]}: {" x ".join(c["targets"])}')
                    if args.verbose and c.get('bins'):
                        for b in c['bins']:
                            print(f'      {b["name"]} [{b["kind"]}]')

        return {'success': True}
def run_cg_check(args):
    """bin-constraint 一致性检查"""
    with design_session(args, prefix='navisv_cli_') as dd:
        cg = dd.covergroups
        if not cg:
            return report_failure(args, 'CovergroupAnalyzer 未构建')

        result = cg.check_bin_constraint_consistency(args.variable, args.cg, args.cp)

        if args.json:
            print(format_cli_json(args, result))
        else:
            var_name = args.variable.split('.')[-1]
            print(f'\n{var_name} 的一致性检查:')
            if not result:
                print('  ✅ 无问题')
            for r in result:
                icon = '⚠️ ' if r['type'] != 'info' else 'i️ '
                print(f'  {icon} {r["type"]}: {r["reason"]}')
                if r.get('range'):
                    lo, hi = r['range']
                    print(f'      range: [{lo}:{hi}]')
                if r.get('uncovered_range'):
                    ranges = ', '.join(f'[{lo}:{hi}]' for lo, hi in r['uncovered_range'])
                    print(f'      uncovered: {ranges}')
                if r.get('forbidden_range'):
                    ranges = ', '.join(f'[{lo}:{hi}]' for lo, hi in r['forbidden_range'])
                    print(f'      forbidden: {ranges}')

        return {'success': True}
def run_cg_quality(args):
    """coverage 质量评估"""
    with design_session(args, prefix='navisv_cli_') as dd:
        cg = dd.covergroups
        if not cg:
            return report_failure(args, 'CovergroupAnalyzer 未构建')

        if args.variable and args.cg and args.cp:
            # coverpoint 级别
            result = cg.check_coverage_quality(
                args.variable, args.cg, args.cp, signal_type=args.type
            )
            if args.json:
                print(format_cli_json(args, result))
            else:
                var_name = args.variable.split('.')[-1]
                score = next((r for r in result if r['type'] == 'score'), {})
                print(f'\n{var_name} 的质量评估 (score={score.get("value", "?")})')
                for r in result:
                    if r['type'] == 'warning':
                        print(f'  ⚠️  {r["reason"]}')
                    elif r['type'] == 'info':
                        print(f'  i️  {r["reason"]}')
        elif args.cg:
            # covergroup 级别
            result = cg.check_cg_quality(args.cg)
            if args.json:
                print(format_cli_json(args, result))
            else:
                score = next((r for r in result if r['type'] == 'score'), {})
                print(f'\n{args.cg} 的质量评估 (score={score.get("value", "?")})')
                for r in result:
                    if r['type'] == 'warning':
                        print(f'  ⚠️  {r["reason"]}')
                    elif r['type'] == 'info':
                        print(f'  i️  {r["reason"]}')
        else:
            return report_failure(args, '需要指定 cg 名称')

        return {'success': True}
def _resolve_format(args):
    """解析输出格式（A1.2：--json 优先于 --format）。

    可视化层移除后，格式只可能是 text / json。
    """
    if getattr(args, 'json', False):
        return 'json'
    if hasattr(args, 'format') and args.format:
        return args.format
    return 'text'


def _write_output(content, args, default_ext='.txt'):
    """写输出到文件或标准输出（C5：防覆盖 + dry-run；A1.2：--json 不裸输出）。"""
    error = _output_path_error(args)
    if error:
        raise ValueError(error)
    if getattr(args, 'output', None):
        _write_text_safe(args.output, content, args, label='已保存到')
    elif getattr(args, 'json', False):
        # A1.2：图的文本形态不属于 envelope，不能污染 --json 的 stdout。
        # 调用方应把结构化数据交给 format_cli_json；这里只保底拒绝。
        raise ValueError(
            '图形输出在 --json 模式下必须用 -o 指定文件；'
            'stdout 仅输出 envelope'
        )
    else:
        print(content)


def run_temporal(args):
    """时序关系分析"""
    from navisv.graph.temporal_analyzer import TemporalAnalyzer

    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph
        ta = TemporalAnalyzer(dg)
        fmt = _resolve_format(args)

        if args.src and args.dst:
            # 单对信号分析
            if not dg.has_node(args.src):
                print(f"错误: 信号 '{args.src}' 不存在", file=sys.stderr)
                return {'success': False}
            if not dg.has_node(args.dst):
                print(f"错误: 信号 '{args.dst}' 不存在", file=sys.stderr)
                return {'success': False}

            rel = ta.get_temporal_relation(args.src, args.dst)
            src_attr = dg.node_attr(args.src)
            dst_attr = dg.node_attr(args.dst)

            json_data = {
                'source': rel.source, 'target': rel.target,
                'relation': rel.relation, 'latency': rel.latency,
                'clock_domain': rel.clock_domain, 'condition': rel.condition,
                'path': rel.path,
            }
            relations = [{
                'source': rel.source, 'target': rel.target,
                'relation': rel.relation, 'latency': rel.latency,
                'condition': rel.condition,
                'source_kind': src_attr.get('kind', ''),
                'target_kind': dst_attr.get('kind', ''),
            }]

            if fmt == 'json':
                print(format_cli_json(args, json_data))
            else:
                src_name = rel.source.split('.')[-1]
                dst_name = rel.target.split('.')[-1]
                rel_icon = {'combinational': '⚡', 'conditional': '🔀'}.get(rel.relation, '⏱️')
                print(f"\n{rel_icon} {src_name} → {dst_name}")
                print(f"  关系: {rel.relation}  延迟: {rel.latency} 个时钟周期")
                if rel.clock_domain:
                    print(f"  时钟域: {rel.clock_domain.split('.')[-1]}")
                if rel.condition:
                    print(f"  条件: {rel.condition.split('.')[-1]}")
                if rel.path and len(rel.path) <= 10:
                    path_names = [p.split('.')[-1] for p in rel.path]
                    print(f"  路径: {' → '.join(path_names)}")
                chains = ta.find_register_chains(args.src, max_depth=args.depth)
                if chains:
                    print(f"\n  寄存器链 (从 {src_name}):")
                    for chain in chains[:10]:
                        names = [c.split('.')[-1] for c in chain]
                        print(f"    {' → '.join(names)} ({len(chain)-1} 级)")

        elif args.src:
            if not dg.has_node(args.src):
                print(f"错误: 信号 '{args.src}' 不存在", file=sys.stderr)
                return {'success': False}
            profile = ta.get_signal_profile(args.src)
            json_data = {
                'signal': profile.signal, 'kind': profile.kind,
                'timing': profile.timing, 'clock_domain': profile.clock_domain,
                'is_register': profile.is_register,
                'drivers': profile.drivers, 'loads': profile.loads,
            }
            relations = []
            for d in profile.drivers:
                d_attr = dg.node_attr(d)
                rel = ta.get_temporal_relation(d, args.src)
                relations.append({'source': d, 'target': args.src, 'relation': rel.relation,
                    'latency': rel.latency, 'condition': rel.condition,
                    'source_kind': d_attr.get('kind', ''), 'target_kind': profile.kind})
            for l in profile.loads:
                l_attr = dg.node_attr(l)
                rel = ta.get_temporal_relation(args.src, l)
                relations.append({'source': args.src, 'target': l, 'relation': rel.relation,
                    'latency': rel.latency, 'condition': rel.condition,
                    'source_kind': profile.kind, 'target_kind': l_attr.get('kind', '')})

            if fmt == 'json':
                print(format_cli_json(args, json_data))
            else:
                kind_icon = {'Port': '📌', 'State': '📦', 'Net': '🔗'}.get(profile.kind, '?')
                timing_icon = {'sequential': '⏱️', 'combinational': '⚡'}.get(profile.timing, '?')
                print(f"\n{kind_icon} {args.src.split('.')[-1]}")
                print(f"  类型: {profile.kind}  时序: {timing_icon} {profile.timing}")
                if profile.clock_domain:
                    print(f"  时钟域: {profile.clock_domain.split('.')[-1]}")
                print(f"  驱动: {len(profile.drivers)}")
                for d in sorted(profile.drivers)[:5]:
                    print(f"    ← {d.split('.')[-1]}")
                print(f"  负载: {len(profile.loads)}")
                for l in sorted(profile.loads)[:5]:
                    print(f"    → {l.split('.')[-1]}")
                chains = ta.find_register_chains(args.src, max_depth=args.depth)
                if chains:
                    print(f"\n  寄存器链:")
                    for chain in chains[:10]:
                        names = [c.split('.')[-1] for c in chain]
                        print(f"    {' → '.join(names)} ({len(chain)-1} 级)")

        else:
            registers = dg.get_registers()
            json_data = []
            for reg in registers:
                profile = ta.get_signal_profile(reg)
                json_data.append({'signal': reg.split('.')[-1], 'full_path': reg,
                    'timing': profile.timing, 'clock_domain': profile.clock_domain,
                    'drivers': len(profile.drivers), 'loads': len(profile.loads)})
            relations = []
            for reg in registers:
                profile = ta.get_signal_profile(reg)
                for l in profile.loads:
                    if l in registers:
                        l_attr = dg.node_attr(l)
                        rel = ta.get_temporal_relation(reg, l)
                        if rel.relation != 'unrelated':
                            relations.append({'source': reg, 'target': l, 'relation': rel.relation,
                                'latency': rel.latency, 'condition': rel.condition,
                                'source_kind': 'State', 'target_kind': 'State'})

            if fmt == 'json':
                print(format_cli_json(args, json_data))
            else:
                print(f"\n寄存器时序画像 ({len(registers)} 个):")
                for reg in sorted(registers):
                    profile = ta.get_signal_profile(reg)
                    clock = profile.clock_domain.split('.')[-1] if profile.clock_domain else '-'
                    print(f"  {reg.split('.')[-1]:30s}  clock={clock:20s}  drivers={len(profile.drivers)}  loads={len(profile.loads)}")

        return {'success': True}
def run_sva_align(args):
    """SVA 时序对齐检查"""
    from navisv.graph.temporal_analyzer import TemporalAnalyzer
    from navisv.graph.sva_aligner import SVAAligner

    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        sva_parser = None
        sva_file = args.file.replace('.sv', '_sva.sv')
        if os.path.exists(sva_file):
            from navisv.parsers.sva_parser import SVAParser
            sva_parser = SVAParser(sva_file).parse()

        aligner = SVAAligner(dg, sva_parser)
        fmt = _resolve_format(args)
        uncovered = aligner.find_uncovered_temporal_paths(min_latency=args.min_latency)

        json_data = {
            'total_uncovered': len(uncovered),
            'paths': uncovered[:args.limit],
            'coverage': aligner.sampling_metadata(),
            'degraded': sva_parser is None,
            'degradation_reasons': (
                ['SVA parser unavailable; coverage result is unknown']
                if sva_parser is None else []
            ),
        }

        # 生成 SVA 建议
        suggestions = []
        for p in uncovered[:5]:
            result = aligner.check_signal_pair(p['source'], p['target'])
            suggestions.extend(result['suggestions'])
        json_data['suggestions'] = suggestions

        if fmt == 'json':
            json_errors = (
                [{
                    'error_code': E_TOOL_UNAVAILABLE,
                    'error': json_data['degradation_reasons'][0],
                }] if json_data['degraded'] else []
            )
            print(format_cli_json(
                args, json_data,
                errors=json_errors,
                status='unknown' if json_errors else None,
                scope=json_data['coverage'],
            ))
        else:
            print(f"\n未覆盖的时序路径 (延迟>={args.min_latency}级, 共 {len(uncovered)} 条):")
            print()
            for p in uncovered[:args.limit]:
                src = p['source'].split('.')[-1]
                dst = p['target'].split('.')[-1]
                print(f"  {src:30s} → {dst:30s}  latency={p['latency']}  {p['relation']}")
            if len(uncovered) > args.limit:
                print(f"\n  ... 还有 {len(uncovered) - args.limit} 条")
            print(f"\nSVA 建议:")
            for s in suggestions[:10]:
                print(f"  {s['property_template']}")

        return {'success': True}
def run_verify_map(args):
    """模块验证覆盖率地图"""
    from navisv.graph.verify_mapper import VerifyMapper, export_verify_json
    from navisv.graph.temporal_analyzer import TemporalAnalyzer

    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        # 加载 SVA
        sva_parser = None
        sva_file = args.file.replace('.sv', '_sva.sv')
        if os.path.exists(sva_file):
            from navisv.parsers.sva_parser import SVAParser
            sva_parser = SVAParser(sva_file).parse()

        # 加载 CoverGroup
        cg_analyzer = dd._covergroup_analyzer

        # 创建 TemporalAnalyzer
        ta = TemporalAnalyzer(dg)

        # 创建 VerifyMapper
        mapper = VerifyMapper(dg, sva_parser, cg_analyzer, ta)

        # 确定模块前缀
        module_prefix = args.module
        if not module_prefix:
            # 自动检测: 取第一个模块
            for n in dg.graph.nodes:
                parts = n.split('.')
                if len(parts) >= 2:
                    module_prefix = parts[0]
                    break

        # 分析
        report = mapper.analyze(module_prefix)
        fmt = _resolve_format(args)

        json_data = export_verify_json(report)

        if fmt == 'json':
            print(format_cli_json(args, json_data))
        else:
            # text
            summary = json_data['summary']
            print(f"\n{'='*60}")
            print(f"模块验证覆盖率地图: {report.module}")
            print(f"{'='*60}")
            print(f"  总信号: {summary['total_signals']}")
            print(f"  SVA 覆盖: {summary['sva_covered']}")
            print(f"  Coverage 覆盖: {summary['coverage_covered']}")
            print(f"  双覆盖: {summary['both_covered']}")
            print(f"  未覆盖: {summary['neither_covered']}")
            print(f"  验证率: {summary['verify_rate']}%")

            # 按等级分组显示
            full = [s for s in report.signals if s.verify_level == 'full']
            sva_only = [s for s in report.signals if s.has_sva and not s.has_coverage]
            cov_only = [s for s in report.signals if s.has_coverage and not s.has_sva]
            none_list = [s for s in report.signals if s.verify_level == 'none']

            if full:
                print(f"\n✅ 双覆盖 ({len(full)}):")
                for s in full[:10]:
                    print(f"  {s.signal.split('.')[-1]:30s}  SVA={s.sva_properties}  CG={s.covergroups}")

            if sva_only:
                print(f"\n⚠️  仅SVA ({len(sva_only)}):")
                for s in sva_only[:10]:
                    print(f"  {s.signal.split('.')[-1]:30s}  SVA={s.sva_properties}")

            if cov_only:
                print(f"\n⚠️  仅Coverage ({len(cov_only)}):")
                for s in cov_only[:10]:
                    print(f"  {s.signal.split('.')[-1]:30s}  CG={s.covergroups}")

            if none_list:
                print(f"\n❌ 未覆盖 ({len(none_list)}):")
                for s in none_list[:args.limit]:
                    kind_icon = {'Port': '📌', 'State': '📦', 'Net': '🔗'}.get(s.kind, '?')
                    print(f"  {kind_icon} {s.signal.split('.')[-1]:30s}  {s.kind}  {s.timing}")
                if len(none_list) > args.limit:
                    print(f"  ... 还有 {len(none_list) - args.limit} 个")

            # SVA 属性列表
            if report.sva_properties:
                print(f"\nSVA 属性 ({len(report.sva_properties)}):")
                for p in report.sva_properties[:10]:
                    print(f"  {p['name']:30s}  signals={p.get('signals', [])[:3]}")

            # CoverGroup 列表
            if report.covergroups:
                print(f"\nCoverGroup ({len(report.covergroups)}):")
                for cg in report.covergroups:
                    print(f"  {cg['name']:30s}  cp={cg.get('coverpoint_count', 0)}  cx={cg.get('cross_count', 0)}")

        return {'success': True}
def run_risk(args):
    """信号风险/复杂度分析"""
    from navisv.graph.risk_analyzer import RiskAnalyzer, export_risk_json

    errors = check_tools()
    if errors:
        return report_failure(args, '; '.join(errors), E_TOOL_UNAVAILABLE)

    with design_session(args, prefix='navisv_cli_') as dd:
        dg = dd.design_graph

        # F3: 不自动推断模块前缀；省略 --module 时统计整张图，
        # 避免 risk 报数与直接数图不一致。显式 --module 仍可做范围过滤。
        module_prefix = args.module or ''
        analyzer = RiskAnalyzer(dg, module_prefix)
        report = analyzer.analyze()
        fmt = _resolve_format(args)

        json_data = export_risk_json(report)

        if fmt == 'json':
            print(format_cli_json(args, json_data))
        else:
            # text
            gm = json_data['graph_metrics']
            print(f"\n{'='*70}")
            print(f"信号风险/复杂度分析: {report.module}")
            print(f"{'='*70}")
            print(f"  全图: {report.graph_nodes} 节点 / {report.graph_edges} 边")
            print(f"  当前范围 ({report.scope_filter}): {gm['nodes']} 节点 / {gm['edges']} 边")
            print(f"  强连通分量: {gm['scc_count']} (最大: {gm['scc_max_size']})")
            print(f"  是否DAG: {gm['is_dag']}")
            print(f"  平均入度: {gm['avg_in_degree']}  平均出度: {gm['avg_out_degree']}")
            print(f"  最大入度: {gm['max_in_degree']}  最大出度: {gm['max_out_degree']}")

            print(f"\n风险分布:")
            print(f"  🔴 关键: {report.critical_nodes}")
            print(f"  🟠 高:   {report.high_risk_nodes}")
            print(f"  🟡 中:   {report.medium_risk_nodes}")
            print(f"  🟢 低:   {report.low_risk_nodes}")

            # 高风险信号
            high_risk = [n for n in report.nodes if n.risk_level in ('critical', 'high')]
            if high_risk:
                print(f"\n🔴 高风险信号 (前 {min(args.limit, len(high_risk))} 个):")
                print(f"  {'信号':25s} {'综合':>6s} {'功能':>6s} {'时序':>6s} {'等级':8s} {'入度':>5s} {'出度':>5s} {'fan-in':>7s} {'位宽':>5s} {'因素'}")
                for n in high_risk[:args.limit]:
                    short = n.signal.split('.')[-1]
                    factors = ', '.join(n.func_factors[:1] + n.timing_factors[:1])
                    print(f"  {short:25s} {n.total_score:>6.1f} {n.func_complexity:>6.1f} {n.timing_complexity:>6.1f} {n.risk_level:8s} {n.in_degree:>5} {n.out_degree:>5} {n.fanin_size:>7} {n.bit_width:>5} {factors}")

            # 中风险信号
            med_risk = [n for n in report.nodes if n.risk_level == 'medium']
            if med_risk:
                print(f"\n🟡 中风险信号 (前 {min(10, len(med_risk))} 个):")
                print(f"  {'信号':25s} {'综合':>6s} {'功能':>6s} {'时序':>6s} {'因素'}")
                for n in med_risk[:10]:
                    short = n.signal.split('.')[-1]
                    factors = ', '.join(n.func_factors[:1] + n.timing_factors[:1])
                    print(f"  {short:25s} {n.total_score:>6.1f} {n.func_complexity:>6.1f} {n.timing_complexity:>6.1f} {factors}")

            # 关键路径
            if json_data.get('critical_paths'):
                print(f"\n⏱️ 时序关键路径:")
                for i, cp in enumerate(json_data['critical_paths']):
                    names = [p.split('.')[-1] for p in cp['path']]
                    print(f"  路径 {i+1}: {' → '.join(names)} (深度={cp['depth']})")

            # 二维分布
            print(f"\n二维分布:")
            print(f"  {'':20s} {'时序低(<40)':>12s} {'时序中(40-60)':>12s} {'时序高(≥60)':>12s}")
            func_low = [n for n in report.nodes if n.func_complexity < 40]
            func_mid = [n for n in report.nodes if 40 <= n.func_complexity < 60]
            func_high = [n for n in report.nodes if n.func_complexity >= 60]
            for label, group in [('功能低(<40)', func_low), ('功能中(40-60)', func_mid), ('功能高(≥60)', func_high)]:
                t_low = len([n for n in group if n.timing_complexity < 40])
                t_mid = len([n for n in group if 40 <= n.timing_complexity < 60])
                t_high = len([n for n in group if n.timing_complexity >= 60])
                print(f"  {label:20s} {t_low:>12} {t_mid:>12} {t_high:>12}")

        return {'success': True}
if __name__ == "__main__":
    sys.exit(main())
