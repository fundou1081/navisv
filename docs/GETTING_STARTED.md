# 从零上手 navisv（2026-12-07 实跑验证）

> 本文按「第一次拿到仓库的用户」视角，逐步走到第一条真实分析命令。
> 所有步骤都在一份**全新 clone** 中执行过；预期输出与退出码来自实跑，不是推测。
> 若只想看结论，跳到 [§9 实跑记录](#9-本次实跑记录) 与 [§8 排错表](#8-失败排错表)。

## 0. 先弄清三件事

| 事项 | 结论 |
|------|------|
| 本项目需要 `pip install` 吗 | **不需要**。仓库是源码形态，没有 `setup.py` / `pyproject.toml`；直接用 `cli.py` 或仓库自带的 `bin/navisv` |
| `navisv` 命令从哪来 | 仓库自带 `bin/navisv`（Python wrapper）。`source .navisv_env` 会把 `bin/` 加进 PATH |
| Python 依赖 | 只有 `networkx`（见 `requirements.txt`）。slang / slang-netlist 是外部 C++ 二进制，需单独编译 |

三种调用方式**完全等价**（实测输出一致）：

```bash
./bin/navisv --json capabilities          # 仓库内，最省事
python3 cli.py --json capabilities        # 不依赖 PATH
navisv --json capabilities               # source .navisv_env 之后
```

---

## 1. 获取代码 + 安装 Python 依赖

```bash
git clone https://github.com/fundou1081/navisv.git
cd navisv
python3 -m pip install -r requirements.txt
python3 -c "import networkx; print(networkx.__version__)"
```

**必须用 `python3 -m pip`**，不要写裸 `pip`：两者指向不同解释器时，装完仍会报
`ModuleNotFoundError: No module named 'networkx'`。`bin/navisv` 的 shebang 是
`#!/usr/bin/env python3`，遇到缺依赖时会打印当前解释器路径和修复命令。

> 实测环境：Python 3.9.6 + networkx 3.2.1、3.11.4 + 3.6.1 均能跑；
> 3.13.12 用 `pip install --target` 装依赖后也能跑。README 的「Python 3.9+」成立。

此时**无需工具链**就能执行的命令：`capabilities`、`--json tools`（会如实报告缺失）、
`cache info`。例如：

```bash
python3 cli.py --json capabilities        # rc=0, ok=true, op=capabilities
```

## 2. 准备 slang / slang-netlist 二进制

**方式 A：一键编译（首次推荐）**

```bash
./scripts/install_dependencies.sh        # Release 构建，自动并行，跨平台
```

脚本会编译两个二进制、生成 `.navisv_env`，并提示下一步。常用选项：
`--prefix DIR`（把二进制安装到指定目录）、`--skip-slang` / `--skip-netlist`
（已有编译产物时跳过）、`--clean`、`--netlist-repo URL`、`--help`。

**方式 B：已有二进制，手动指定**

```bash
export NAVISV_SLANG_BIN=/path/to/slang
export NAVISV_NETLIST_BIN=/path/to/slang-netlist
```

默认值是 `~/my_dv_proj/slang/slang` 与
`~/my_dv_proj/slang-netlist/build/tools/driver/slang-netlist`；路径不对时
`--json tools` 会给出 `slang not found: <实际路径>`。

> 只有「建图」类命令（`registers` / `trace` / `risk` / `timing` / `coverage` …）需要这两个二进制；
> `capabilities`、`check`（只需 slang）、`cache` 不需要完整工具链。

## 3. 让 `navisv` 命令可用

```bash
source .navisv_env
command -v navisv          # 应输出 <仓库>/bin/navisv
```

`.navisv_env` 由安装脚本生成，内容形如：

```bash
export NAVISV_SLANG_BIN=".../slang"
export NAVISV_NETLIST_BIN=".../slang-netlist"
export NAVISV_HOME="<仓库绝对路径>"
export PATH="<仓库绝对路径>/bin:$PATH"
```

使用 `--prefix DIR` 时，环境变量指向**安装目录**里的二进制（不是源码编译目录），
因此之后执行 `--clean` 或删掉源码目录也不会失效。

> 不 `source` 也能用：`./bin/navisv ...` 或 `python3 cli.py ...`。
> README 中的 `navisv <命令>` 示例都需要 PATH 里有这个入口。

## 4. 安装后的第一个检查

```bash
navisv --json tools
```

预期（工具链就绪）：`rc=0`、`ok=true`、`result.available=true`，且 `slang_bin` /
`netlist_bin` 是实际生效路径。未装工具链时是 `rc=1`、`ok=false`，
`errors` 列出缺失项——这是**契约内的失败语义**，不是崩溃。

## 5. 第一次真实分析（用仓库自带 RTL）

仓库自带可编译的最小设计 `examples/e2e_rtl_to_coverage.sv`，无需自己准备 `design.sv`：

```bash
SV=examples/e2e_rtl_to_coverage.sv

navisv --json check "$SV"                 # 语法检查: ok=true, error_count=0
navisv --json registers "$SV"             # 2 个寄存器
navisv --json info "$SV" e2e_coverage_demo.data_in
navisv --json trace "$SV" e2e_coverage_demo.data_in e2e_coverage_demo.data_out
navisv --json cg-list "$SV"               # covergroup / coverpoint / bins
navisv --json constraints "$SV"           # 随机约束
navisv --json coverage "$SV" e2e_coverage_demo.data_in
navisv --json risk "$SV"                  # 风险分析（含 degraded / coverage 口径）
```

`--json` 的 stdout **永远是同一个 envelope**：

```json
{"schema_version":"1.0","ok":true,"op":"check","result":{...},
 "errors":[],"status":"ok","scope":{},"params":{}}
```

诊断日志（`[cache HIT]`、`[dry-run]`）走 stderr，不会污染 JSON。
`rc` 与 `ok` 严格一致（`ok=true → 0`，`ok=false → 1`）。

Python API 的等价例子：

```bash
python3 examples/e2e_rtl_to_coverage.py
```

## 6. 导出文件与只读安全

可视化命令已移除；当前 `-o` 真正写文件的能力仅 `ast` / `eco` 两个命令具备，
扩展名白名单为 `.json` / `.txt`。其他命令即使接受 `-o`，也只做前置路径校验、不落盘。

```bash
navisv ast "$SV" -o /tmp/ast.json --dry-run          # 预览，不写文件
navisv --json ast "$SV" -o /tmp/ast.json             # 真正写 AST JSON
```

`-o` 与 `--dry-run` 放在子命令前或后都支持。覆盖输入源文件、白名单外扩展名会在任何
编译/建图之前被拒绝（`rc=1`、`E_INVALID_REQUEST`）；目录路径在真正写入时才失败。

## 7. 换成自己的设计

```bash
navisv --json check -F core.f                        # filelist
navisv --json check --single-unit a_defs.svh b_top.sv   # 跨文件宏
navisv --json registers -I ./rtl core.f             # include 目录
navisv --json capabilities trace                    # 查询某能力是否支持
```

`--single-unit` 会同时作用于 slang 与 slang-netlist，并计入缓存 key。
缓存按**文件字节内容**计算（不是 mtime），位于 `~/.cache/navisv`，
可用 `navisv --json cache info` 查看。

## 8. 失败排错表

| 现象 | 原因 | 处理 |
|------|------|------|
| `ModuleNotFoundError: networkx` / `[navisv] 缺少依赖` | pip 与 python3 不是同一解释器 | `python3 -m pip install -r requirements.txt`，按提示里的解释器路径安装 |
| `navisv: command not found` | 未 `source .navisv_env` | `source .navisv_env`，或改用 `./bin/navisv` / `python3 cli.py` |
| `--json tools` → `ok=false`, `slang not found: ...` | 二进制未编译或路径不对 | 跑 `./scripts/install_dependencies.sh`，或设 `NAVISV_SLANG_BIN` |
| `--json check` → `E_HANDLER_FAILED` + `No such file or directory: '<slang路径>'` | 工具链缺失时直接跑了建图/检查命令 | 先按上一行修好工具链；`--json tools` 是安装后的第一道检查 |
| `E_INVALID_REQUEST` + 输出扩展名/覆盖提示 | 触发只读安全校验 | 换合法扩展名，或不要覆盖输入源文件 |
| `E_UNSUPPORTED_OP` | 查询了显式不支持的能力（如 `real-corpus-ibex`） | 见 `docs/KNOWN_LIMITATIONS.md`；这是能力边界而非 bug |
| `--json trace` → `status=unknown` | 依赖缺失导致无法判定 | 读 `degraded` / `degradation_reasons` / `mode` 字段，不要当成「未找到」 |

## 9. 本次实跑记录

- 基线：`fundou1081/navisv` `main` @ `c169eda`，在 `/tmp` 全新 `git clone` 的干净副本中执行。
- 依赖：`python3 -m pip install -r requirements.txt`（用 `--target` 隔离，未污染全局环境）。
- 安装脚本：以 `--skip-slang --skip-netlist --prefix <临时目录>` 验证产出；
  `.navisv_env` 中 `NAVISV_SLANG_BIN` / `NAVISV_NETLIST_BIN` 实测指向 `--prefix` 目录，
  `PATH` 指向仓库 `bin/`；`source` 后 `navisv --json tools` 返回 `available=true`、stderr 为空。
- 命令覆盖：`capabilities` / `tools` / `check` / `registers` / `info` / `trace` /
  `fanout` / `fanin-cone` / `risk` / `timing` / `cg-list` / `constraints` /
  `coverage` 共 13 类全部 `rc=0` 且输出合法 envelope；另
  `capabilities real-corpus-ibex` 按契约 `rc=1 / E_UNSUPPORTED_OP`。
  该记录是当时的实跑快照；当前命令面以 `navisv capabilities` 与 README 为准
  （V/C 裁剪后 `dot` / `mermaid` / `elk` / `cdc` 已移除）。
- 写操作：`-o ... --dry-run` `rc=0` 且 `[dry-run]` 在 stderr；
  `.exe` 扩展名与覆盖输入源文件均 `rc=1 / E_INVALID_REQUEST`（当前白名单 `.json/.txt`）。
- 失败语义：把 `NAVISV_SLANG_BIN` / `NAVISV_NETLIST_BIN` 指向不存在路径时，
  `--json check` 返回 `E_HANDLER_FAILED` envelope（非 traceback），`--json tools` 返回
  `ok=false / rc=1`。
- 从仓库外目录用绝对路径调用 `bin/navisv` 同样可用（wrapper 会自行修正 `sys.path`）。

## 10. 仍未验证 / 边界

- **真实语料**：Ibex / OpenTitan 语料不在发布物中，`real-corpus: unverified`。
  公共 CI runner 无 slang，`full-tests` job 按设计跳过并显式标注；
  见 `docs/CLAIMS.md` 与 `.github/workflows/contract-gate.yml`。
- **跨工具链确定性**：仅在本机 slang / slang-netlist 二进制上验证，其他版本未复测。
- 本文的 `--prefix` 验证使用了已有的二进制（跳过编译）；完整首次编译耗时取决于机器，
  未在本次实跑中计时。
