"""
DesignDriver - 完整的 DesignGraph 构建器

组合 SlangDriver + NetlistDriver + GraphBuilder + DesignGraph
提供统一的用户接口
"""

import os
import sys
import tempfile
from typing import List, Optional, Dict, Any

from navisv.drivers import SlangDriver, NetlistDriver
from navisv.drivers.netlist_driver import NetlistDriverError
from navisv.parsers import ASTParser, NetlistParser, ConstraintParser, CovergroupParser, SVAParser, CallGraphParser, UVMTestbenchParser
from navisv.graph import GraphBuilder, DesignGraph, ConstraintGraph, CovergroupAnalyzer, SVAGenerator, CallGraph, UVMTestbench


class DesignDriver:
    """
    完整的 DesignGraph 构建器
    
    用户只需要:
        driver = DesignDriver(['design.sv'])
        dg = driver.build()
        print(dg.get_registers())
    
    内部流程:
        1. SlangDriver 生成 ast.json
        2. NetlistDriver 生成 netlist.json
        3. ASTParser 解析 ast.json
        4. NetlistParser 解析 netlist.json
        5. GraphBuilder 构建 MultiDiGraph
        6. 返回 DesignGraph
    """
    
    def __init__(
        self,
        files: List[str],
        top: Optional[str] = None,
        include_dirs: Optional[List[str]] = None,
        defines: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, str]] = None,
        output_dir: Optional[str] = None,
        std: str = '1800-2017',
        single_unit: bool = False,
        cache: bool = True,
        filelist: Optional[str] = None,
        filelist_includes: Optional[List[str]] = None,
    ):
        """
        Args:
            files: 设计文件列表 (单文件场景, 与 filelist 二选一)
            top: 顶层模块名
            include_dirs: include 搜索路径
            defines: 宏定义
            params: 参数覆盖
            output_dir: 输出目录（默认使用临时目录）
            std: 语言标准
            single_unit: 是否将所有文件视为同一编译单元
            cache: 是否使用磁盘缓存（默认开启，可大幅加速重复解析）
            filelist: filelist 文件路径 (用 slang/slang-netlist -F 选项)
            filelist_includes: filelist 内的相对 include 目录

        Note:
            _auto_discover_files 已删除 (历史遗留, 导致 examples/ 多模块互相污染).
            多文件场景请用 --filelist 显式指定.
        """
        if filelist and files:
            raise ValueError("filelist 和 files 不能同时指定 (二选一)")
        if not filelist and not files:
            raise ValueError("必须指定 files 或 filelist 之一")
        self.files = files
        self.top = top
        self.include_dirs = include_dirs or []
        self.defines = defines or {}
        self.params = params or {}
        self.output_dir = output_dir or tempfile.mkdtemp(prefix='navisv_')
        self.std = std
        self.single_unit = single_unit
        self.cache = cache
        self.filelist = filelist
        self.filelist_includes = filelist_includes or []
        self._cache_key: Optional[str] = None
        self._cache_hit: bool = False
        
        # 结果缓存
        self._slang_driver: Optional[SlangDriver] = None
        self._netlist_driver: Optional[NetlistDriver] = None
        self._netlist_result: Optional[Dict] = None
        self._ast_parser: Optional[ASTParser] = None
        self._netlist_parser: Optional[NetlistParser] = None
        self._graph_builder: Optional[GraphBuilder] = None
        self._design_graph: Optional[DesignGraph] = None
        # C2: 图是否来自降级解析（默认否）
        self.graph_degraded: bool = False
        self.graph_degradation_reason: Optional[str] = None
        
        # ConstraintGraph 缓存
        self._constraint_parser: Optional[ConstraintParser] = None
        self._constraint_graph: Optional[ConstraintGraph] = None
        
        # CovergroupAnalyzer 缓存
        self._covergroup_parser: Optional[CovergroupParser] = None
        self._covergroup_analyzer: Optional[CovergroupAnalyzer] = None
        
        # SVA 缓存
        self._sva_parser: Optional[SVAParser] = None
        
        # CallGraph 缓存
        self._call_graph_parser: Optional[CallGraphParser] = None
        self._call_graph: Optional[CallGraph] = None
        
        # UVM Testbench 缓存
        self._uvm_tb_parser: Optional[UVMTestbenchParser] = None
        self._uvm_tb: Optional[UVMTestbench] = None
        
        # 诊断信息
        self._diagnostics: List[Dict[str, Any]] = []
        self._error_count: int = 0
        self._warning_count: int = 0

    def check_tools(self) -> Dict[str, bool]:
        """检查工具是否可用"""
        return {
            'slang': SlangDriver.check_available(),
            'slang-netlist': NetlistDriver.check_available(),
        }
    
    def build(self) -> 'DesignDriver':
        """
        构建 DesignGraph

        流程:
            1. 检查磁盘缓存 → 命中则直接恢复，跳过 slang/netlist 解析
            2. 生成 AST JSON (slang)
            3. 生成 Netlist JSON (slang-netlist)
            4. 解析 JSON → 构建 DesignGraph
            5. 保存到磁盘缓存

        Returns:
            self (链式调用)
        """
        import time

        # ── 1. 尝试从缓存恢复 ───────────────────────────────────────
        if self.cache:
            entry = self._load_from_cache()
            if entry:
                self._cache_hit = True
                return self

        # ── 2. 正常解析流程 ───────────────────────────────────────
        start = time.time()

        self._run_slang()
        self._run_netlist()
        self._parse_jsons()
        self._build_graph()

        build_time = time.time() - start

        # ── 3. 保存到缓存 ─────────────────────────────────────────
        if self.cache:
            self._save_to_cache(build_time)

        return self

    def _load_from_cache(self) -> bool:
        """从 SQLite 缓存恢复，返回是否命中"""
        from navisv.drivers.cache_manager import CacheManager
        import pickle

        entry = CacheManager.get(
            files=self.files,
            include_dirs=self.include_dirs,
            defines=self.defines,
            params=self.params,
            single_unit=self.single_unit,
            filelist=self.filelist,
        )
        if not entry:
            return False

        cache_json_dir = entry.ast_json.replace('/ast.json', '') if entry.ast_json else ''
        if not cache_json_dir or not os.path.exists(cache_json_dir):
            print(f'[cache] 缓存目录不存在，重新解析', file=sys.stderr)
            CacheManager._delete_entry(entry.cache_key)
            return False

        self.output_dir = cache_json_dir
        self._cache_key = entry.cache_key

        # 尝试加载 pickle：slang/netlist driver + 已构建的 DesignGraph
        pickle_path = os.path.join(cache_json_dir, 'design_driver.pkl')
        if os.path.exists(pickle_path):
            try:
                with open(pickle_path, 'rb') as f:
                    self._slang_driver = pickle.load(f)
                npkl = pickle_path.replace('design_driver', 'netlist_driver')
                if os.path.exists(npkl):
                    with open(npkl, 'rb') as f:
                        self._netlist_driver = pickle.load(f)
                graph_restored = False
                graph_pkl = os.path.join(cache_json_dir, 'design_graph.pkl')
                if os.path.exists(graph_pkl):
                    try:
                        with open(graph_pkl, 'rb') as f:
                            self._design_graph = pickle.load(f)
                        graph_restored = True
                    except Exception as exc:
                        print(f'[cache] 图恢复失败: {exc}, 将重建图', file=sys.stderr)
                # A2.5: 图已恢复时只需路径与源文件清单，跳过 37MB JSON 重解析。
                if graph_restored:
                    self._set_json_paths()
                else:
                    self._parse_jsons()
                if graph_restored:
                    # 只重建轻量分析器；昂贵的 graph_builder._add_edges 不再执行。
                    self._build_constraint_graph()
                    self._build_covergroup_analyzer()
                    self._build_sva_parser()
                    self._build_call_graph()
                    self._build_uvm_tb()
                else:
                    self._build_graph()
                mode = ('直接加载 DesignGraph（跳过 slang/netlist/图构建）'
                        if graph_restored else '跳过 slang/netlist（重建图）')
                print(f'[cache HIT] {mode}, key={entry.cache_key[:8]}...)',
                      file=sys.stderr)
                return True
            except Exception as e:
                print(f'[cache] pickle 恢复失败: {e}, 尝试 JSON 恢复', file=sys.stderr)

        # 回退到 JSON 恢复（跳过 slang/netlist，仅解析+图构建）
        print(f'[cache HIT] 跳过 slang/slang-netlist (key={entry.cache_key[:8]}...)', file=sys.stderr)
        self._parse_jsons()
        self._build_graph()
        return True

    def _save_to_cache(self, build_time: float = 0):
        """保存到 SQLite 缓存 (JSON + pickle)"""
        from navisv.drivers.cache_manager import CacheManager
        import pickle
        import time

        try:
            cache_json_dir = CacheManager.copy_to_cache(
                os.path.join(self.output_dir, 'ast.json'),
                os.path.join(self.output_dir, 'netlist.json'),
            )

            # 保存完整 pickle（DesignGraph 对象）
            pickle_path = os.path.join(cache_json_dir, 'design_driver.pkl')
            netlist_pkl = pickle_path.replace('design_driver', 'netlist_driver')
            try:
                with open(pickle_path, 'wb') as f:
                    pickle.dump(self._slang_driver, f)
                with open(netlist_pkl, 'wb') as f:
                    pickle.dump(self._netlist_driver, f)
                # 缓存已构建的图，命中时无需再跑 221s 级 _add_edges
                graph_pkl = os.path.join(cache_json_dir, 'design_graph.pkl')
                with open(graph_pkl, 'wb') as f:
                    pickle.dump(self._design_graph, f)
                pickle_ok = True
            except Exception as e:
                print(f'[cache] pickle 保存失败: {e}', file=sys.stderr)
                pickle_ok = False

            self._cache_key = CacheManager.put(
                files=self.files,
                include_dirs=self.include_dirs,
                defines=self.defines,
                params=self.params,
                ast_json=os.path.join(cache_json_dir, 'ast.json'),
                netlist_json=os.path.join(cache_json_dir, 'netlist.json'),
                graph_data=pickle.dumps(self._slang_driver) if pickle_ok else b'',
                created_at=time.time(),
                single_unit=self.single_unit,
                filelist=self.filelist,
            )

            saved = 'pickle+JSON' if pickle_ok else 'JSON only'
            print(f'[cache SAVE] 已保存 ({saved}, key={self._cache_key[:8]}..., 耗时={build_time:.1f}s)', file=sys.stderr)
        except Exception as e:
            print(f'[cache] 保存失败: {e}', file=sys.stderr)

    @property
    def cache_hit(self) -> bool:
        """上次 build() 是否命中缓存"""
        return getattr(self, '_cache_hit', False)

    @property
    def cache_key(self) -> Optional[str]:
        """缓存 key"""
        return getattr(self, '_cache_key', None)
    
    def _run_slang(self):
        """运行 slang 生成 AST"""
        self._slang_driver = SlangDriver(
            files=self.files,
            output_dir=self.output_dir,
            std=self.std,
            include_dirs=self.include_dirs,
            defines=self.defines,
            top=self.top,
            source_info=True,
            single_unit=self.single_unit,
            filelist=self.filelist,
            filelist_includes=self.filelist_includes,
        )
        result = self._slang_driver.run()
        
        if result['diagnostics']:
            self._diagnostics = result['diagnostics']
        self._error_count = result['error_count']
        self._warning_count = result['warning_count']
    
    def _run_netlist(self):
        """运行 slang-netlist 生成 Netlist

        (Stage 14) 失败时 raise NetlistDriverError (不再静默失败)
        """
        self._netlist_driver = NetlistDriver(
            files=self.files,
            output_dir=self.output_dir,
            std=self.std,
            include_dirs=self.include_dirs,
            defines=self.defines,
            top=self.top,
            single_unit=self.single_unit,
            filelist=self.filelist,
            filelist_includes=self.filelist_includes,
        )
        self._netlist_result = self._netlist_driver.run()
        if not self._netlist_result.get('success', False):
            # 静默失败修复: raise 让调用者看到原因
            stderr = self._netlist_result.get('stderr', '') or ''
            returncode = self._netlist_result.get('returncode', 'N/A')
            # 截取 stderr 最后 800 字符 (避免超长输出)
            tail = stderr[-800:] if len(stderr) > 800 else stderr
            raise NetlistDriverError(
                f"slang-netlist 失败 (returncode={returncode}). "
                f"这是工具错误,不是 navisv bug。stderr 末尾:\n{tail}"
            )
    
    def _set_json_paths(self):
        """只设置产物路径与源文件清单，不解析 JSON（A2.5 缓存命中快路径）。

        轻量分析器（constraint/covergroup/SVA/callgraph/UVM）从 ast.json 路径自行解析，
        只需要 ``_source_files``；已恢复的 DesignGraph 不再需要 ASTParser/NetlistParser。
        """
        ast_json = os.path.join(self.output_dir, 'ast.json')
        self._ast_json_path = ast_json if os.path.exists(ast_json) else None
        self._source_files = self.files

    def _parse_jsons(self):
        """解析 JSON 文件"""
        # A2.5: 路径/源文件统一由轻量方法设置；两处调用口径不再漂移。
        self._set_json_paths()
        ast_json = self._ast_json_path

        # AST
        if ast_json:
            self._ast_parser = ASTParser(ast_json).parse()
        else:
            self._ast_parser = None

        # Netlist
        netlist_json = os.path.join(self.output_dir, 'netlist.json')
        if os.path.exists(netlist_json):
            self._netlist_parser = NetlistParser(netlist_json).parse()
        else:
            self._netlist_parser = None
    
    def _build_graph(self):
        """构建 Graph"""
        if not self._ast_parser or not self._netlist_parser:
            # C2: 仍保留空的 DesignGraph 供 AST-only 分析使用，但显式标记降级；
            # 信号查询结果必须是 unknown，而不是静默的空集/not_found。
            import networkx as nx
            reason = (
                'AST 或 netlist 解析失败，无法构建可信信号图'
                if not self._ast_parser or not self._netlist_parser
                else ''
            )
            self.graph_degraded = True
            self.graph_degradation_reason = reason
            self._design_graph = DesignGraph(
                nx.MultiDiGraph(),
                degraded=True,
                degradation_reason=reason,
            )
            # 即使图构建失败，AST 仍可用于 ConstraintGraph / SVAParser / CallGraph / UVM
            self._build_constraint_graph()
            self._build_covergroup_analyzer()
            self._build_sva_parser()
            self._build_call_graph()
            self._build_uvm_tb()
            return

        self._graph_builder = GraphBuilder(self._ast_parser, self._netlist_parser,
                                               self._ast_json_path, self._source_files)
        graph = self._graph_builder.build()
        self._design_graph = DesignGraph(graph, self._graph_builder.signal_conditions, self._netlist_driver)

        # 构建 ConstraintGraph
        self._build_constraint_graph()

        # 构建 CovergroupAnalyzer
        self._build_covergroup_analyzer()

        # 构建 SVAParser
        self._build_sva_parser()

        # 构建 CallGraph
        self._build_call_graph()

        # 构建 UVM Testbench
        self._build_uvm_tb()
    
    def _build_constraint_graph(self):
        """构建 ConstraintGraph"""
        ast_json = os.path.join(self.output_dir, 'ast.json')
        if os.path.exists(ast_json):
            try:
                self._constraint_parser = ConstraintParser(ast_json, self._source_files)
                self._constraint_parser.parse()
                self._constraint_graph = ConstraintGraph(self._constraint_parser)
            except Exception as e:
                import logging
                logging.getLogger('navisv').warning(f'ConstraintGraph 构建失败: {e}')
                self._constraint_graph = None
    
    def _build_covergroup_analyzer(self):
        """构建 CovergroupAnalyzer"""
        ast_json = os.path.join(self.output_dir, 'ast.json')
        if os.path.exists(ast_json):
            try:
                self._covergroup_parser = CovergroupParser(ast_json)
                self._covergroup_parser.parse()
                self._covergroup_analyzer = CovergroupAnalyzer(
                    self._covergroup_parser, self._constraint_graph
                )
            except Exception as e:
                import logging
                logging.getLogger('navisv').warning(f'CovergroupAnalyzer 构建失败: {e}')
                self._covergroup_analyzer = None
    
    def _build_sva_parser(self):
        """构建 SVAParser"""
        ast_json = os.path.join(self.output_dir, 'ast.json')
        if os.path.exists(ast_json):
            try:
                self._sva_parser = SVAParser(ast_json)
                self._sva_parser.parse()
            except Exception as e:
                import logging
                logging.getLogger('navisv').warning(f'SVAParser 构建失败: {e}')
                self._sva_parser = None
    
    def _build_call_graph(self):
        """构建 CallGraph"""
        ast_json = os.path.join(self.output_dir, 'ast.json')
        if os.path.exists(ast_json):
            try:
                self._call_graph_parser = CallGraphParser(ast_json)
                self._call_graph_parser.parse()
                self._call_graph = CallGraph(self._call_graph_parser)
            except Exception as e:
                import logging
                logging.getLogger('navisv').warning(f'CallGraph 构建失败: {e}')
                self._call_graph = None
    
    def _build_uvm_tb(self):
        """构建 UVM Testbench"""
        ast_json = os.path.join(self.output_dir, 'ast.json')
        if os.path.exists(ast_json):
            try:
                self._uvm_tb_parser = UVMTestbenchParser(ast_json)
                self._uvm_tb_parser.parse()
                self._uvm_tb = UVMTestbench(self._uvm_tb_parser)
            except Exception as e:
                import logging
                logging.getLogger('navisv').warning(f'UVMTestbench 构建失败: {e}')
                self._uvm_tb = None
    
    @property
    def design_graph(self) -> DesignGraph:
        """获取 DesignGraph"""
        if self._design_graph is None:
            self.build()
        return self._design_graph
    
    @property
    def constraint_graph(self) -> Optional[ConstraintGraph]:
        """获取 ConstraintGraph"""
        if self._constraint_graph is None and self._constraint_parser is None:
            self.build()
        return self._constraint_graph
    
    @property
    def covergroups(self) -> Optional[CovergroupAnalyzer]:
        """获取 CovergroupAnalyzer"""
        if self._covergroup_analyzer is None and self._covergroup_parser is None:
            self.build()
        return self._covergroup_analyzer
    
    @property
    def sva_generator(self) -> Optional[SVAGenerator]:
        """获取 SVAGenerator"""
        if self._design_graph is None:
            self.build()
        return SVAGenerator(self._design_graph, self._constraint_graph, self._covergroup_analyzer)
    
    @property
    def sva(self) -> Optional[SVAParser]:
        """获取 SVAParser (SVA 原始数据)"""
        if self._sva_parser is None:
            self.build()
        return self._sva_parser
    
    @property
    def call_graph(self) -> Optional[CallGraph]:
        """获取 CallGraph"""
        if self._call_graph is None and self._call_graph_parser is None:
            self.build()
        return self._call_graph
    
    @property
    def uvm_tb(self) -> Optional[UVMTestbench]:
        """获取 UVMTestbench"""
        if self._uvm_tb is None and self._uvm_tb_parser is None:
            self.build()
        return self._uvm_tb
    
    @property
    def graph(self):
        """直接获取 networkx MultiDiGraph"""
        return self.design_graph.graph
    
    @property
    def diagnostics(self) -> List[Dict[str, Any]]:
        """获取诊断信息"""
        return self._diagnostics
    
    @property
    def error_count(self) -> int:
        """错误数量"""
        return self._error_count
    
    @property
    def warning_count(self) -> int:
        """警告数量"""
        return self._warning_count
    
    @property
    def success(self) -> bool:
        """是否成功（无错误）"""
        return self._error_count == 0
    
    def summary(self) -> Dict[str, Any]:
        """获取摘要"""
        return {
            'files': self.files,
            'output_dir': self.output_dir,
            'success': self.success,
            'error_count': self._error_count,
            'warning_count': self._warning_count,
            'slang_ast': os.path.exists(os.path.join(self.output_dir, 'ast.json')),
            'netlist_json': os.path.exists(os.path.join(self.output_dir, 'netlist.json')),
            'graph': self.design_graph.summary() if self._design_graph else {},
        }
    
    def __repr__(self) -> str:
        if self._design_graph:
            return f"DesignDriver({self.design_graph})"
        return f"DesignDriver(files={len(self.files)})"


