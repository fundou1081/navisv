"""信号解析异常契约 (F2 / C0)。

查询结果不再对未知信号静默返回空：调用方可以通过 strict=True
或 CLI 获得显式错误与候选真实 id。

C0：错误码与状态引用 navisv.contracts 的唯一词汇表；to_dict() 输出
可直接放进统一 envelope 的 errors[]。
"""

from typing import Any, Dict, List, Optional

from navisv.contracts import (
    E_AMBIGUOUS_SIGNAL,
    E_SIGNAL_NOT_FOUND,
    E_TOOL_UNAVAILABLE,
    STATUS_AMBIGUOUS,
    STATUS_NOT_FOUND,
    STATUS_UNKNOWN,
)


class SignalResolutionError(Exception):
    """信号解析失败的基类。"""

    error_code: str = ''
    status: Optional[str] = None

    def __init__(self, message: str, query: Optional[str] = None,
                 candidates: Optional[List[str]] = None,
                 status: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.query = query
        self.candidates = list(candidates or [])
        self.status = status or type(self).status

    def to_dict(self) -> Dict[str, Any]:
        """结构化错误，可直接作为 envelope.errors[] 元素。"""
        return {
            'error_code': self.error_code,
            'error': self.message,
            'query': self.query,
            'status': self.status,
            'candidates': self.candidates[:10],
        }


class SignalNotFoundError(SignalResolutionError):
    """图中不存在该信号。"""

    error_code = E_SIGNAL_NOT_FOUND
    status = STATUS_NOT_FOUND


class AmbiguousSignalError(SignalResolutionError):
    """信号名匹配到多个节点，需要用户消歧。"""

    error_code = E_AMBIGUOUS_SIGNAL
    status = STATUS_AMBIGUOUS


class SignalAnalysisUnavailableError(SignalResolutionError):
    """C2：图/上游解析不可用，结论只能是 unknown，不能冒充 not_found。"""

    error_code = E_TOOL_UNAVAILABLE
    status = STATUS_UNKNOWN
