"""Agent 面向工具的稳定输出契约（C0）。

本模块刻意保持**零运行时依赖**（仅用标准库 typing），以便 CLI、Python API
和外部 transport 都能引用同一份错误码与状态词汇。

设计要点：
- 错误码与状态是封闭集合：新增必须同时改本模块、契约测试与命令面基线。
- 所有 --json 输出统一走 make_envelope()：schema_version / ok / op /
  result / errors / status / scope / params。
- 业务数据放在 result，不污染顶层字段。
"""

from typing import Any, Dict, List, Optional

SCHEMA_VERSION = '1.0'

# 封闭错误码集合。新增错误码 = 改契约 + 改测试 + 改基线。
E_INVALID_REQUEST = 'E_INVALID_REQUEST'
E_UNSUPPORTED_OP = 'E_UNSUPPORTED_OP'
E_HANDLER_FAILED = 'E_HANDLER_FAILED'
E_SIGNAL_NOT_FOUND = 'E_SIGNAL_NOT_FOUND'
E_AMBIGUOUS_SIGNAL = 'E_AMBIGUOUS_SIGNAL'
E_TOOL_UNAVAILABLE = 'E_TOOL_UNAVAILABLE'
E_COMPILE_FAILED = 'E_COMPILE_FAILED'

ERROR_CODES = frozenset({
    E_INVALID_REQUEST,
    E_UNSUPPORTED_OP,
    E_HANDLER_FAILED,
    E_SIGNAL_NOT_FOUND,
    E_AMBIGUOUS_SIGNAL,
    E_TOOL_UNAVAILABLE,
    E_COMPILE_FAILED,
})

# 封闭状态集合。ok/error 是 envelope 级；其余是业务级（P1/P2 后续阶段使用）。
STATUS_OK = 'ok'
STATUS_ERROR = 'error'
STATUS_FOUND = 'found'
STATUS_NOT_FOUND = 'not_found'
STATUS_AMBIGUOUS = 'ambiguous'
STATUS_UNKNOWN = 'unknown'
STATUS_UNCERTAIN = 'uncertain'

# C4: 边语义单一策略源。判定「数据边」时必须引用这里，不再各处硬编码。
CLOCK_EDGE_KINDS = frozenset({'PosEdge'})
RESET_EDGE_KINDS = frozenset({'NegEdge'})
TIMING_EDGE_KINDS = frozenset({'PosEdge', 'NegEdge'})
DATA_EDGE_EXCLUDED = TIMING_EDGE_KINDS

# C5: path 结果的口径是封闭集合，避免「graph-shortest / netlist-dataflow」等
# 实现细节散落各处。structural=图拓扑推导；data=netlist 数据流工具推导；
# none=已判定无路径；unknown=依赖缺失，路径存在性未知。
PATH_MODE_STRUCTURAL = 'structural'
PATH_MODE_DATA = 'data'
PATH_MODE_NONE = 'none'
PATH_MODE_UNKNOWN = 'unknown'
PATH_MODES = frozenset({
    PATH_MODE_STRUCTURAL, PATH_MODE_DATA, PATH_MODE_NONE, PATH_MODE_UNKNOWN,
})

STATUSES = frozenset({
    STATUS_OK,
    STATUS_ERROR,
    STATUS_FOUND,
    STATUS_NOT_FOUND,
    STATUS_AMBIGUOUS,
    STATUS_UNKNOWN,
    STATUS_UNCERTAIN,
})


def make_envelope(
    op: str,
    result: Any = None,
    errors: Optional[List[Dict[str, Any]]] = None,
    status: Optional[str] = None,
    scope: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
    ok: Optional[bool] = None,
) -> Dict[str, Any]:
    """构造统一 JSON envelope。

    Args:
        op: 命令名（来自 args.command）。
        result: 业务数据；原 JSON 输出整体收进这里。
        errors: 结构化错误列表；元素应来自异常 to_dict()。
        status: 显式业务状态；省略时按 ok 推导 ok/error。
        scope: 结论口径（C5 起填充）。
        params: 请求参数摘要。
        ok: 顶层成功标记；省略时按 errors / result.success / result.ok 推导。

    Returns:
        字段齐全的 envelope dict。
    """
    errors = list(errors or [])
    # handler 常把业务错误放在 result['errors']；统一提升到 envelope 顶层。
    if not errors and isinstance(result, dict) and isinstance(result.get('errors'), list):
        errors = list(result['errors'])
    if ok is None:
        if errors:
            ok = False
        elif isinstance(result, dict):
            ok = result.get('ok', result.get('success', True)) is not False
        elif result is None:
            # A1.3：handler 未返回业务数据（例如已注册但无分发分支）不能
            # 被推导为成功；否则会产出 rc=0 的假成功 envelope。
            ok = False
        else:
            ok = True

    if status is None:
        if isinstance(result, dict) and result.get('status') in STATUSES:
            status = result['status']
        else:
            status = STATUS_OK if ok else STATUS_ERROR

    if status not in STATUSES:
        raise ValueError(f'unknown status: {status!r}')

    return {
        'schema_version': SCHEMA_VERSION,
        'ok': ok,
        'op': op,
        'result': result,
        'errors': errors,
        'status': status,
        'scope': dict(scope or {}),
        'params': dict(params or {}),
    }


def truncation_metadata(reason: str, checked: Optional[int] = None,
                        total: Optional[int] = None) -> Dict[str, Any]:
    """C2：截断/覆盖元数据，所有有界枚举统一使用。"""
    coverage: Dict[str, Any] = {'truncated': True, 'reason': reason}
    if checked is not None:
        coverage['checked'] = checked
    if total is not None:
        coverage['total'] = total
    return {
        'truncated': True,
        'truncation_reason': reason,
        'coverage': coverage,
    }


def exit_code_for(envelope: Dict[str, Any]) -> int:
    """C1：rc 与 envelope.ok 的唯一映射。

    默认规则：operational failure → rc=1；业务未找到由业务 status 表达，
    不在此处产生例外。封闭例外清单当前为空；新增例外必须改本函数、
    契约测试和命令面基线。
    """
    return 0 if envelope.get('ok') else 1
