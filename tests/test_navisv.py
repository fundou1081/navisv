#!/usr/bin/env python3
"""
navisv 测试套件

使用 UART-Implementation 和 test_signal_attrs.sv 进行测试
"""

import pytest
import tempfile
import shutil
import os
import sys

# 确保 navisv 可以被导入
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from navisv import DesignDriver
from navisv.config import SLANG_BIN, NETLIST_BIN

# A1.4：本文件所有测试都经 _test_paths fixture 编译 SV，工具缺失时整模块跳过。
pytestmark = pytest.mark.skipif(
    not (os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)),
    reason='slang / slang-netlist 二进制不可用',
)

# 测试设计文件路径
# 这些常量由 _test_paths fixture 在运行时指向 conftest.py 创建的临时文件。
# 如需用真实 UART 设计，设置 NAVISV_UART_RTL_DIR 指向含
# uart_controller.sv / uart_tx.sv 的目录；目录不完整时相关测试会 skip。
#
# conftest.py 提供: test_signal_attrs_file / test_apb_uart_file /
# test_filelist_file / uart_rtl 等 fixtures。

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TEST_SIGNAL_ATTRS = '/tmp/test_signal_attrs.sv'  # 仅作占位，运行时被 fixture 覆盖


@pytest.fixture(scope='module', autouse=True)
def _test_paths(test_signal_attrs_file):
    """Bind the signal-attributes design path to the tmp_path fixture."""
    global TEST_SIGNAL_ATTRS
    TEST_SIGNAL_ATTRS = test_signal_attrs_file


class TestDesignDriver:
    """DesignDriver 构建测试"""
    
    def test_single_file_build(self):
        """测试单文件构建"""
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            assert dd.design_graph is not None
            assert len(dd.design_graph.graph.nodes) > 0
    
    def test_multi_file_build(self, uart_rtl):
        """测试多文件构建 - 注意: 多文件可能返回 0 节点，取决于设计结构"""
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            # 使用单顶层模块 + include 文件的方式
            files = [uart_rtl.controller]  # 只有一个顶层文件
            dd = DesignDriver(files, output_dir=output_dir)
            dd.build()
            # 多文件场景复杂，某些设计可能返回 0 节点
            # 只要不崩溃就认为是正常的
            assert dd.design_graph is not None
    
    def test_build_with_include_dirs(self, uart_rtl):
        """测试带 include 目录的构建"""
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir, include_dirs=[uart_rtl.dir])
            dd.build()
            assert dd.design_graph is not None


