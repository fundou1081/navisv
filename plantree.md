# plantree — navisv 计划树与进度追踪

> 本树同时承担**计划**与**进度追踪**：每推进一个节点就更新状态、验收命令与证据。
> 状态：`[ ]` 未开始 · `[~]` 进行中 · `[x]` 已完成并通过验收 · `[!]` 阻塞。
> 约定（2026-12-10 用户确立）：改完即 **commit**；**push** 需用户单独授权。
>
> **结构**：第一部分「现状与待办」是唯一需要日常跟踪的主干；第二/三/四部分是已完成历史的
> 归档证据（保留行号、commit、测试数，供追溯，不再更新）。
> 最近一次整理：2026-12-15——文档基线同步（推送状态、全量测试数）；M1 interface/modport 跨模块建模与 C1 大小写不敏感匹配完成；代码/文档一致性梳理与时序 T1 已完成，主干只剩时序剩余范围（待细化）；V/C/X 树归档。

---

# 第一部分：现状与待办（活跃主干）

## 1.1 当前基线（2026-12-14，T1 完成后）

| 项 | 值 |
|---|---|
| 全量测试 | **507 passed**（V/C 裁剪后 468 + P2-2 9 + T1 9 + C1 11 + M1 10） |
| 门禁 | `check_all` / `check_completion` / `check_command_surface` / `check_graph_fingerprint` / gpgpum `check_real_corpus --expect-fixed` 全部 rc=0；`git diff --check` 干净 |
| 工作树 | 干净 |
| 本地 vs origin | 已同步（2026-12-15 push；以 `git log --oneline origin/main..main` 为准，当前 0 个未推送提交） |
| 测试环境 | 必须用 `/Users/fundou/miniconda3/bin/python3.11`（默认 python3 3.13 无 pytest） |

## 1.2 待办顺序（T1 完成后，2026-12-14）

> P2-2、T1、C1、M1 与 V/C 均已执行完毕（见下方归档）；主干只剩「时序剩余内容」（范围待用户细化）。

- [ ] **时序剩余内容**（下一步，范围待用户细化）
  - T1（长组合链层级/节点数）已完成；高扇出量化由 `clock-stats` 保持现状。
  - 命令面已稳定（26 条，图输出分支已剥离，只留 text/json），现可安全推进。

### M1 — interface / modport 跨模块建模（2026-12-14，本轮）

- [x] **M1 完成**
  - `navisv/graph/interface_model.py`：纯函数提取 interface 实例、modport 方向、
    实例绑定；未解析的 `ifaceInstance` 记入 `unresolved_bindings`，不猜测连接。
  - `GraphBuilder._extract_interface_info` 按精确实例路径标注基信号与 modport 视图节点；
    既有边打上 `via='interface'` / `cross_module=True`，**不新增节点或边**。
  - `DesignGraph.get_interface_model()` / `get_interface_bindings()` /
    `is_interface_cross_module()`；`info --json` 输出 `result.interface`。
  - `trace` 逐跳 edge 增加 `via` / `interface` / `modport` / `cross_module`；
    文本输出「经接口: <iface> (<modport>)」。
  - `tests/test_m1_modport_model.py` 10 项；全量 507 passed。

### C1 — 大小写不敏感信号匹配（2026-12-14，本轮）

- [x] **C1 完成**
  - `navisv/path_utils.py::CaseInsensitiveIndex`：纯查询索引，保留原始大小写与插入顺序。
  - `DesignGraph` 惰性索引（旧 pickle 用 getattr 兜底）接入 `canonicalize_signal` /
    `resolve_path_alias` / `_find_condition_key` / `resolve_signal_path` /
    `get_signal_conditions` / `get_condition_pairs`。
  - 口径：敏感命中永远优先；仅敏感全失败才回退（精确 → 通配 → 前缀 → 叶子）；
    多候选 ambiguous；结果里 `case_insensitive=True` 标注回退来源。
  - `tests/test_c1_case_insensitive.py` 11 项；全量 497 passed。

### D1 — 代码/文档一致性梳理（2026-12-14，本轮）

