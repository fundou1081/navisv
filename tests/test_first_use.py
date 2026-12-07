"""首次使用流程的机械回归：命令入口、依赖声明、安装脚本契约、文档入口。"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WRAPPER = ROOT / 'bin' / 'navisv'


def _run(*args, cwd=None):
    # 用当前 pytest 的解释器执行 wrapper，避免依赖 PATH 上 python3 的环境差异
    return subprocess.run(
        [sys.executable, str(WRAPPER), *args],
        capture_output=True, text=True, timeout=120, cwd=cwd or ROOT,
    )


class TestCommandEntryPoint:
    def test_wrapper_is_executable(self):
        assert WRAPPER.is_file()
        assert os.access(WRAPPER, os.X_OK)
        assert WRAPPER.read_text(encoding='utf-8').startswith(
            '#!/usr/bin/env python3'
        )

    def test_wrapper_emits_envelope(self):
        proc = _run('--json', 'capabilities')
        assert proc.returncode == 0, proc.stderr
        payload = json.loads(proc.stdout)
        assert payload['schema_version'] == '1.0'
        assert payload['ok'] is True
        assert payload['op'] == 'capabilities'

    def test_wrapper_works_from_any_cwd(self, tmp_path):
        proc = _run('--json', 'capabilities', cwd=tmp_path)
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout)['ok'] is True

    def test_dependency_error_hint_is_present(self):
        source = WRAPPER.read_text(encoding='utf-8')
        assert 'ModuleNotFoundError' in source
        assert 'pip install -r requirements.txt' in source


class TestInstallContract:
    def test_requirements_declares_networkx(self):
        req = (ROOT / 'requirements.txt').read_text(encoding='utf-8')
        assert 'networkx' in req

    def test_env_file_writes_absolute_paths_and_prefix_binaries(self):
        script = (ROOT / 'scripts' / 'install_dependencies.sh').read_text(
            encoding='utf-8'
        )
        assert 'REPO_ROOT=' in script
        assert r'export PATH="$REPO_ROOT/bin:\$PATH"' in script
        assert 'SLANG_BIN="$PREFIX_DIR/slang${EXE_EXT}"' in script
        assert 'NETLIST_BIN="$PREFIX_DIR/slang-netlist${EXE_EXT}"' in script
        # heredoc 里的反引号会被 shell 当命令替换执行（实跑踩过，注释必须去掉）
        assert '即可直接使用 navisv 命令' in script
        assert '`navisv' not in script

    def test_readme_points_to_verified_getting_started(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        assert 'docs/GETTING_STARTED.md' in readme
        assert (ROOT / 'docs' / 'GETTING_STARTED.md').is_file()