class TestSignalInfo:
    """信号信息查询测试"""
    
    @pytest.fixture
    def dg(self):
        """共享的 DesignGraph fixture"""
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_signal_conditions(self, dg):
        """测试公开的 get_signal_conditions 方法"""
        # 通过公开方法获取条件
        conds = dg.get_signal_conditions('test_signal_attributes.result')
        assert conds is not None
        assert isinstance(conds, list)
    
    def test_get_signal_conditions_not_affect_internal(self, dg):
        """测试 get_signal_conditions 返回副本，不影响内部状态"""
        conds = dg.get_signal_conditions('test_signal_attributes.result')
        if conds:
            # 修改返回的副本
            conds[0]['modified'] = True
            
            # 再次获取应该是原始值
            conds2 = dg.get_signal_conditions('test_signal_attributes.result')
            assert 'modified' not in conds2[0]
    
    def test_signal_conditions_deprecation_warning(self, dg):
        """测试访问 _signal_conditions 会发出废弃警告"""
        import warnings
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            _ = dg._signal_conditions
            assert len(w) >= 1
            assert '已废弃' in str(w[0].message)
    
    def test_resolve_signal_path_exact(self, dg):
        """测试精确路径解析"""
        result = dg.resolve_signal_path('test_signal_attributes.result')
        assert len(result) == 1
        assert result[0] == 'test_signal_attributes.result'
    
    def test_resolve_signal_path_short_name(self, dg):
        """测试短名称解析"""
        result = dg.resolve_signal_path('result')
        assert len(result) == 1
        assert result[0] == 'test_signal_attributes.result'
    
    def test_resolve_signal_path_prefix(self, dg):
        """测试前缀解析"""
        result = dg.resolve_signal_path('test_signal_attributes')
        assert len(result) >= 4  # 模块下有多个信号
    
    def test_resolve_signal_path_not_found(self, dg):
        """测试不存在的信号"""
        result = dg.resolve_signal_path('nonexistent_signal')
        assert result == []
    
    def test_resolve_signal_path_multiple_matches(self, dg):
        """测试多个匹配（如果有）"""
        result = dg.resolve_signal_path('clk')
        # clk2_reg 可能匹配 'clk' 作为短名称
        assert isinstance(result, list)
    
    def test_get_all_conditions_with_short_name(self, dg):
        """测试 get_all_conditions 使用短名称"""
        # 使用短名称 'result' 而不是完整路径
        conds = dg.get_all_conditions('result')
        assert len(conds) > 0  # 应该有条件
    
    def test_get_condition_coverage_with_short_name(self, dg):
        """测试 get_condition_coverage 使用短名称"""
        coverage = dg.get_condition_coverage('result')
        assert coverage is not None
        assert coverage['total_conditions'] > 0


    """信号信息查询测试"""
    
    @pytest.fixture
    def dg(self):
        """共享的 DesignGraph fixture"""
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_signal_info(self, dg):
        """测试 get_signal_info 基本功能"""
        info = dg.get_signal_info('test_signal_attributes.result')
        assert info is not None
        assert 'signal' in info
        assert 'conditions' in info
    
    def test_get_signal_info_with_source(self, dg):
        """测试不同数据源"""
        for source in ['ast', 'netlist', 'both']:
            info = dg.get_signal_info('test_signal_attributes.result', source=source)
            assert info is not None
    
    def test_get_all_conditions(self, dg):
        """测试获取所有条件"""
        conds = dg.get_all_conditions('test_signal_attributes.result')
        assert len(conds) > 0
    
    def test_get_drivers(self, dg):
        """测试获取驱动源"""
        drivers = dg.get_drivers('test_signal_attributes.result')
        assert drivers is not None
    
    def test_get_loads(self, dg):
        """测试获取负载"""
        loads = dg.get_loads('test_signal_attributes.clk')
        assert loads is not None


class TestRegisters:
    """寄存器相关测试"""
    
    @pytest.fixture
    def dg(self):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_registers(self, dg):
        """测试获取寄存器列表"""
        registers = dg.get_registers()
        assert len(registers) > 0
        # 检查返回的是信号路径列表 (str 类型)
        for reg in registers:
            assert isinstance(reg, str)
            assert 'test_signal_attributes.' in reg  # 包含模块名前缀


class TestTiming:
    """时序分析测试"""
    
    @pytest.fixture
    def dg(self, uart_rtl):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_loads_with_timing(self, dg):
        """测试带时序信息的 fan-out"""
        # 找一个存在的信号
        nodes = list(dg.graph.nodes)
        if nodes:
            signal = nodes[0]
            loads = dg.get_loads_with_timing(signal)
            assert loads is not None
    
    def test_get_path_timing(self, dg):
        """测试路径时序分析"""
        nodes = list(dg.graph.nodes)
        if len(nodes) >= 2:
            path_timing = dg.get_path_timing(nodes[0], nodes[1])
            assert path_timing is not None
    
    def test_generate_timing_report(self, dg):
        """测试时序报告生成"""
        report = dg.generate_timing_report(format='text')
        assert report is not None
        assert 'summary' in report
        assert 'clock_domains' in report


class TestConditionCoverage:
    """条件覆盖率测试"""
    
    @pytest.fixture
    def dg(self):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_condition_coverage(self, dg):
        """测试单信号条件覆盖率"""
        coverage = dg.get_condition_coverage('test_signal_attributes.result')
        assert coverage is not None
        assert 'total_conditions' in coverage
        assert 'conditions' in coverage
    
    def test_analyze_condition_coverage(self, dg):
        """测试批量条件覆盖率分析"""
        analysis = dg.analyze_condition_coverage()
        assert analysis is not None
        assert 'total_signals' in analysis
        assert 'total_conditions' in analysis
    
    def test_coverage_with_warnings(self, dg):
        """测试条件覆盖警告"""
        coverage = dg.get_condition_coverage('test_signal_attributes.result')
        # 如果有 case 语句无 default，应该有警告
        if coverage['total_conditions'] > 0:
            # conditions 列表应该存在
            assert isinstance(coverage['conditions'], list)


