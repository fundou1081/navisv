"""CLI 运行时公共服务（A3.1）。

把「参数 → 设计驱动 → envelope → 输出」这套基础设施从 ``cli.py`` 沉积下来，
让 ``cli.py`` 与 ``navisv.graph.*`` 的 handler 共享同一实现，避免
``graph → cli`` 与 ``graph → 包门面`` 的反向依赖。

本模块只依赖 drivers / contracts / 标准库；**不得**导入 ``cli`` 或 ``navisv.graph``。
"""

import json
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager

from navisv.contracts import E_HANDLER_FAILED, STATUS_ERROR, make_envelope
from navisv.drivers import DesignDriver


def cli_envelope(args, result=None, **kwargs):
    """把命令参数与业务数据包装成统一 envelope (C0)。"""
    return make_envelope(getattr(args, 'command', 'unknown'), result, **kwargs)


def _json_default(value):
    """C6: 集合/无序容器不允许被 str() 悄悄泄进 JSON（顺序随 hash seed 变）。"""
    if isinstance(value, (set, frozenset)):
        raise TypeError(
            'unordered collection reached JSON output; sort it explicitly: '
            f'{type(value).__name__}'
        )
    return str(value)


def format_cli_json(args, result=None, **kwargs):
    """--json 的唯一序列化出口；所有命令共用（C6 起拒绝无序容器）。"""
    return json.dumps(
        cli_envelope(args, result, **kwargs),
        indent=2,
        ensure_ascii=False,
        sort_keys=True,
        default=_json_default,
    )


def report_failure(args, message, error_code=E_HANDLER_FAILED,
                   status=STATUS_ERROR):
    """C1：统一失败报告——stderr 文本 + JSON envelope，返回业务失败值。"""
    print(f"错误: {message}", file=sys.stderr)
    if getattr(args, 'json', False):
        print(format_cli_json(
            args,
            errors=[{'error_code': error_code, 'error': message}],
            status=status,
        ))
    return {'success': False}


def _output_path_error(args):
    """C5：拒绝把输出写到输入源文件；扩展名白名单。返回错误文案或 None。"""
    output = getattr(args, 'output', None)
    if not output:
        return None
    if os.path.isdir(output):
        return None
    resolved = os.path.realpath(output)
    inputs = list(getattr(args, 'file', None) or [])
    filelist = getattr(args, 'filelist', None)
    if filelist:
        inputs.append(filelist)
    for src in inputs:
        if src and os.path.realpath(src) == resolved:
            return f'输出路径不能覆盖输入源文件: {output}'
    ext = os.path.splitext(output)[1].lower()
    allowed = {'.json', '.dot', '.mmd', '.html', '.svg', '.png'}
    if ext and ext not in allowed:
        return f'不支持的输出扩展名: {ext} (允许: {", ".join(sorted(allowed))})'
    return None


def _write_text_safe(path, content, args, label='文件'):
    """C5：统一写文件入口，支持 --dry-run；C8/F3 保持 --json stdout 纯净。"""
    stream = sys.stderr if getattr(args, 'json', False) else sys.stdout
    if getattr(args, 'dry_run', False):
        print(f'[dry-run] 不写入 {path} ({len(content)} chars)', file=stream)
        return
    with open(path, 'w') as f:
        f.write(content)
    print(f'{label}: {path}', file=stream)


def build_design_driver(args, files, filelist=None, **kwargs) -> DesignDriver:
    """统一构造 DesignDriver，确保 single_unit / include / filelist 一致透传。"""
    return DesignDriver(
        files,
        output_dir=kwargs.pop('output_dir'),
        include_dirs=getattr(args, 'include', None) or [],
        filelist=filelist,
        single_unit=getattr(args, 'single_unit', False),
        **kwargs,
    )


def _resolve_design_input(args):
    """从 args 解析 (files, filelist) - 二选一。

    Returns:
        (files: List[str], filelist: Optional[str])
    Raises:
        ValueError if both/neither provided
    """
    raw = getattr(args, 'file', None)
    files = raw if isinstance(raw, list) else ([raw] if raw else [])
    files = [f for f in files if f]
    filelist = getattr(args, 'filelist', None)
    if filelist and files:
        raise ValueError("file 和 --filelist 不能同时使用 (二选一)")
    if not filelist and not files:
        raise ValueError("必须提供 file 或 --filelist")
    return files, filelist


@contextmanager
def design_session(args, prefix='navisv_cli_', *, inputs=None,
                   normalize_files=None, **build_kwargs):
    """A3.3：唯一的「参数 → DesignDriver」建图模板（含临时目录生命周期）。

    调用方仍负责前置工具检查与失败 envelope；本函数只保证：
    输入二选一、统一构造、``build()``、异常时清理临时目录，并 yield 已构建的 driver。

    Args:
        inputs: 可选的 ``(files, filelist)``，用于已自行校验输入的 handler（如 elk）。
        normalize_files: 可选回调 ``(args, files, filelist) -> (files, filelist)``，
            供 argparse 位置参数歧义的 handler（如 coverage）修正输入。
        build_kwargs: 透传给 ``build_design_driver``（如 ``cache=False``）。
    """
    files, filelist = inputs if inputs is not None else _resolve_design_input(args)
    if normalize_files is not None:
        files, filelist = normalize_files(args, files, filelist)

    output_dir = tempfile.mkdtemp(prefix=prefix)
    try:
        dd = build_design_driver(
            args, files, filelist=filelist,
            output_dir=output_dir, **build_kwargs,
        )
        dd.build()
        yield dd
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)
