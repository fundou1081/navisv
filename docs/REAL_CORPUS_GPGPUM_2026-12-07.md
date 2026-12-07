# 真实语料复测：gpgpum（2026-12-07）

把第三方真实设计接进 navisv，验证 C0–C8 契约在合成 fixture 之外是否仍成立，并记录
**实际使用中的不准确项**。本文件只记录证据与修复建议，不代表问题已修复。

## 1. 语料与环境

- 仓库：<https://github.com/ai4chipc/gpgpum>，commit `ca3817b4f19e8cadedbf68ccb3e6bb8fd2bf4285`（浅克隆到工作区 `../gpgpum`）。
- 规模：`gpgpu-p4` + `independent-gpgpu` 共 102 个 `.sv/.v` / 21,501 行；本次只取 `gpgpu-p4/rtl/**/*.sv`（39 个）+ 由 `scripts/gen_config.py minimal` 生成的 `gpu_config_pkg.sv`，合计 40 个编译单元。
- 工具链：Python 3.11.4 / networkx 3.6.1；slang 11.0.0；slang-netlist 10.0.298（`NAVISV_SLANG_BIN` / `NAVISV_NETLIST_BIN` 显式指定）。
- 编译基线（原生 slang，完整 elaborate，非 lint）：

```bash
cd gpgpu-p4
python3 scripts/gen_config.py minimal --outdir /tmp/gpgpu-nav-check
{ echo /tmp/gpgpu-nav-check/minimal/rtl/gpu_config_pkg.sv; find "$PWD/rtl" -name '*.sv' | sort; } > /tmp/gpgpu-nav-check/minimal.f
slang --std 1800-2017 --single-unit -F /tmp/gpgpu-nav-check/minimal.f --top gpu_top
# Build succeeded: 0 errors, 0 warnings
```

这是可复现的**真编译通过**语料，不是靠 `--ignore-unknown-modules` 或 lint-only 放行的语料。

## 2. 命令矩阵（15 条，`--json`，40 文件 filelist）

记录见 `/tmp/navisv_gpgpu_matrix.json`（本机临时文件）。

| 命令 | rc | envelope | 结果 | 备注 |
|------|----|----------|------|------|
| `check` | 0 | `ok=true/status=ok` | success=true, 0 errors | 与 slang 原生编译一致，但只做 lint（见 P2-2） |
| `registers` | 0 | `ok=true/status=ok` | 212 条 | 疑似时钟域误归属（P1-3） |
| `info` | 0 | `ok=true/status=ok` | drivers/loads 非空 | location 出现 `gpgpum/...` / `../gpgpum/...` 前缀（P2-3） |
| `trace dcr_data→busy` | 0 | `ok=true/status=found` | 10 跳，`mode=structural` | 路径中出现 `gpu_cache_data.rst_n` 条件（P1-3） |
| `fanin-cone` / `fanout` / `risk` / `constraints` / `cg-list` / `timing` / `dot` | 0 | envelope 合法 | 有结果 | 路径/结论的语义准确性未逐条穷举 |
| `cdc` | **1** | **无 JSON** | stdout 空、stderr 裸 traceback | P1-1 |
| `clock-stats` | **1** | **无 JSON** | stdout 空、stderr 裸 traceback | P1-1 |
| `ast` | **1** | `ok=false/status=error` | `E_HANDLER_FAILED` | P1-2 |

除 `check` 与崩溃命令外，每条命令耗时 **82–108 秒**，且 stderr 打印 `[cache HIT]`（见 P2-1）。

## 3. 问题清单

### P1-1 `cdc` / `clock-stats` 在 `--filelist` 下裸 traceback，破坏输出契约

复现（两条命令同样）：

```bash
navisv --json cdc -F /tmp/gpgpu-nav-check/minimal.f --single-unit
# rc=1, stdout 为空, stderr: 错误: 'list' object has no attribute 'encode'
```

根因：`navisv/graph/cdc_analyzer.py:221` 与 `navisv/graph/clock_stats.py:88` 仍用
`DesignDriver([args.file], ...)` 直接构造；filelist 模式下 `args.file` 可能是列表或
`-F` 参数序列，于是 `files=[list]`，在
`navisv/drivers/cache_manager.py:118::_hash_path_content()` 执行 `path.encode()` 时抛
`AttributeError`。这两个入口没有走 `cli.py:build_design_driver()` 的统一参数透传。

影响：违反 C0/C1/C8 的「`--json` stdout 必为 envelope、rc 与 ok 一致」；真实设计里
最容易用到的 CDC 分析直接不可用。

