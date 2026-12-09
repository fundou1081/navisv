"""A1.3 回归：不得产出 rc=0 的假成功 envelope。

两条防线：
1. make_envelope(result=None) 必须 ok=False（单元级，无需 slang）。
2. main() 对已注册但无分发分支的命令必须返回非 0（模拟注册表 drift）。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from navisv.contracts import make_envelope, exit_code_for


def test_envelope_none_result_is_failure():
    env = make_envelope('demo')
    assert env['result'] is None
    assert env['ok'] is False
    assert exit_code_for(env) == 1


def test_envelope_empty_list_still_success():
    """防止 A1.3 的修正误伤合法空结果（list/dict 不是 None）。"""
    assert make_envelope('demo', [])['ok'] is True
    assert make_envelope('demo', {})['ok'] is True


def test_envelope_explicit_ok_not_overridden():
    assert make_envelope('demo', {'success': True})['ok'] is True
    assert make_envelope('demo', {'success': False})['ok'] is False


def test_unhandled_registered_command_fails(monkeypatch, capsys):
    """模拟 argv 给出一个已登记 tier 但无分发分支的命令。"""
    import cli as cli_module

    # argparse 只接受已注册命令；用 capabilities 的合法命令进入 main，
    # 再在分发点把 command 改成幻影命令，模拟注册表 drift。
    monkeypatch.setattr(cli_module, 'tier_for', lambda name: 'core')
    monkeypatch.setattr(sys, 'argv', ['navisv', '--json', 'capabilities'])

    real_parse = cli_module.argparse.ArgumentParser.parse_args

    def drifted_parse(self, *args, **kwargs):
        parsed = real_parse(self, *args, **kwargs)
        parsed.command = 'ghost-command'
        return parsed

    monkeypatch.setattr(cli_module.argparse.ArgumentParser, 'parse_args', drifted_parse)

    rc = cli_module.main()
    assert rc == 1
    out = capsys.readouterr().out
    env = json.loads(out)
    assert env['ok'] is False
    assert env['errors'][0]['error_code'] == 'E_INVALID_REQUEST'
