# plantree — navisv 计划树与进度追踪

> 本树同时承担**计划**与**进度追踪**：每推进一个节点就更新状态、验收命令与证据。
> 状态：`[ ]` 未开始 · `[~]` 进行中 · `[x]` 已完成并通过验收 · `[!]` 阻塞。
> 约定（2026-12-10 用户确立）：改完即 **commit**；**push** 需用户单独授权。
>
> **结构**：第一部分「现状与待办」是唯一需要日常跟踪的主干；第二/三/四部分是已完成历史的
> 归档证据（保留行号、commit、测试数，供追溯，不再更新）。
> 最近一次整理：2026-12-11 10:0x——把散落在 P/X 树的待办合并到第一部分，历史压缩到后三部分。

---

# 第一部分：现状与待办（活跃主干）

## 1.1 当前基线（2026-12-11 10:0x）

| 项 | 值 |
|---|---|
| 全量测试 | **896 passed** |
| 门禁 | `check_all` / `check_completion` / `check_command_surface` / `check_graph_fingerprint` / gpgpum `check_real_corpus --expect-fixed` 全部 rc=0；`git diff --check` 干净 |
| 工作树 | 干净 |
| 本地 vs origin | 本地 `main` 领先 **4** 个提交未 push：`a485ed7`(P2-1) / `8d2d379`(范围标记) / `a04eadb`(P2-4) / `d4aaa73`(计划重整) |
| 测试环境 | 必须用 `/Users/fundou/miniconda3/bin/python3.11`（默认 python3 3.13 无 pytest） |

## 1.2 待办顺序（用户 2026-12-11 确认）

> 下一步 `P2-2` → 其后「时序相关内容」（范围待用户细化）→ 最后执行 V/C 范围裁剪。
> V/C 虽已决策，但排在功能项之后，执行前需用户再次确认时机。

- [ ] **P2-2 约束 → Covergroup 代码生成**（下一步）
  - 现状：只有文本建议，`conditions_to_coverage_suggestions()` 不存在。
  - 目标：新增该函数，输出**可直接粘贴的 covergroup 代码段**。
  - 验收口径待定：语法正确性如何验证（NEXT_PLAN 待讨论项 2）。
  - 落点：coverage / cvar / ccons 相关模块，不碰 V/C 树涉及的文件。

- [ ] **时序相关内容**（范围待用户细化）
  - 已知候选（来自 NEXT_PLAN）：长组合链层级量化、高扇出网络量化增强。
  - 约束：V/C 裁剪会动 `temporal` / `risk` 的输出路径与 `--format`，故范围须在命令面稳定后再定，
    否则可能在裁剪后返工。

- [ ] **V 树：可视化层彻底移除**（用户已决策，待执行；影响面最大）
  - 前置：建议与 C 树合并或先后连续执行，避免两次改命令面基线。
  - [ ] V1 CLI 表面：`cli.py` 的 `dot` / `mermaid` / `elk` 注册与 dispatch、handler；
    顶层 `--format` 的 `dot|mermaid|all` 取值、`_resolve_format` / `_write_multi_output`。
  - [ ] V2 专用模块：`graphviz_exporter.py` / `elk_exporter.py` / `elk_html_template.py` /
    `data/elk_viewer.js|css|elk.bundled.js` / `tools/elk_layout.py` / `tools/render_svg.py` /
    `tools/run_elk.js`；以及 `DesignGraph.export_to_dot/export_to_svg`、`risk_analyzer` 与
    `verify_mapper` 的 `export_*_dot/mermaid`、`call_graph`/`uvm_tb` 的 `to_dot/to_mermaid`。
  - [ ] V3 测试：专门可视化 411 项——`test_elk_viewer`(246) / `test_elk_exporter`(98) /
    `test_render_svg`(31) / `test_cli_elk`(14) / `test_p21_cross_module`(17) /
    `test_a4_dot_export`(5)；混合文件另有 `test_navisv` 3、`test_contract_c5` ~6、
    `test_contract_c4` 2、`test_contract_c6` 1、`test_contract_c8` 1、`test_output_contract` 4、
    `test_uvm_tb` 2 需逐项拆改。
  - [ ] V4 基线：`docs/command_surface_baseline.json` / `command_tiers.json`（30→N，
    view 层 `dot/elk/mermaid/risk`）、`check_command_surface.py`、`check_completion.py`、
    `test_capabilities.py`、`test_contract_c8.py`、README 测试台账。
  - [ ] V5 **复用耦合（最高风险）**：`graphviz_exporter.py` 同时被 `run_temporal` /
    `run_sva_align` / `run_verify_map` / `run_risk` 的输出路径调用，`--format dot|mermaid|all`
    是这四条**保留命令**的共用开关；`_get_cdc_edge_pairs/_get_cdc_node_set` 也被
    `run_temporal`/`run_risk` 直接 import。须逐条替换输出路径，不能整文件删除了事。
    `path_utils.is_cross_module` 是共享判定（非可视化专属），保留。
  - [ ] V6 文档：README §2.5 / 交互式可视化整节、`docs/ELKJS_PLAN.md` / `ELKJS_SPEC.md`
    两份整篇可视化文档，以及 STATUS_AUDIT / DEVELOPMENT_CHECKLIST / GETTING_STARTED 等引用。

