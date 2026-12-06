"""F3: 信号路径规范化工具。

统一处理 slang netlist / slang AST / edge.symbol.path 三种来源的路径，
避免同一信号因为层次前缀重复而产生多个图节点 id。

设计原则：
- 只折叠“相邻重复段”，不猜测非相邻的同名信号，避免误合并不同层次；
- generate scope 的数组下标不影响段身份（genblk[0] 与 genblk 视为同一段）；
- 原始路径不丢弃，调用方可把 original -> canonical 记录为 alias。
"""

import re
from typing import Dict, Iterable, List, Set

_GENERATE_INDEX_RE = re.compile(r"\[\d+\]$")


def _segment_key(segment: str) -> str:
    """返回用于比较层次段身份的 key（去掉 generate 数组下标）。"""
    key = str(segment).strip()
    return _GENERATE_INDEX_RE.sub("", key)


def normalize_path(path: str) -> str:
    """把层级路径规范化为稳定 id。

    示例:
        $root.top.top.q          -> top.q
        top.gen[0].gen.q         -> top.gen[0].q
        top.top.if_stage_i.v     -> top.if_stage_i.v
    """
    if not path:
        return ""

    raw = str(path).strip()
    if not raw:
        return ""

    parts = [p for p in raw.split(".") if p]
    if parts and parts[0] == "$root":
        parts = parts[1:]

    result: List[str] = []
    for part in parts:
        if result and _segment_key(result[-1]) == _segment_key(part):
            continue
        result.append(part)
    return ".".join(result)


def has_repeated_segment(path: str) -> bool:
    """路径中是否存在相邻重复段（generate 下标归一后比较）。"""
    if not path:
        return False
    parts = [p for p in str(path).strip().split(".") if p]
    if parts and parts[0] == "$root":
        parts = parts[1:]
    for prev, cur in zip(parts, parts[1:]):
        if _segment_key(prev) == _segment_key(cur):
            return True
    return False


class PathAliasRegistry:
    """记录 original path -> canonical path 的映射。"""

    def __init__(self) -> None:
        self._aliases: Dict[str, Set[str]] = {}

    def canonicalize(self, path: str) -> str:
        canonical = normalize_path(path)
        if path and path != canonical:
            self._aliases.setdefault(canonical, set()).add(path)
        return canonical

    def aliases_for(self, canonical: str) -> List[str]:
        return sorted(self._aliases.get(canonical, set()))

    def as_dict(self) -> Dict[str, List[str]]:
        return {key: self.aliases_for(key) for key in sorted(self._aliases)}


def leaf_name(path: str) -> str:
    """返回路径叶子名。"""
    return str(path).split(".")[-1] if path else ""


def is_alias_of(path: str, canonical: str) -> bool:
    """判断 path 规范化后是否等于 canonical。"""
    return bool(path) and normalize_path(path) == canonical