def from_files(
    files: List[str],
    top: Optional[str] = None,
    include_dirs: Optional[List[str]] = None,
    **kwargs
) -> DesignGraph:
    """
    便捷函数：从文件列表创建 DesignGraph
    
    Args:
        files: 文件列表
        top: 顶层模块
        include_dirs: include 目录
        **kwargs: 其他参数
    
    Returns:
        DesignGraph
    """
    driver = DesignDriver(files, top=top, include_dirs=include_dirs, **kwargs)
    return driver.build().design_graph


if __name__ == '__main__':
    # 测试
    test_file = '/Users/fundou/my_dv_proj/chipsonar/slang_test/design.sv'
    
    print("=== DesignDriver 测试 ===")
    
    # 检查工具
    driver = DesignDriver([test_file])
    tools = driver.check_tools()
    print(f"Tools: {tools}")
    
    # 构建
    driver.build()
    
    print(f"\nSuccess: {driver.success}")
    print(f"Errors: {driver.error_count}")
    print(f"Warnings: {driver.warning_count}")
    print(f"\nSummary: {driver.summary()}")
    
    print(f"\nDesignGraph: {driver.design_graph}")
    print(f"Registers: {driver.design_graph.get_registers()}")
    print(f"Fan-in cone of 'top.cnt_inst.count': {driver.design_graph.get_fanin_cone('top.cnt_inst.count')}")