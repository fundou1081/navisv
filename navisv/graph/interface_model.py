"""Interface / modport 跨模块连接模型（M1）。

从 slang ``--ast-json`` 提取三类事实：

1. interface 实例（路径、类型、内部信号、modport 及端口方向）；
2. 模块实例的 ``InterfacePort`` 绑定（哪个实例、哪个 modport、接到哪个 interface 实例）；
3. 供图构建阶段把上述事实落到节点/边属性上的查询 API。

本模块是**纯提取 + 纯查询**：不读图、不改图、不依赖 slang 二进制。
GraphBuilder 负责把模型落到图节点/边；DesignGraph 负责对外暴露。

已知边界：AST 中 ``ifaceInstance`` 缺失的 generic/未解析接口端口不建立绑定，
在 ``unresolved_bindings`` 中记录，不猜测连接。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


def _first_token(value: Any) -> str:
    """slang AST 的 addr 引用形如 '<addr> <name>'，取第一段作为 key。"""
    if value is None:
        return ''
    return str(value).split()[0] if str(value).split() else ''


def _ref_name(value: Any) -> str:
    """取引用中的名字部分（第二段），无名字时返回空串。"""
    parts = str(value or '').split()
    return parts[1] if len(parts) > 1 else ''


@dataclass
class ModportInfo:
    """一个 modport 的端口方向表：signal -> 'In' / 'Out'。"""

    name: str
    ports: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {'name': self.name, 'ports': dict(self.ports)}


@dataclass
class InterfaceInfo:
    """一个 interface 实例。"""

    path: str
    type_name: str
    signals: List[str] = field(default_factory=list)
    modports: Dict[str, ModportInfo] = field(default_factory=dict)

    def signal_path(self, signal: str) -> str:
        return f'{self.path}.{signal}'

    def view_path(self, modport: str, signal: str) -> str:
        """slang-netlist 对 modport 视图的命名口径。"""
        return f'{self.path}.{modport}.{signal}'

    def to_dict(self) -> Dict[str, Any]:
        return {
            'path': self.path,
            'type': self.type_name,
            'signals': list(self.signals),
            'modports': {name: mp.to_dict() for name, mp in self.modports.items()},
        }


@dataclass
class InterfaceBinding:
    """一个模块实例通过 InterfacePort 绑定到某个 modport。"""

    instance: str
    port: str
    interface: str
    interface_type: str
    modport: str
    ports: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'instance': self.instance,
            'port': self.port,
            'interface': self.interface,
            'interface_type': self.interface_type,
            'modport': self.modport,
            'ports': dict(self.ports),
        }


@dataclass
class InterfaceModel:
    """接口实例 + 绑定关系的可查询集合。"""

    interfaces: Dict[str, InterfaceInfo] = field(default_factory=dict)
    bindings: List[InterfaceBinding] = field(default_factory=list)
    unresolved_bindings: List[Dict[str, str]] = field(default_factory=list)

    def canonical_signal(self, path: str) -> str:
        """把 ``<iface>.<modport>.<signal>`` 映射到 ``<iface>.<signal>``。

        只识别模型中已登记的 interface / modport / 信号，不凭路径形状猜测。
        非接口视图路径原样返回。
        """
        if not path:
            return path
        parts = path.split('.')
        if len(parts) < 3:
            return path
        for split in range(1, len(parts) - 1):
            iface = '.'.join(parts[:split + 1])
            info = self.interfaces.get(iface)
            if not info:
                continue
            rest = parts[split + 1:]
            modport = rest[0]
            signal = '.'.join(rest[1:])
            if modport in info.modports and signal in info.signals:
                return info.signal_path(signal)
        return path

    def is_interface_cross_module(self, src: str, dst: str) -> bool:
        """两端是同一 interface 的不同 modport 视图时视为跨模块。"""
        for info in self.interfaces.values():
            views = {
                info.view_path(mp, sig): mp
                for mp in info.modports for sig in info.signals
            }
            if src in views and dst in views:
                return views[src] != views[dst]
        return False

    def bindings_for_interface(self, interface: str) -> List[InterfaceBinding]:
        return [b for b in self.bindings if b.interface == interface]

    def to_dict(self) -> Dict[str, Any]:
        return {
            'interfaces': {k: v.to_dict() for k, v in sorted(self.interfaces.items())},
            'bindings': [b.to_dict() for b in self.bindings],
            'unresolved_bindings': [dict(u) for u in self.unresolved_bindings],
        }


def _definition_table(ast_data: dict) -> Dict[str, Dict[str, Any]]:
    """addr -> definition node（兼容 full / scope 两种 AST 形状）。"""
    table: Dict[str, Dict[str, Any]] = {}

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            if node.get('kind') == 'Definition':
                key = _first_token(node.get('addr'))
                if key:
                    table[key] = node
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(ast_data.get('definitions', []))
    visit(ast_data.get('design', ast_data))
    return table


def _modports_from_members(members: List[Dict[str, Any]]) -> Dict[str, ModportInfo]:
    result: Dict[str, ModportInfo] = {}
    for member in members or []:
        if not isinstance(member, dict) or member.get('kind') != 'Modport':
            continue
        name = member.get('name', '')
        if not name:
            continue
        ports: Dict[str, str] = {}
        for port in member.get('members', []) or []:
            if isinstance(port, dict) and port.get('kind') == 'ModportPort':
                sig = port.get('name', '')
                if sig:
                    ports[sig] = port.get('direction', '')
        result[name] = ModportInfo(name=name, ports=ports)
    return result


def extract_interface_model(ast_data: dict) -> InterfaceModel:
    """从 slang AST JSON 提取 interface 实例与 modport 绑定（纯函数）。"""
    model = InterfaceModel()
    if not isinstance(ast_data, dict):
        return model

    definitions = _definition_table(ast_data)
    addr_to_path: Dict[str, str] = {}
    bodies: Dict[str, Dict[str, Any]] = {}
    instance_nodes: List[tuple] = []  # (path, node)

    # 第一遍：建立 addr -> 层级路径，收集 InstanceBody。
    def collect(node: Any, parent: str) -> None:
        if isinstance(node, dict):
            if node.get('kind') == 'Instance':
                name = node.get('name', '')
                path = f'{parent}.{name}' if parent else name
                addr = _first_token(node.get('addr'))
                if addr:
                    addr_to_path[addr] = path
                # slang AST: Instance.body 是 InstanceBody，其 members 才是子实例；
                # 部分历史/手工 payload 把 body 直接塞进 members，两种都兼容。
                body = node.get('body')
                if not isinstance(body, dict):
                    body = next(
                        (m for m in node.get('members', []) or []
                         if isinstance(m, dict) and m.get('kind') == 'InstanceBody'),
                        None,
                    )
                if body is not None:
                    bodies[path] = body
                    collect(body, path)
                instance_nodes.append((path, node))
                for member in node.get('members', []) or []:
                    collect(member, path)
            else:
                for value in node.values():
                    collect(value, parent)
        elif isinstance(node, list):
            for item in node:
                collect(item, parent)

    collect(ast_data.get('design', ast_data), '')

    # 第二遍：登记 interface 实例与绑定。
    for path, body in bodies.items():
        def_ref = _first_token(body.get('definition'))
        definition = definitions.get(def_ref, {})
        if definition.get('definitionKind') != 'Interface':
            continue
        members = body.get('members', []) or []
        signals = [
            m.get('name', '') for m in members
            if isinstance(m, dict) and m.get('kind') == 'Variable' and m.get('name')
        ]
        model.interfaces[path] = InterfaceInfo(
            path=path,
            type_name=definition.get('name', _ref_name(body.get('definition'))),
            signals=signals,
            modports=_modports_from_members(members),
        )

    for path, node in instance_nodes:
        for connection in node.get('connections', []) or []:
            if not isinstance(connection, dict):
                continue
            port = connection.get('port') or {}
            if not isinstance(port, dict) or port.get('kind') != 'InterfacePort':
                continue
            iface_addr = _first_token(connection.get('ifaceInstance'))
            iface_path = addr_to_path.get(iface_addr, '')
            modport = _ref_name(connection.get('modport')) or port.get('modport', '')
            if not iface_path or iface_path not in model.interfaces:
                model.unresolved_bindings.append({
                    'instance': path,
                    'port': port.get('name', ''),
                    'interface_type': port.get('interfaceDef', ''),
                    'modport': modport,
                })
                continue
            info = model.interfaces[iface_path]
            mp_ports = info.modports.get(modport, ModportInfo(modport)).ports
            model.bindings.append(InterfaceBinding(
                instance=path,
                port=port.get('name', ''),
                interface=iface_path,
                interface_type=info.type_name,
                modport=modport,
                ports=dict(mp_ports),
            ))

    return model
