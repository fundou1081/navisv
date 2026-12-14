"""M1 测试: interface/modport 跨模块建模。

口径：
- 纯函数提取器从 AST JSON 得到 interface 实例、modport 方向、实例绑定；
- 图构建只标注既有节点/边，不新增拓扑；
- trace 的 JSON/文本暴露接口绑定；未解析的 ifaceInstance 不猜测连接。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from navisv.config import NETLIST_BIN, SLANG_BIN
from navisv.graph.interface_model import extract_interface_model
from navisv.parsers.ast_parser import ASTParser
from navisv.parsers.netlist_parser import NetlistParser
from navisv.graph.graph_builder import GraphBuilder
from navisv.graph.design_graph import DesignGraph

NAVISV_ROOT = Path(__file__).resolve().parent.parent
CLI = NAVISV_ROOT / 'cli.py'
HAS_TOOLS = os.path.isfile(SLANG_BIN) and os.path.isfile(NETLIST_BIN)
requires_tools = pytest.mark.skipif(
    not HAS_TOOLS, reason='slang / slang-netlist 二进制不可用',
)

SV = r'''
interface bus_if;
  logic req;
  logic ack;
  logic [7:0] data;
  modport master (output req, data, input ack);
  modport slave  (input req, data, output ack);
endinterface

module top;
  logic clk;
  bus_if bus();
  master u_master (.clk(clk), .bus(bus.master));
  slave  u_slave  (.clk(clk), .bus(bus.slave));
endmodule

module master (input logic clk, bus_if.master bus);
  always_ff @(posedge clk) begin
    bus.req <= 1'b1;
    bus.data <= 8'h5a;
  end
endmodule

module slave (input logic clk, bus_if.slave bus);
  logic [7:0] rx;
  always_ff @(posedge clk) begin
    if (bus.req) rx <= bus.data;
    bus.ack <= 1'b1;
  end
endmodule
'''

SYNTHETIC_AST = {
    'design': {'kind': 'Root', 'members': [
        {'kind': 'Instance', 'name': 'top', 'addr': 1, 'body': {
            'kind': 'InstanceBody', 'definition': '10 top', 'members': [
                {'kind': 'Instance', 'name': 'bus', 'addr': 2, 'body': {
                    'kind': 'InstanceBody', 'definition': '11 bus_if', 'members': [
                        {'kind': 'Variable', 'name': 'req'},
                        {'kind': 'Modport', 'name': 'm', 'members': [
                            {'kind': 'ModportPort', 'name': 'req', 'direction': 'Out'},
                        ]},
                    ],
                }},
                {'kind': 'Instance', 'name': 'u_m', 'addr': 3,
                 'connections': [
                     {'port': {'kind': 'InterfacePort', 'name': 'bus',
                               'interfaceDef': 'bus_if', 'modport': 'm'},
                      'ifaceInstance': '2 bus', 'modport': '99 m'},
                 ],
                 'body': {'kind': 'InstanceBody', 'definition': '12 master',
                          'members': []}},
            ],
        }},
    ]},
    'definitions': [
        {'kind': 'Definition', 'name': 'bus_if', 'addr': 11,
         'definitionKind': 'Interface'},
        {'kind': 'Definition', 'name': 'top', 'addr': 10,
         'definitionKind': 'Module'},
        {'kind': 'Definition', 'name': 'master', 'addr': 12,
         'definitionKind': 'Module'},
    ],
}


class TestExtractorPure:
    def test_synthetic_ast(self):
        model = extract_interface_model(SYNTHETIC_AST)
        assert list(model.interfaces) == ['top.bus']
        info = model.interfaces['top.bus']
        assert info.type_name == 'bus_if'
        assert info.signals == ['req']
        assert info.modports['m'].ports == {'req': 'Out'}
        assert len(model.bindings) == 1
        binding = model.bindings[0]
        assert (binding.instance, binding.port, binding.modport) == ('top.u_m', 'bus', 'm')
        assert binding.ports == {'req': 'Out'}
        assert not model.unresolved_bindings

    def test_view_canonical_and_cross_module(self):
        model = extract_interface_model(SYNTHETIC_AST)
        assert model.canonical_signal('top.bus.m.req') == 'top.bus.req'
        assert model.canonical_signal('top.bus.other.req') == 'top.bus.other.req'
        assert model.is_interface_cross_module(
            'top.bus.m.req', 'top.bus.m.ack') is False  # ack 不在信号表
        assert model.is_interface_cross_module('top.bus.m.req', 'top.other.x') is False

    def test_unresolved_binding_is_recorded(self):
        payload = json.loads(json.dumps(SYNTHETIC_AST))
        conn = payload['design']['members'][0]['body']['members'][1]['connections'][0]
        conn.pop('ifaceInstance')
        model = extract_interface_model(payload)
        assert model.bindings == []
        assert model.unresolved_bindings[0]['instance'] == 'top.u_m'

    def test_empty_payload(self):
        model = extract_interface_model({})
        assert model.to_dict() == {
            'interfaces': {}, 'bindings': [], 'unresolved_bindings': [],
        }


@pytest.fixture(scope='module')
def if_design(tmp_path_factory):
    if not HAS_TOOLS:
        pytest.skip('slang / slang-netlist 二进制不可用')
    work = tmp_path_factory.mktemp('m1_if')
    sv = work / 'bus_if.sv'
    ast = work / 'ast.json'
    net = work / 'netlist.json'
    sv.write_text(SV)
    cp = subprocess.run([SLANG_BIN, '--ast-json', str(ast), str(sv)],
                        capture_output=True, text=True, timeout=120)
    assert cp.returncode == 0, cp.stderr[:500]
    cp = subprocess.run([NETLIST_BIN, '--save-netlist', str(net), str(sv)],
                        capture_output=True, text=True, timeout=120)
    assert cp.returncode == 0, cp.stderr[:500]

    ast_data = ASTParser(str(ast)).parse()
    netlist = NetlistParser(str(net)).parse()
    builder = GraphBuilder(
        ast_data, netlist, ast_json_path=str(ast), source_files=[str(sv)],
    )
    graph = builder.build()
    dg = DesignGraph(graph, builder.signal_conditions)
    return {'sv': sv, 'dg': dg, 'graph': graph}


@requires_tools
class TestGraphIntegration:
    def test_model_and_bindings(self, if_design):
        dg = if_design['dg']
        model = dg.get_interface_model()
        assert list(model['interfaces']) == ['top.bus']
        assert {b['modport'] for b in dg.get_interface_bindings()} == {'master', 'slave'}
        assert all(b['interface'] == 'top.bus' for b in dg.get_interface_bindings())

    def test_node_metadata(self, if_design):
        dg = if_design['dg']
        base = dg.node_attr('top.bus.req')
        assert base['kind'] == 'Interface'
        assert base['is_interface_signal'] is True
        assert base['modports']['master']['req'] == 'Out'
        view = dg.node_attr('top.bus.slave.req')
        assert view['is_interface_view'] is True
        assert view['modport'] == 'slave'
        assert view['modport_direction'] == 'In'
        assert view['bound_instance'] == 'top.u_slave'

    def test_edges_tagged_cross_module(self, if_design):
        dg = if_design['dg']
        for src, dst in (('top.bus.master.req', 'top.bus.req'),
                         ('top.bus.req', 'top.bus.slave.req')):
            edge = next(iter(dg.graph[src][dst].values()))
            assert edge['via'] == 'interface'
            assert edge['interface'] == 'top.bus'
            assert edge['cross_module'] is True

    def test_trace_exposes_interface_hop(self, if_design):
        dg = if_design['dg']
        traced = dg.trace_full_path('top.bus.master.req', 'top.u_slave.rx')
        assert traced['status'] == 'found'
        interface_hops = [n['edge'] for n in traced['path']
                          if n['edge']['via'] == 'interface']
        assert interface_hops
        assert interface_hops[0]['modport'] == 'master'
        assert dg.is_interface_cross_module(
            'top.bus.master.req', 'top.bus.slave.req') is True

    def test_info_exposes_interface(self, if_design):
        dg = if_design['dg']
        info = dg.get_signal_info('top.bus.slave.req', source='netlist')
        assert info['interface']['interface'] == 'top.bus'
        assert info['interface']['modport'] == 'slave'
        assert info['interface']['base_signal'] == 'top.bus.req'

    def test_cli_trace_text(self, if_design, monkeypatch, tmp_path):
        monkeypatch.setenv('NAVISV_CACHE_DIR', str(tmp_path / 'cache'))
        proc = subprocess.run(
            [sys.executable, str(CLI), 'trace', str(if_design['sv']),
             'top.bus.master.req', 'top.u_slave.rx'],
            capture_output=True, text=True, timeout=180,
        )
        assert proc.returncode == 0, proc.stderr[:500]
        assert '经接口: top.bus (master)' in proc.stdout