- [ ] **C 树：CDC 移除**（用户已决策，待执行；与 V 树 V5 交叉）
  - 边界（2026-12-11 勘察）：**CDC 移除 ≠ 时序移除**。`clock-stats`、`contracts.py` 的
    `CLOCK_EDGE_KINDS/RESET_EDGE_KINDS/TIMING_EDGE_KINDS`、`timing`/`fanout`/`temporal`/
    `sva-align`、`path_tracer.cross_clock*`、真实语料的 `CLOCK_FIXTURE` 与 P1-3 探针均属时序，保留。
  - [ ] C1 `cdc` 命令：`cli.py` 注册 + dispatch + `cdc_analyzer.py`（302 行，纯 CDC）。
  - [ ] C2 `eco --mode cdc`：`eco_analyzer.py` 的 `CDCPath` / `CDCImpactReport` /
    `CDCDeltaAnalyzer` / `_cdc_delta_to_dict` / `_run_cdc_mode` / `_format_cdc_impact`；
    **impact 模式与 `test_eco_contract` 3 项保留**，不得整文件删除。
  - [ ] C3 `--cdc-highlight`：五处开关及高亮实现；与 V 树重叠部分在 V 阶段一起处理。
  - [ ] C4 测试/门禁：`test_contract_cdc_clock.py` 4 项用一条 parametrize 把 `cdc` 与
    `clock-stats` 绑定，须拆开保留 clock 的 2 项；`test_a4_report_split.py` 2 项锁定 timing
    Markdown 的 `## CDC Risks` 段；`test_a3_runtime.py`、`check_command_surface.py`、
    `check_real_corpus.py` 均硬编码 cdc，需改。
  - [ ] C5 耦合保留项：`report_formatters.py` 单文件同时生成 timing 报告主体与 CDC Risks 段
    （只删后者，sha256 基线需重锁）；`examples/04_fanout_analysis.py` 的 CDC 打印需改。

- [ ] **X 收尾：V/C 执行后统一同步**（随 V/C 完成，不单独排期）
  - 全量测试数从 896 下调并逐项核对；README / CLAIMS / KNOWN_LIMITATIONS / COMPLETION_RECORD /
    `test_f4_cleanup.py` / `test_contract_c8.py` 的文档断言统一更新；重跑四件套 + 命令面 +
    指纹 + gpgpum 真实语料（真实语料脚本的 `QUICK_COMMANDS` 须先适配）。

## 1.3 明确不做（评审结论 + 用户决策，防止回潮）

1. **不做 RTL diff（原 P3-1）**：用户 2026-12-11 决策，后续不排期。
2. **不做 CDC 安全级别评分**：CDC 整体移除，原待讨论项作废。
3. 不把 risk / coverage 结果整体持久化缓存：key 不含分析器版本与参数，陈旧契约结论比慢更糟。
4. 不先并行化 / 上原生扩展：先修邻接索引（已做），再评估原生方案。
5. 不把 6+ 套信号路径解析入口合并成单一 `resolve_path()`：返回契约不同，合并会抹平 ambiguous/unknown 语义。
6. 不做 `DesignGraph` 整体 mixin 大拆分：`__signal_conditions` 是 name-mangled 私有字段，
   移入 mixin 改变 mangling 前缀会失效；旧对象还被 pickle 缓存，收益不抵回归风险。

