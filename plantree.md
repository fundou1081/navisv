# plantree — gpgpum 真实语料问题修复计划树

> 来源：`docs/REAL_CORPUS_GPGPUM_2026-12-07.md`（2026-12-07 实测）。
> 本树同时承担**计划**与**进度追踪**：每推进一个节点就更新状态、验收命令与证据。
> 状态：`[ ]` 未开始 · `[~]` 进行中 · `[x]` 已完成并通过验收 · `[!]` 阻塞。
> 约定：所有节点只做本地修改与验证，**不自动 commit / push**。

- [x] **R0 基线与证据固化**（前置，已完成）
  - [x] R0.1 语料：gpgpum `ca3817b`，40 个编译单元经 slang 完整 elaborate 0 error
  - [x] R0.2 15 条命令矩阵：12 条合法 envelope；3 条失败；多数命令 82–108s
  - [x] R0.3 证据/根因/建议：`docs/REAL_CORPUS_GPGPUM_2026-12-07.md`
  - [x] R0.4 可重复检查：`scripts/check_real_corpus.py`
  - 验收：当时 818 passed；`git diff --check` 干净

- [x] **R1 P1-3 跨模块同名信号误归属**（准确性）
  - [x] R1.1 审阅 `_extract_expr_path()` 与 target_path 构建的所有后缀 fallback
  - [x] R1.2 改为当前实例作用域优先；多候选按作用域段打分消歧，仍不唯一返回空串（unknown）
  - [x] R1.3 新增回归 `tests/test_real_corpus_regression.py`（4 项，含两子模块同名 `clk`/`q`）
  - [x] R1.4 gpgpum 复验：`gpu_cache_tag.u_sram.rdata.clock = gpu_cache_tag.u_sram.clk`（原为 `gpu_cache_data.clk`）；
    `gpu_top.g_core[0].g_l1i.u_l1i.fill_beat_q` 恢复且时钟归属正确；寄存器 212 → 284 条（去误归属、补漏报）
  - 证据：`tests/test_real_corpus_regression.py` 4 passed；`/tmp/navisv_gpgpu_regs_v4.json`；全量套件无回归
  - 补充：generate 下标差异（AST `g_core` vs 网表 `g_core[0]`）通过归一化路径索引解决，见 `_norm_path()` / `_get_normalized_index()`

- [x] **R2 P1-1 `cdc` / `clock-stats` 契约崩溃**
  - [x] R2.1 两个入口改用 `build_design_driver()` 与 `_resolve_design_input()`，支持 filelist / single_unit / include
  - [x] R2.2 JSON 走 `format_cli_json()`，异常走 `report_failure()`；不再裸 traceback、stdout 不再为空
  - [x] R2.3 新增 `tests/test_contract_cdc_clock.py`（4 项：filelist/file 两种输入 × 两条命令）
  - 证据：4 passed；gpgpum 40 文件上两条命令 rc=0 且 envelope 合法（真实语料全量检查）

- [x] **R3 P1-2 `ast` 缓存命中后丢失 AST 文件**
  - [x] R3.1 `run_ast()` 改从 `dd.output_dir` 读取 ast.json（命中缓存时 driver 已改指向缓存目录）
  - [x] R3.2 补齐 `-o` 落地（含路径防覆盖/dry-run），`finally` 只删本命令临时目录
  - [x] R3.3 新增 `tests/test_ast_cache.py`（2 项：两次调用第二次 HIT 成功、`-o` 内容一致）
  - 证据：2 passed；gpgpum `--all` 中 ast rc=0 / 4.58s

- [x] **R4 P2-1 缓存命中口径与耗时**（并修复新发现的 filelist 串设计问题）
  - [x] R4.1 缓存命中真正恢复已构建的 `DesignGraph`（新增 `design_graph.pkl`），跳过昂贵的 `_add_edges`；
    轻量分析器（constraint/covergroup/SVA/callgraph/UVM）仍重建，避免对象缺失
  - [x] R4.2 `[cache HIT]` 日志改为如实描述「直接加载 DesignGraph（跳过 slang/netlist/图构建）」；
    恢复失败分支明确写「重建图」
  - [x] R4.3 新增 `tests/test_cache_filelist_key.py`（2 项：命中恢复图、日志与实际路径一致）
  - [x] R4.4 **新发现并修复**：filelist 模式 `files=[]` 导致所有设计共享同一缓存 key（实测小设计命中 gpgpum 的
    284 条寄存器）。缓存 key 现纳入 filelist 文本 + 其中源文件字节，版本前缀升 `navisv-cache-v3:`
  - 证据：2 passed；A/B 两个 filelist 的 key 分别为 `c9e12dd9…` / `8879afac…`，结果互不串；
    gpgpum 全量检查中 `cdc` 从 148s（首次构建）降到 2.25s（命中恢复）

- [x] **R5 P2-2 `check` lint-only 边界未声明**
  - [x] R5.1 envelope 新增 `scope.check_mode='lint-only'`、`scope.elaborated=false`，`result` 同步 `mode`/`elaborated`
  - [x] R5.2 文本输出也明确提示未做 elaborate；新增 `tests/test_check_mode.py`（1 项）
  - 证据：1 passed；真实语料检查 P2-2 探针消失

- [x] **R6 P2-3 location 路径基准不稳定**
  - [x] R6.1 AST 条件 location 在生成时转绝对路径；netlist fan-in/out 的 `file:line:col` 在
    `DesignGraph._parse_fan_item()` 中把存在的文件转为 realpath
  - [x] R6.2 新增 `tests/test_location_stability.py`（1 项：从仓库根与临时目录调用同一设计，location 一致且绝对）
  - 证据：1 passed

- [x] **R7 最终验收与状态同步**
  - [x] R7.1 全量 **832 passed**；`check_all.py` / `check_completion.py` rc=0；`git diff --check` 干净
  - [x] R7.2 `python3 scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed` rc=0：
    7 条命令 envelope 合法、已知问题 0、新增违规 0（`trace` 业务结论为 `uncertain`，不编造路径，契约合法）
  - [x] R7.3 同步 README / CLAIMS / KNOWN_LIMITATIONS / COMPLETION_RECORD / 真实语料报告
  - [x] R7.4 交还用户决定是否 commit / push（本轮不自动发布）
  - 证据：见上述命令输出与 `docs/REAL_CORPUS_GPGPUM_2026-12-07.md` 修复状态章节

## 更新日志

- 2026-12-07 22:43：建树。R0 完成，R1–R7 待开始。
- 2026-12-07 23:0x：R1–R6 全部修复并各自回归；R4 期间发现并修复 filelist 缓存串设计。
- 2026-12-07 23:1x：R7 验收通过（832 passed、真实语料 `--expect-fixed` rc=0），状态同步完成。
