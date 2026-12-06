"""信号解析异常契约 (F2)。

查询结果不再对未知信号静默返回空：调用方可以通过 strict=True
或 CLI 获得显式错误与候选真实 id。
"""

from typing import Any, Dict, List, Optional


class SignalResolutionError(Exception):
    """信号解析失败的基类。"""

    def __init__(self, message: str, query: Optional[str] = None,
                 candidates: Optional[List[str]] = None,
                 status: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.query = query
        self.candidates = list(candidates or [])
        self.status = status

    def to_dict(self) -> Dict[str, Any]:
        """结构化错误，便于 JSON 输出。"""
        return {
            'error': self.message,
            'query': self.query,
            'status': self.status,
            'candidates': self.candidates[:10],
        }


class SignalNotFoundError(SignalResolutionError):
    """图中不存在该信号。"""


class AmbiguousSignalError(SignalResolutionError):
    """信号名匹配到多个节点，需要用户消歧。"""