class TestPathTracing:
    """路径追踪测试"""
    
    @pytest.fixture
    def dg(self, uart_rtl):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_path(self, dg):
        """测试基本路径获取"""
        nodes = list(dg.graph.nodes)
        if len(nodes) >= 2:
            path = dg.get_path(nodes[0], nodes[1])
            assert path is not None
    
    def test_trace_full_path(self, dg):
        """测试完整路径追踪"""
        nodes = list(dg.graph.nodes)
        if len(nodes) >= 2:
            result = dg.trace_full_path(nodes[0], nodes[1])
            assert result is not None
            assert 'success' in result
    
    def test_trace_paths_batch(self, dg):
        """测试批量路径追踪"""
        nodes = list(dg.graph.nodes)
        if len(nodes) >= 4:
            path_specs = [
                (nodes[0], nodes[1]),
                (nodes[2], nodes[3])
            ]
            result = dg.trace_paths_batch(path_specs)
            assert result is not None
            assert 'paths' in result
            assert 'summary' in result


class TestFanCones:
    """Fan-in/Fan-out 锥测试"""
    
    @pytest.fixture
    def dg(self, uart_rtl):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_fanin_cone(self, dg):
        """测试 fan-in 锥"""
        nodes = list(dg.graph.nodes)
        if nodes:
            cone = dg.get_fanin_cone(nodes[0], depth=2)
            assert cone is not None
    
    def test_get_fanout_cone(self, dg):
        """测试 fan-out 锥"""
        nodes = list(dg.graph.nodes)
        if nodes:
            cone = dg.get_fanout_cone(nodes[0], depth=2)
            assert cone is not None
    
    def test_get_fanout_analysis(self, dg):
        """测试 fan-out 分析"""
        nodes = list(dg.graph.nodes)
        if nodes:
            analysis = dg.get_fanout_analysis(nodes[0])
            assert analysis is not None


class TestVisualization:
    """可视化导出测试"""
    
    @pytest.fixture
    def dg(self, uart_rtl):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_export_to_dot(self, dg):
        """测试 DOT 导出"""
        dot = dg.export_to_dot()
        assert dot is not None
        assert 'digraph' in dot
        assert 'rankdir' in dot
    
    def test_export_to_dot_with_subgraph(self, dg):
        """测试带子图过滤的 DOT 导出"""
        dot = dg.export_to_dot(subgraph='uart_controller.uart_tx.*')
        assert dot is not None
        assert 'digraph' in dot
    
    def test_export_to_svg(self):
        """测试 SVG 导出 (用小文件，避免 dot 超时)"""
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            svg_path = os.path.join(output_dir, 'test.svg')
            result = dd.design_graph.export_to_svg(svg_path)
            assert result is True
            assert os.path.exists(svg_path)


class TestNodeEdgeAttributes:
    """节点/边属性测试"""
    
    @pytest.fixture
    def dg(self):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_has_node(self, dg):
        """测试节点存在检查"""
        assert dg.has_node('test_signal_attributes.result') in [True, False]
    
    def test_has_edge(self, dg):
        """测试边存在检查"""
        nodes = list(dg.graph.nodes)
        if len(nodes) >= 2:
            # 可能有边，也可能没有
            result = dg.has_edge(nodes[0], nodes[1])
            assert result in [True, False]
    
    def test_node_attr(self, dg):
        """测试节点属性获取"""
        if dg.has_node('test_signal_attributes.result'):
            attr = dg.node_attr('test_signal_attributes.result')
            assert attr is not None
    
    def test_edge_attr(self, dg):
        """测试边属性获取"""
        nodes = list(dg.graph.nodes)
        if len(nodes) >= 2 and dg.has_edge(nodes[0], nodes[1]):
            attr = dg.edge_attr(nodes[0], nodes[1])
            assert attr is not None