---

# 第二部分：已完成归档 — gpgpum 真实语料修复（2026-12-07，R 树）

> 来源：`docs/REAL_CORPUS_GPGPUM_2026-12-07.md`。已全部完成并推送（commit `95ff7c6`），仅作追溯。

- [x] **R0 基线与证据固化**：gpgpum `ca3817b` 40 个编译单元 0 error；15 条命令矩阵；
  证据报告 + `scripts/check_real_corpus.py`。验收 818 passed。
- [x] **R1 P1-3 跨模块同名信号误归属**：当前实例作用域优先 + 按作用域段打分消歧，仍不唯一返回空串
  （unknown）。`tests/test_real_corpus_regression.py` 4 项；寄存器 212 → 284 条。generate 下标差异通过
  `_norm_path()` / `_get_normalized_index()` 解决。
- [x] **R2 P1-1 `cdc`/`clock-stats` 契约崩溃**：两入口改用 `build_design_driver()` +
  `_resolve_design_input()`；JSON 走 envelope、异常走 `report_failure()`。`test_contract_cdc_clock.py` 4 项。
- [x] **R3 P1-2 `ast` 缓存命中丢 AST 文件**：从 `dd.output_dir` 读取；补 `-o` 落地。`test_ast_cache.py` 2 项。
- [x] **R4 P2-1 缓存命中口径与耗时**：新增 `design_graph.pkl` 恢复已构建图；日志如实描述；
  新发现并修复 filelist `files=[]` 共享缓存 key（版本前缀升 `navisv-cache-v3:`）。
  `test_cache_filelist_key.py` 2 项；gpgpum cdc 148s → 2.25s。
- [x] **R5 P2-2 `check` lint-only 边界未声明**：envelope 增 `scope.check_mode='lint-only'` /
  `elaborated=false`。`test_check_mode.py` 1 项。
- [x] **R6 P2-3 location 路径基准不稳定**：AST 条件 location 生成时转绝对路径，netlist fan-in/out
  用 realpath。`test_location_stability.py` 1 项。
- [x] **R7 最终验收与状态同步**：832 passed；四件套 rc=0；gpgpum `--expect-fixed` rc=0；
  提交并推送 `95ff7c6`（20 文件 / +1210 / -108），CI run `47852193972` success。

---

# 第三部分：已完成归档 — 架构优化（2026-12-08～12-10，A 树）

> 来源：`docs/ARCHITECTURE_REVIEW_2026-12-07.md`。A1–A4 均已 commit；A1–A4 于 2026-12-10 18:0x
> 随 `95ff7c6..e4b21f6` 推送上线。基线 832 → 869 passed。

- [x] **A0 决策与基线**：评审报告定稿；用户确认 A1→A2→A3→A4 顺序；基线 832 passed。
- [x] **A1 契约收口**（`41c1b69`，11 项新增，843 passed）：
  `eco` 接入 envelope / `-o` / `--dry-run`；`--json` 优先于 `--format`，拒绝裸 stdout；
  `main()` 加 `else` → `E_INVALID_REQUEST`，`result=None` 判失败；精确加 slang skip 守卫
  （无 slang 模拟 224 passed / 308 skipped / 0 失败）。
- [x] **A2 数据结构与热路径**（`73058b1`，6 项新增，849 passed）：
  `_add_edges` 建 `out_edges_by_id`；`_enrich_edges_with_conditions` 建 `by_dst`；
  `PathTracer` 改用 `in_edges()`；惰性复用单个 tracer；缓存命中跳过 JSON 重解析。
  实测 gpgpum 冷构建 78s → **7.25s**、命中 **0.95s**。
  **指纹口径补充**：slang-netlist 产物跨进程非确定（边数 38015/38020、hash 不同），
  故不以「跨进程指纹完全相同」为验收口径，见 `docs/KNOWN_LIMITATIONS.md` 第 25 条。
