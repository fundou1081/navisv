"""C8: 命令分层注册表的单一读取/校验入口。

注册表文件：docs/command_tiers.json
- 每层语义见文件里的 tier_definitions；
- 命令集合必须与 docs/command_surface_baseline.json 完全一致；
- exp 层命令默认禁用，需显式 --allow-experimental；
- out 层预留给有对外副作用的命令，新增前需独立审查存档。
"""

import json
from pathlib import Path
from typing import Any, Dict, List

TIERS = frozenset({'core', 'view', 'exp', 'dev', 'out'})
TIER_FILE = Path(__file__).resolve().parent.parent / 'docs' / 'command_tiers.json'


def load_tiers(path=None) -> Dict[str, Any]:
    with open(path or TIER_FILE, encoding='utf-8') as f:
        return json.load(f)


def validate_tiers(commands: List[str], registry: Dict[str, Any]) -> List[str]:
    """返回违规说明列表；空列表表示注册表有效。"""
    errors = []
    if registry.get('schema_version') != '1.0':
        errors.append('command_tiers schema_version drift; bump explicitly')
    mapping = registry.get('commands')
    if not isinstance(mapping, dict):
        return errors + ['command_tiers.commands must be an object']

    declared = set(mapping)
    expected = set(commands)
    missing = sorted(expected - declared)
    extra = sorted(declared - expected)
    if missing:
        errors.append(f'commands missing a tier: {missing}')
    if extra:
        errors.append(f'tier registry lists unknown commands: {extra}')

    defined = set(registry.get('tier_definitions') or {})
    if defined != TIERS:
        errors.append(
            f'tier definitions must be exactly {sorted(TIERS)}, got {sorted(defined)}'
        )
    for command, tier in sorted(mapping.items()):
        if tier not in TIERS:
            errors.append(f'{command}: unknown tier {tier!r}')
    return errors


def tier_for(command: str, registry: Dict[str, Any] = None):
    registry = registry if registry is not None else load_tiers()
    return (registry.get('commands') or {}).get(command)
