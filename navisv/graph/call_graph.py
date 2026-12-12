"""
call_graph.py - 函数调用图查询 API
"""

from typing import Dict, List, Any, Optional
from navisv.parsers.call_graph_parser import CallGraphParser, CallInfo


class CallGraph:
    """函数调用图查询接口"""
    
    def __init__(self, parser: CallGraphParser):
        self._parser = parser
    
    def get_methods(self, class_path: str) -> List[Dict[str, Any]]:
        """获取类的所有方法（含继承）"""
        result = []
        seen = set()
        
        # 当前类的方法
        for path, m in self._parser.methods.items():
            if m.class_name == class_path and m.name not in seen:
                seen.add(m.name)
                result.append(self._method_to_dict(m))
        
        # 继承的方法
        cls_info = self._parser._class_info.get(class_path, {})
        base = cls_info.get('base_class')
        while base:
            for path, m in self._parser.methods.items():
                if m.class_name == base and m.name not in seen:
                    seen.add(m.name)
                    result.append(self._method_to_dict(m))
            base_info = self._parser._class_info.get(base, {})
            base = base_info.get('base_class')
        
        return result
    
    def get_calls_from(self, method_path: str) -> List[Dict[str, Any]]:
        """获取方法的所有调用"""
        calls = self._parser.calls.get(method_path, [])
        return [self._call_to_dict(c) for c in calls]
    
    def get_forks(self, class_path: str) -> List[Dict[str, Any]]:
        """获取类的所有 fork 块"""
        forks = self._parser.forks.get(class_path, [])
        return [self._fork_to_dict(f) for f in forks]
    
    def _method_to_dict(self, m) -> Dict[str, Any]:
        return {
            'name': m.name,
            'full_path': m.full_path,
            'class_name': m.class_name,
            'kind': m.kind,
            'is_virtual': m.is_virtual,
        }
    
    def _call_to_dict(self, c: CallInfo) -> Dict[str, Any]:
        return {
            'callee': c.callee,
            'callee_path': c.callee_path,
            'target_class': c.target_class,
            'is_super': c.is_super,
            'is_constructor': c.is_constructor,
            'is_randomize': c.is_randomize,
            'is_builtin': c.is_builtin,
            'arguments': c.arguments,
        }
    
    def _fork_to_dict(self, f) -> Dict[str, Any]:
        return {
            'name': f.name,
            'parent_method': f.parent_method,
            'join_type': f.join_type,
            'branches': [self._call_to_dict(b) for b in f.branches],
        }

    # ================================================================
    # 导出
    # ================================================================