建议：把这两个入口改为从 `args` 解析 `(files, filelist)` 并调用 `build_design_driver()`；
异常路径统一进 `report_failure()`，禁止裸 traceback 成为 CLI 输出。

### P1-2 `ast --json` 在缓存命中后找不到 AST 文件

复现：`navisv --json ast -F <filelist> --single-unit -o /tmp/ast.json` →
`E_HANDLER_FAILED: [Errno 2] No such file or directory: '/var/folders/.../navisv_cli_*/ast.json'`。

根因：`cli.py:run_ast()` 用 `tempfile.mkdtemp()` 建输出目录，`build_design_driver()` 默认
开缓存；命中后 `design_driver._load_from_cache()` 把 `self.output_dir` 改成缓存目录
（`design_driver.py:184`），但 `run_ast()` 仍去原 `output_dir` 读 `ast.json`，并在 `finally`
里删掉原目录。

建议：`run_ast()` 改为读 `dd.ast_json_path`（或缓存条目的 ast 路径）；若输出需落到用户
`-o` 指定位置，则从缓存复制；缓存目录不能被 `finally` 清理。

### P1-3 跨模块同名信号解析错误：时钟域误归属 + 寄存器漏报

最小复现（`tests/` 可直接吸收为回归 fixture，两个子模块都有同名 `clk`/`rst_n`/`q`）：

```systemverilog
module sub_a (input logic clk, rst_n, d, output logic q);
  always_ff @(posedge clk or negedge rst_n) if (!rst_n) q <= 1'b0; else q <= d;
endmodule
module sub_b (input logic clk, rst_n, d, output logic q);
  always_ff @(posedge clk or negedge rst_n) if (!rst_n) q <= 1'b1; else q <= d;
endmodule
module top(input logic clk_a, rst_a, da, output logic qa,
           input logic clk_b, rst_b, db, output logic qb);
  sub_a u_a (.clk(clk_a), .rst_n(rst_a), .d(da), .q(qa));
  sub_b u_b (.clk(clk_b), .rst_n(rst_b), .d(db), .q(qb));
endmodule
```

实测 `navisv --json registers top.sv` 只返回一条：`{"signal": "top.u_b.q", "clock": "top.u_a.clk", "reset": "async"}`。
正确结果应含 `top.u_a.q` / `top.u_b.q` 两条，时钟分别为 `top.u_a.clk` / `top.u_b.clk`。

在 gpgpum 上同样可见：`gpu_cache_tag.u_sram.rdata` 的时钟被报成 `gpu_cache_data.clk`，
而该实例实际连接的是 `gpu_cache_tag.clk`；`trace` 路径里 `gpu_cta_dispatch` 的条件被标成
`gpu_cache_data.rst_n`；`trace` 的 `summary.clocks` 只剩一个时钟域，使 `cross_clock=false`
不可信。

根因：`navisv/graph/ast_analyzer.py::_extract_expr_path()` 的 fallback 遍历全部
`_node_attrs` 取 `endswith(f'.{name}')` 的第一个节点（约 773–776 行），没有优先用
`_current_module_path` 做作用域限定；同名局部信号因此串到别的模块。相关 target 路径
构建也有同类 fallback。

影响：信号信息、寄存器清单、路径条件、CDC 与跨时钟域结论都会失真；这是**准确性**问题，
不是纯性能问题。

建议：优先按 `_current_module_path` / 实例前缀精确匹配，只有唯一候选时才允许后缀 fallback；
多候选时返回 `unknown` 并按 C2/C5 口径标注歧义，不得静默取第一个。回归用上面的两模块 fixture。

### P2-1 缓存命中仍重建整图，且日志宣称与行为不符

`cProfile` 结果（一次 `info`，cache HIT）：总 236.9s，其中
`design_driver.py:169:_load_from_cache → _build_graph → graph_builder.py:864:_add_edges`
占 **221.6s**。但 `design_driver.py:205` 打印的是「直接加载 DesignGraph（跳过 slang+解析+图构建）」。

命中分支只 pickle 恢复了 driver 对象，随后仍执行 `_parse_jsons()` + `_build_graph()`；
缓存里的 `graph_data` 字段没有用于恢复图对象。日志口径是当前实现的错误描述。

建议：要么真正反序列化 `graph_data` 恢复 DesignGraph（注意 pickle 的版本/安全边界），
要么把日志改成「跳过 slang/netlist，重建图」，并把路径耗时改成可观测指标。
在修复前，不要对外宣称「缓存命中后免于图构建」。

### P2-2 `check` 只做 lint，无法暴露 elaborate 错误