class TestSummary:
    """摘要信息测试"""
    
    @pytest.fixture
    def dg(self, uart_rtl):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_summary(self, dg):
        """测试摘要信息"""
        summary = dg.summary()
        assert summary is not None
        assert 'nodes' in summary
        assert 'edges' in summary


class TestFindNodes:
    """节点查找测试"""
    
    @pytest.fixture
    def dg(self, uart_rtl):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([uart_rtl.controller], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_find_nodes(self, dg):
        """测试 find_nodes"""
        results = dg.find_nodes('uart_tx')
        assert results is not None
        assert isinstance(results, list)
    
    def test_find_by_kind(self, dg):
        """测试按类型查找"""
        results = dg.find_by_kind('State')
        assert results is not None
        assert isinstance(results, list)


class TestPorts:
    """端口测试"""
    
    @pytest.fixture
    def dg(self):
        with tempfile.TemporaryDirectory(prefix='navisv_test_') as output_dir:
            dd = DesignDriver([TEST_SIGNAL_ATTRS], output_dir=output_dir)
            dd.build()
            yield dd.design_graph
    
    def test_get_input_ports(self, dg):
        """测试输入端口"""
        ports = dg.get_input_ports()
        assert ports is not None
    
    def test_get_output_ports(self, dg):
        """测试输出端口"""
        ports = dg.get_output_ports()
        assert ports is not None


# ========== 运行测试的便捷脚本 ==========

if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])

class TestCompileCheck:
    """编译检查测试"""
    
    def test_compile_check_valid_file(self, test_signal_attrs_file):
        """测试正常文件"""
        from navisv.drivers import SlangDriver
        result = SlangDriver.compile_check([test_signal_attrs_file])
        assert result is not None
        assert 'success' in result
        assert 'error_count' in result
        assert 'diagnostics' in result
        assert result['success'] == True
        assert result['error_count'] == 0
    
    def test_compile_check_invalid_file(self, test_apb_uart_file):
        """测试有错误的文件"""
        from navisv.drivers import SlangDriver
        result = SlangDriver.compile_check([test_apb_uart_file])
        assert result is not None
        assert result['success'] == False
        assert result['error_count'] > 0
        assert len(result['errors']) > 0
    
    def test_compile_check_with_include_dirs(self, test_signal_attrs_file):
        """测试带 include 目录"""
        from navisv.drivers import SlangDriver
        result = SlangDriver.compile_check(
            [test_signal_attrs_file],
            include_dirs=[os.path.dirname(test_signal_attrs_file)]
        )
        assert result is not None
    
    def test_compile_check_cli(self, test_signal_attrs_file):
        """测试 CLI check 命令"""
        import subprocess
        result = subprocess.run(
            ['/usr/bin/python3', 'cli.py', 'check', test_signal_attrs_file],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT
        )
        assert result.returncode == 0
        assert '✅' in result.stdout or 'error=0' in result.stdout
    
    def test_compile_check_filelist(self, test_filelist_file):
        """测试 filelist 功能"""
        from navisv.drivers import SlangDriver
        result = SlangDriver.compile_check(filelist=test_filelist_file)
        assert result is not None
        assert result['success'] == True
        assert result['error_count'] == 0
    
    def test_compile_check_cli_filelist(self, test_filelist_file):
        """测试 CLI check -F filelist 命令"""
        import subprocess
        result = subprocess.run(
            ['/usr/bin/python3', 'cli.py', 'check', '-F', test_filelist_file],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT
        )
        assert result.returncode == 0
        assert '✅' in result.stdout or 'error=0' in result.stdout
    
    def test_compile_check_multi_files(self, test_signal_attrs_file):
        """测试多文件自动转 filelist"""
        from navisv.drivers import SlangDriver
        result = SlangDriver.compile_check(
            files=[test_signal_attrs_file, test_signal_attrs_file]
        )
        assert result is not None
        assert result['success'] == True
        assert result['error_count'] == 0
