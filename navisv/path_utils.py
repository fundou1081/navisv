"""F3: 信号路径规范化工具。

统一处理 slang netlist / slang AST / edge.symbol.path 三种来源的路径，
避免同一信号因为层次前缀重复而产生多个图节点 id。

设计原则：
- 只折叠“相邻重复段”，不猜测非相邻的同名信号，避免误合并不同层次；
- generate scope 的数组下标不影响段身份（genblk[0] 与 genblk 视为同一段）；
- 原始路径不丢弃，调用方可把 original -> canonical 记录为 alias。
"""

import re
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set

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


def is_cross_module(src: str, dst: str) -> bool:
    """P2-1: 判断一条边是否跨越顶层模块边界（路径第一段不同）。

    DOT / Mermaid / ELK 三种导出（以及 eco 影响分析）共用这一判定，
    避免各视图对「跨模块」的口径漂移。语义与历史 ``_is_cross_module`` 一致：
    第一段相同即模块内，不同即跨模块。
    """
    sp = str(src).split(".")
    dp = str(dst).split(".")
    return bool(sp and dp and sp[0] != dp[0])


def is_alias_of(path: str, canonical: str) -> bool:
    """判断 path 规范化后是否等于 canonical。"""
    return bool(path) and normalize_path(path) == canonical


class SuffixIndex:
    """A4.2: 路径后缀索引（叶子名 → 完整路径），一次构建、多入口复用。

    只提供**查询能力**，不含任何状态判定或歧义策略：
    ``canonicalize_signal`` / ``_find_condition_key`` / ``resolve_signal_path`` /
    ``_extract_expr_path`` 各自保留原有的匹配顺序、排序口径与四态/异常语义。

    索引保留构建时的插入顺序；需要稳定排序的入口在外壳自行 ``sorted()``。
    """

    def __init__(self, paths: Iterable[str]) -> None:
        self._by_leaf: Dict[str, List[str]] = {}
        for path in paths:
            self._by_leaf.setdefault(leaf_name(path), []).append(path)

    def leaf_matches(self, leaf: str) -> List[str]:
        """返回叶子名精确等于 ``leaf`` 的路径（保留插入顺序的副本）。"""
        return list(self._by_leaf.get(leaf, ()))

    def suffix_matches(self, name: str) -> List[str]:
        """返回 ``path == name`` 或以 ``.<name>`` 结尾的路径（保留插入顺序）。

        与 ``_extract_expr_path`` 的历史口径一致：``name`` 本身可以带层次
        （如 ``u_b.q``），因此按整段后缀匹配，而非只比较叶子名。
        """
        if not name:
            return []
        leaf = leaf_name(name)
        suffix = '.' + name
        return [p for p in self._by_leaf.get(leaf, ()) if p == name or p.endswith(suffix)]


def score_by_scope(matches: Sequence[str], scope_parts: Sequence[str],
                   norm_fn: Callable[[str], str]) -> Optional[str]:
    """A4.2: 多候选按作用域段交集打分，唯一胜者返回路径，否则 ``None``。

    纯函数；``norm_fn`` 由调用方提供（generate 下标口径不在此统一）。
    ``None`` 表示 unknown，调用方决定如何用本入口的契约表达（如 AST 用空串）。
    """
    scope = {norm_fn(part) for part in scope_parts}
    if not scope:
        return None
    scored = []
    for path in matches:
        parts = {norm_fn(part) for part in path.split('.')[:-1]}
        scored.append((len(scope & parts), path))
    if not scored:
        return None
    best = max(score for score, _ in scored)
    winners = [path for score, path in scored if score == best]
    return winners[0] if len(winners) == 1 else None