- [x] **D1 文档漂移修正**
  - README：命令分层 30→26（`core 22 / view 1 / dev 3`）、修正测试台账逐行数量（合计仍 486）、
    删除「9 大能力模块」未验证宣称、补全 `clock-stats`/`verify-map`/`sva-align`/`temporal` 命令示例，
    明确 `-o` 当前仅 `ast`/`eco` 真正写文件。
  - `GETTING_STARTED` / `KNOWN_LIMITATIONS` / `verification_coverage_analysis`：移除 dot/mermaid/elk 示例，
    输出白名单改 `.json/.txt`，说明目录路径与 `-o` 的真实语义。
  - `DEVELOPMENT_CHECKLIST` / `ISSUES` / `FEATURE_PLAN` / `NEXT_PLAN`：历史清单改为当前状态视图，
    明确已完成 / 裁剪 / 候选未排期；`plantree` 基线同步为已 push。
  - `CLAIMS`：C-02/C-04/C-14 与当前台账和门禁结论同步。

### T1 — 时序量化：最长组合链（2026-12-14，本轮）

- [x] **T1 长组合链层级/节点数**
  - 新增 `navisv/graph/timing_metrics.py::analyze_combinational_chains()` 纯函数：
    起点为寄存器或输入端口，终点为寄存器；排除 clock/reset 边，中间节点必须非时序。
  - `timing` 报告新增 `comb_chains`（top 5）与 `summary.longest_comb_hops/nodes`；
    文本与 Markdown 同步展示；默认 `max_hops=16` 并写入 `summary.comb_chain_max_hops`。
  - 不向 DesignGraph 实例写缓存字段，保持 pickle 兼容；A4 Markdown 旧哈希不变（新字段按需出现）。
  - 回归 `tests/test_t1_timing_metrics.py` 9 项，含组合环、max_hops、CLI JSON；gpgpum 实跑 rc=0。

### P2-2 — 已完成归档（2026-12-13）

- [x] **P2-2 约束 → Covergroup 代码生成**
  - 新增 `navisv/graph/coverage_analyzer.py::conditions_to_coverage_suggestions()`，
    把 navisv 条件记录转成可粘贴 SystemVerilog covergroup（coverpoint/cross + 条件注释）。
  - 词法抽取只取信号表达式：过滤 `2'b00` 等字面量、SV 关键字与采样 clock；标识符重名自动加后缀。
  - `CoverageAnalyzer.suggest_coverage_code(signal)` 走公开 `get_condition_coverage()`，无私有字段访问。
  - CLI 在既有 `coverage` 命令加 `--emit-covergroup` / `--covergroup-clock`，不新增命令；
    JSON 输出放在 `result.covergroup_suggestion.code`。
  - 回归 `tests/test_p22_coverage_codegen.py` 9 项；生成代码由 slang 编译验证 rc=0。

### V/C 裁剪 — 已完成归档（2026-12-13，本轮）

> 用户 2026-12-11 决策「可视化层彻底移除、CDC 移除、RTL diff 不做」，
> 2026-12-13 要求执行。已全部完成并通过验收，逐项证据见本文末尾更新日志。

- [x] **V 树：可视化层彻底移除**
  - CLI：`dot`/`mermaid`/`elk` 注册、dispatch、handler 全删；顶层 `--format` 收敛为
    `text|json`；`_write_multi_output` / `_export_temporal_*` / `_export_sva_align_*` 删除。
    `temporal`/`sva-align`/`verify-map`/`risk` 四条保留命令剥离图输出分支，只留 text/json。
  - 模块（删 10 文件）：`graphviz_exporter` / `elk_exporter` / `elk_html_template` /
    `cdc_analyzer` / `tools/elk_layout` / `tools/render_svg` / `tools/run_elk.js` /
    `data/elk_viewer.js|css|elk.bundled.js`；保留模块清除 `export_to_dot/svg`、
    `to_dot/to_mermaid`、`export_*_dot/mermaid` 方法。
  - 测试：删 6 个专门文件（elk_viewer/elk_exporter/render_svg/cli_elk/p21/a4_dot），
    混合文件逐项拆改；输出后缀白名单收敛 `.json/.txt`。
  - 基线：命令 30→26，命令面/tier JSON、命令面门禁、capabilities 同步。