- [x] **A3 依赖反转治理**（`1cde49a`，6 项新增，855 passed）：
  新增 `navisv/runtime.py` 为 CLI 公共服务唯一实现，`cli.py` 再导出；graph 层去除 `from cli import`；
  三 handler 与 21 份建图模板统一 `design_session()`；四处时钟推断改用
  `CLOCK_EDGE_KINDS`/`RESET_EDGE_KINDS`/`TIMING_EDGE_KINDS`（未知 edge 仍按历史归入 clock）。
- [x] **A4 安全子集拆分**（`e4b21f6`，14 项新增，869 passed）：
  `report_formatters.format_timing_markdown` 纯函数化；`path_utils.SuffixIndex` + `score_by_scope`
  共享后缀索引；基础 DOT 迁入 `graphviz_exporter.export_basic_dot`（与 `export_dg_dot` 两种契约不合并）。
  整体 mixin 拆分因 name mangling + pickle 兼容暂缓。

---

# 第四部分：已完成归档 — 旧需求清单 P 树（2026-12-10～12-11）

> 来源：`docs/NEXT_PLAN.md`。P2-1 / P2-4 已完成并 commit；P2-2 移回第一部分待办。

- [x] **P2-1 跨模块路径虚线标注**（`a485ed7`，17 项新增，886 passed）：
  判定统一到 `navisv/path_utils.is_cross_module`；Mermaid 跨模块边虚线（普通 `-.->` / CDC `-.-`）
  保留 `[跨]`；ELK 加 `properties.cross_module` + viewer inline `stroke-dasharray` + CSS 兜底 +
  静态 SVG + 图例/详情；label 文本不改，非跨模块输出字节不变。
  **注**：该节点的图视图标注成果将随 V 树移除；`is_cross_module` 判定本身保留（共享逻辑）。

- [x] **P2-4 路径层级/跳数标注**（`a04eadb`，10 项新增，896 passed）：
  用户把顺序提前到 P2-2 之前；载体按「可视化移除」前提取默认——文本 + JSON，不依赖图。
  `path_tracer.py` 两个 builder 加逐边 `edge.hop_index`（1-based，起点 None）与 `summary.hops`
  （边数 = 节点数-1，与 `path_length` 节点数区分）；CLI `trace` 逐跳 `name[hop=N]`、
  `batch-trace` 每路径 `hops=N`；修正 README 两处把 `len(path)` 称"跳"的旧口径。
  落点不在 V/C 树涉及文件内。

---

# 更新日志

- 2026-12-11 10:0x：**重整计划树**——把散落在第三/四部分的待办合并到第一部分「现状与待办」，
  R/A/P 已完成节点压缩为归档证据，明确不做清单归入第一部分，更新日志改为时间正序。
  未改功能代码。
- 2026-12-11 09:3x：用户指令「先做 2-4」。P2-4 完成，commit `a04eadb`，896 passed，全门禁 rc=0。
- 2026-12-11 09:2x：用户决策可视化层 / CDC 移除、diff 不做；仅标记（commit `8d2d379`），未动代码。
- 2026-12-10 18:5x：P2-1 完成，commit `a485ed7`，886 passed，全门禁 rc=0。
- 2026-12-10 18:0x：用户授权「先推送」，A1–A4（`95ff7c6..e4b21f6`）全部 push，本地与 origin 同步。
- 2026-12-10 17:5x：用户确立「改完即 commit」强制约定；A4 提交 `e4b21f6`。
- 2026-12-09 13:5x：A4 安全子集完成（869 passed）；按用户指令当日 12-10 提交。
- 2026-12-09 13:1x：A3 完成（855 passed），提交 `1cde49a`。
- 2026-12-09 12:0x：A2 完成（849 passed），提交 `73058b1`；确认 slang-netlist 跨进程非确定，
  写入 KNOWN_LIMITATIONS 第 25 条。
- 2026-12-09 11:5x：用户确认先做 A1；A1 完成（843 passed），提交 `41c1b69`。
- 2026-12-08 09:1x：完成架构评审报告；建 A 树（A0–A4）。
- 2026-12-07 23:1x：R7 验收通过（832 passed），状态同步完成。
- 2026-12-07 23:0x：R1–R6 全部修复并各自回归；R4 期间发现并修复 filelist 缓存串设计。
- 2026-12-07 22:43：建树。