单文件 `gpu_top.sv` 缺少 `gpu_config_pkg` 与子模块时：
- `navisv --json check gpu_top.sv` → `ok=true / success=true / error_count=0`；
- 原生 `slang gpu_top.sv`（非 lint）→ 5 errors（unknown package ×2、unknown module ×3）。

`navisv/drivers/slang_driver.py:401` 固定加 `--lint-only`。lint 只查语法，不查包/模块的
闭合性。这不是实现错误，但 `check` 的 envelope 没有写明 `mode=lint-only` 与
「未做 elaborate」，用户容易把 ok 当成完整编译通过。

建议：在 `check` 的 `result` / `scope` 增加 `mode=lint-only` 与 `elaborated=false`；
如提供完整检查入口，用显式选项（如 `--full`）而不是悄悄切换。

### P2-3 源码位置路径不一致

`info --json` 给出的 location 形如 `gpgpum/gpgpu-p4/rtl/top/gpu_top.sv:37:41` 或
`../gpgpum/gpgpu-p4/rtl/top/gpu_top.sv:40:41`，取决于调用时的工作目录；而输入 filelist
里写的是绝对路径。跨目录调用时这些位置无法直接点击/定位。

建议：location 统一输出绝对路径或相对仓库根的稳定路径，并在 `scope` 说明基准目录。

## 4. 已验证成立的部分

- 40 文件真实设计在原生 slang 完整 elaborate 下 0 error，`navisv check` 与之一致。
- 12/15 条命令返回合法 envelope（字段齐全、`ok` 与 `rc` 一致）；`capabilities` 30 条命令面不变。
- `dot`、图导出、写操作的 `--dry-run` 在真实设计上未产生 traceback 或 stdout 污染。
- 失败语义在 `ast` 上成立（`ok=false` + `E_HANDLER_FAILED` + rc=1），说明 C1 的 envelope 结构本身可用。

## 5. 后续检查材料

`scripts/check_real_corpus.py` 把上述语料准备、命令矩阵与准确性/口径探针（P1-1、P1-2、
P1-3、P2-1、P2-2）固化为可重复检查：默认报告观察结果，`--expect-fixed` 时把已知
问题仍复现视为失败（供修复后验收）。
不修改第三方仓库，不把 8 MB 语料入库。

## 6. 修复状态（2026-12-07 plantree 轮）

上表为**发现时快照**（保留原文）；以下为修复后的现状。逐项进度见仓库根 `plantree.md`。

| ID | 修复 | 回归证据 |
|----|------|----------|
| P1-1 | `cdc` / `clock-stats` 改走 `build_design_driver()` + `_resolve_design_input()`，JSON 走 envelope、异常走 `report_failure()` | `tests/test_contract_cdc_clock.py` 4 passed；gpgpum 上两条命令 rc=0 |
| P1-2 | `run_ast()` 从 `dd.output_dir` 读 AST，补 `-o` 写文件与安全校验 | `tests/test_ast_cache.py` 2 passed；gpgpum `--all` 中 ast rc=0 |
| P1-3 | 作用域优先 + generate 下标归一化消歧；多候选不唯一返回 unknown | `tests/test_real_corpus_regression.py` 4 passed；gpgpum 寄存器 212→284，`gpu_cache_tag.u_sram.rdata` 时钟归属 `gpu_cache_tag.u_sram.clk` |
| P2-1 | 缓存命中恢复 `design_graph.pkl` 并跳过 `_add_edges`，日志改为如实描述 | `tests/test_cache_filelist_key.py` 2 passed；gpgpum `cdc` 首次 148s、命中 2.25s |
| P2-2 | `check` 的 envelope 明示 `scope.check_mode/elaborated` | `tests/test_check_mode.py` 1 passed |
| P2-3 | AST 条件与 netlist fan 路径统一 realpath | `tests/test_location_stability.py` 1 passed |

**修复过程中新发现**：filelist 模式下 `files=[]`，旧缓存 key 对所有设计相同——
实测用另一个小设计的 filelist 命中了 gpgpum 的 284 条寄存器，属于严重串设计。
缓存 key 现纳入 filelist 文本及其中源文件字节，版本前缀升 `navisv-cache-v3:`。

**最终验收**：832 passed；`check_all.py` / `check_completion.py` rc=0；
`python3 scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed` rc=0
（已知问题 0、新增违规 0）。`trace gpu_top.dcr_data→gpu_top.busy` 现返回
`status=uncertain / mode=none`（不再给出穿过错误作用域的伪路径），属于准确性提升；
小设计上的路径追踪仍正常 found。

> 状态：6 项问题 + 1 项新发现均已修复并回归；本轮**未 commit / 未 push**。