- [x] **C 树：CDC 移除**
  - `cdc` 命令 + `cdc_analyzer.py` 删除；`eco --mode cdc` 与 `CDCPath`/`CDCImpactReport`/
    `CDCDeltaAnalyzer`/`_run_cdc_mode`/`_format_cdc_impact` 删除，impact 模式保留。
  - `--cdc-highlight` 全清；`test_contract_cdc_clock.py` 拆为只保留 clock-stats。
  - 边界守住：CDC ≠ 时序，`clock-stats`/clock 常量/`timing`/`fanout`/`temporal`/
    `sva-align`/`path_tracer.cross_clock*` 全部保留；报告标题 "CDC Risks" 改为
    "Cross-Clock Domain Paths"，`test_a4_report_split` sha256 重锁。
  - 真实语料脚本 `QUICK_COMMANDS` 去掉 cdc，`--expect-fixed` rc=0。
- [x] **X 收尾：文档与验收同步**
  - README 两整节可视化章节删除、命令速查/功能一览/测试台账/项目结构同步；
    NEXT_PLAN 决策块标注；本树基线更新为 468 passed。
  - 全量 468 passed；四件套 + 命令面 + 指纹 + gpgpum 真实语料全部 rc=0；
    `git diff --check` 干净。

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

- 2026-12-14：**M1 interface/modport 建模完成**——AST 提取 interface 实例/绑定，
  节点与既有边标记 `via='interface'` / `cross_module=True`，trace/info 输出接口元数据；
  新增 10 项回归，全量 507 passed；ISSUES / CHECKLIST / NEXT_PLAN / KNOWN_LIMITATIONS /
  README / CLAIMS / plantree 同步。
- 2026-12-14：**C1 大小写不敏感匹配完成**——`CaseInsensitiveIndex` 回退索引接入 DesignGraph 六处入口；
  敏感优先、唯一回退、多候选 ambiguous；新增 11 项回归，全量 497 passed；
  ISSUES / DEVELOPMENT_CHECKLIST / NEXT_PLAN / README / CLAIMS / plantree 同步。
- 2026-12-14：**代码/文档一致性梳理（D1）**——README 测试台账、命令分层、能力宣称与 `-o` 语义按代码修正；
  GETTING_STARTED / KNOWN_LIMITATIONS / DEVELOPMENT_CHECKLIST / ISSUES / FEATURE_PLAN / NEXT_PLAN /
  CLAIMS / verification_coverage_analysis / DRIVER_CAPABILITIES / debug_guide 同步；本地与 origin 已同步。
- 2026-12-14：**T1 时序量化完成**——`timing` 报告新增最长组合链 top 5 与
  `summary.longest_comb_hops/nodes/comb_chain_max_hops`；文本/Markdown 同步，命令面保持 26 条。
  纯函数不污染 DesignGraph 实例，A4 旧哈希不变。新增 9 项回归，全量 486 passed；gpgpum 实跑 rc=0。
  NEXT_PLAN / plantree / README / CLAIMS 同步。
- 2026-12-13：**P2-2 完成**——新增 `conditions_to_coverage_suggestions()` 与
  `CoverageAnalyzer.suggest_coverage_code()`，把条件转为可粘贴 covergroup；CLI 在 `coverage`
  命令加 `--emit-covergroup` / `--covergroup-clock`（命令面保持 26 条）。新增 9 项回归，
  生成代码 slang 编译验证 rc=0；全量 477 passed。NEXT_PLAN / DEVELOPMENT_CHECKLIST / README / CLAIMS 同步。
- 2026-12-13：**V/C 裁剪执行完成**——用户 12-11 决策、本轮要求执行。删除可视化层（dot/mermaid/elk
  三命令 + 10 模块 + 6 测试文件）与 CDC（cdc 命令 + cdc_analyzer + eco cdc 模式 + --cdc-highlight），
  四条保留命令剥离图输出只留 text/json；命令 30→26。CDC ≠ 时序边界守住（clock-stats/timing/temporal/
  fanout/sva-align 保留），报告标题 "CDC Risks" 改 "Cross-Clock Domain Paths" 并重锁 sha256。
  全量 468 passed，四件套 + 命令面 + 指纹 + gpgpum 真实语料全部 rc=0。README/NEXT_PLAN/plantree 同步。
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
