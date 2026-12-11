# plantree — navisv 计划树与进度追踪

> 本树同时承担**计划**与**进度追踪**：每推进一个节点就更新状态、验收命令与证据。
> 状态：`[ ]` 未开始 · `[~]` 进行中 · `[x]` 已完成并通过验收 · `[!]` 阻塞。
> 约定（2026-12-10 用户更新，覆盖早期约定）：所有节点只做本地修改与验证，**改完即 commit**；push 需用户单独授权。
> 四部分：第一部分 R 树（gpgpum 真实语料修复，已完成）；第二部分 A 树（架构优化，2026-12-08 起）；
> 第三部分 P 树（旧需求清单收尾）；第四部分 X 树（范围裁剪与后续聚焦，2026-12-11 起）。

---

## 第一部分：gpgpum 真实语料问题修复（2026-12-07，已完成）

> 来源：`docs/REAL_CORPUS_GPGPUM_2026-12-07.md`（2026-12-07 实测）。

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
  - [x] R7.4 提交并推送：commit `95ff7c6`（20 文件 / +1210 / -108），CI run `47852193972` success
  - 证据：见上述命令输出与 `docs/REAL_CORPUS_GPGPUM_2026-12-07.md` 修复状态章节

---

## 第二部分：架构优化（2026-12-08 起）

> 来源：`docs/ARCHITECTURE_REVIEW_2026-12-07.md`（三路只读勘察 + 实测核验，265 行）。
> 推荐顺序：**A1 契约收口 → A2 数据结构热路径 → A3 依赖反转治理 → A4 大拆分（暂缓）**。
> 每阶段单独提交、单独验收；沿用四件套：
>
> ```bash
> python3 -m pytest -q
> python3 scripts/check_all.py
> python3 scripts/check_completion.py
> python3 scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed
> ```

- [x] **A0 决策与基线**（前置）
  - [x] A0.1 评审报告定稿：`docs/ARCHITECTURE_REVIEW_2026-12-07.md`（未改代码）
  - [x] A0.2 用户确认"先做 A1"：按 A1 → A2 → A3 → A4（暂缓）推进
  - [x] A0.3 基线：832 passed；门禁 rc=0；gpgpum 冷启动 ~148s / 命中 2.25s；`_add_edges` 约 16.75 亿次比较

- [x] **A1 阶段 1：契约收口**（已完成并验收）
  - [x] A1.1（O1）`eco` 接入 `format_cli_json` / `report_failure` / `exit_code_for`，支持 `-o` / `--dry-run`；
    `ImpactReport` / `CDCImpactReport` 增加 `_impact_to_dict` / `_cdc_delta_to_dict` 收进 envelope.result；
    文本报告改 `_format_*` 返回纯字符串；两个 mode 统一建图 + 临时目录清理；
    证据：`tests/test_eco_contract.py` 3 项——参数缺失 stdout 为 envelope（rc=1/ok=false）、成功路径 envelope、`-o` + dry-run
  - [x] A1.2（O2）`_resolve_format()` 改为 `--json` 优先于 `--format`；`_write_output()` 在 `--json` 下拒绝裸图输出；
    `check_command_surface.py` 新增 raw-print 黑名单（dot/mermaid 序列化调用）与两个函数体机械检查；
    证据：`tests/test_output_contract.py` 4 项——dot/mermaid/all × `--json` 均为单 envelope 零裸图；无 `--json` 时文本图仍正常
  - [x] A1.3（O3）`main()` 分发加 `else` → `E_INVALID_REQUEST` rc=1；
    `make_envelope()` 对 `result=None` 判 `ok=False`（保留 list/dict 空结果为成功，避免误伤）；
    证据：`tests/test_no_false_success.py` 4 项——None 失败、空 list/dict 成功、显式 ok 不覆盖、注册表 drift rc=1
  - [x] A1.4（O4）精确加 skip 守卫：无 slang 环境实测 22 failed / 282 errors 集中在 3 个文件——
    `test_elk_viewer.py`（`_build_html` 内 skip）、`test_navisv.py` 与 `test_single_unit.py`（module-level skipif）；
    其余 13 个文件的 `DesignDriver` 引用在 mock/纯逻辑分支，未加守卫以免误伤；
    证据：无 slang 模拟下 224 passed / 308 skipped / **0 失败**（原 22 failed + 282 errors）
  - 验收：全量 **843 passed**（832 + 11 新增）；`check_all.py` / `check_completion.py` rc=0；
    `check_real_corpus.py --repo ../gpgpum --all --expect-fixed` rc=0（已知问题 0、新增违规 0）；`git diff --check` 干净

- [x] **A2 阶段 2：数据结构与热路径**（已完成并验收）
  - [x] A2.1（O5）`_add_edges` 第一趟顺带建 `out_edges_by_id` 邻接索引，传播时 O(1) 取边；
    证据：原 `graph_builder.py:898-913` 为 O(3·I·E)，实测约 16.75 亿次比较；
    `tests/test_a2_hotpath.py::test_a21_*` 验证三层中间节点路径仍能传播
  - [x] A2.2（O6）`_enrich_edges_with_conditions` 建 `by_dst` 索引，O(S·E) → O(S+E)；
    保留原插入顺序，证据：`test_a22_*` 验证仅匹配 dst 得到条件、不新增边
  - [x] A2.3（O7）`path_tracer.py` 改用 `self._graph.in_edges(signal, data=True)`，O(P·E) → O(P·deg)；
    证据：`test_a23_*` 用一条 PosEdge **出边**作诱饵，确认只按入边推时钟
  - [x] A2.4（O8）`DesignGraph._get_path_tracer()` 惰性复用单个 `PathTracer`，避免每次深拷贝全部条件；
    `getattr` 兼容旧缓存中无该字段的对象；证据：`test_a24_*`
  - [x] A2.5（O9）拆出 `_set_json_paths()`：缓存命中且已恢复图时只设 `_ast_json_path` / `_source_files`，
    跳过 ASTParser / NetlistParser 重解析；未恢复图仍走完整 `_parse_jsons()`；
    证据：`test_a25_*`（轻量路径 + 全工具缓存命中 spy 计数无重解析）
  - 验收：全量 **849 passed**（843 + 6 新增）；`check_graph_fingerprint.py` rc=0（基线未改）；
    `check_all.py` / `check_completion.py` rc=0；gpgpum `--expect-fixed` rc=0；`git diff --check` 干净。
    实测 gpgpum 40 源文件：原代码冷构建两次约 78s / 次，A2 后冷构建 **7.25s**、缓存命中 **0.95s**，
    达到「分钟级 → 秒级」目标。
  - **指纹口径补充**：gpgpum 同一输入多次构建本身不稳定——原代码两次实测边数 38015 / 38020、
    hash `bd47223a…` / `7037e587…`；合成设计并行边位置也交替。已确认 `slang-netlist` 产出的
    `netlist.json` 两次 hash 不同（外部工具非确定），故 A2 不以「跨进程指纹完全相同」为验收口径；
    语义等价由固定夹具的目标测试 + 机械门禁保证，详见 `docs/KNOWN_LIMITATIONS.md` 第 25 条。

- [x] **A3 阶段 3：依赖反转治理**（已完成并验收）
  - [x] A3.1（O10）`navisv/runtime.py` 成为 CLI 公共服务唯一实现：envelope 序列化、失败报告、
    设计输入二选一、driver 构造与输出文件安全写入；`cli.py` 只做再导出，graph handler 从 runtime 导入。
    证据：`test_a31_*`（再导出同一对象、`grep` 无反向边、三个 handler 均从 runtime 导入）
  - [x] A3.2（O11）`cdc` / `clock-stats` / `eco` 三个 graph handler 共享 `runtime.design_session()`；
    eco 的两个内部建图模式（impact / cdc-diff）也改为同一 runner，A1 的 envelope / `-o` / `--dry-run` 未回退。
    证据：`test_contract_cdc_clock.py` + `test_eco_contract.py` + 门禁中 `design_session(` 探针
  - [x] A3.3（O12）CLI 的 21 份 `tempfile.mkdtemp` 建图模板全部收敛到 `runtime.design_session()`
    （含 coverage 的 argparse 位置参数修正回调、elk 的 `cache=False` / 预校验输入）；
    同步升级 `check_command_surface.py`：序列化唯一出口从 cli 移到 runtime、断言 `>=21` 个 runner 调用点、
    禁止硬编码临时目录，并保留 A1.3「已注册无 handler → rc=1」显式拒绝。
    命令集合与 tier 基线未变（30 条），无需改基线即可通过门禁。
  - [x] A3.4（O13）四处时钟推断改用 `CLOCK_EDGE_KINDS` / `RESET_EDGE_KINDS` / `TIMING_EDGE_KINDS`：
    `ast_analyzer` / `temporal_analyzer` / `cdc_analyzer` / `clock_stats`；未知 edge 仍按历史归入 clock，
    避免改变旧 AST 推断结果。证据：`test_a34_*` + 门禁静态探针禁止硬编码字面量
  - 验收：全量 **855 passed**（849 + 6 新增）；`grep 'from cli import' navisv/graph/` 无结果；
    `check_command_surface.py` / `check_all.py` / `check_completion.py` / `check_graph_fingerprint.py` rc=0；
    gpgpum `--expect-fixed` rc=0（7 条命令 envelope 合法、新增违规 0）；`git diff --check` 干净。

- [x] **A4 阶段 4：大拆分**（完成安全子集；高风险整体拆分记录理由暂缓）
  - [x] A4.1（最小安全步）把 `_generate_markdown_report` 抽到 `navisv/graph/report_formatters.py`
    的纯函数 `format_timing_markdown`，`DesignGraph` 保留兼容委托；公开 API 与 pickle 实例字段不变。
    证据：`test_a4_report_split.py` 2 项，迁出前后两种形态逐字节一致。
    **整体 mixin/委托大拆分暂缓**：`self.__signal_conditions` 是 name-mangled 私有字段，
    移入 mixin 会改变 mangling 前缀而失效；要拆必须先改公开访问器，涉及数十处查询方法，
    `DesignGraph` 还被 pickle 缓存（旧对象需兼容）。当前无外部需求驱动，收益不抵回归风险。
  - [x] A4.2 `path_utils.SuffixIndex` + `score_by_scope` 共享底层；`design_graph` 三处叶子匹配、
    `ast_analyzer` 后缀匹配与 scope 打分改为复用，**四入口策略外壳一字不改**。
    证据：`test_a4_path_index.py` 7 项；改造前后固定图 13 查询 × 4 入口 × healthy/degraded
    输出 JSON 逐字节一致；`test_contract_c7` 的 oracle 独立性未受影响。
  - [x] A4.3 基础 DOT 渲染迁入 `graphviz_exporter.export_basic_dot`，`DesignGraph.export_to_dot`
    只保留节点筛选与委托；与 CLI 实际使用的 `export_dg_dot` 是**两种输出契约**，不合并返回。
    证据：`test_a4_dot_export.py` 5 项，四种参数组合输出逐字节一致。
  - 验收：全量 **869 passed**（A3 的 855 + 14 新增：dot 5 / path 7 / report 2）；
    四件套 + `check_command_surface.py` + 真实语料 `--expect-fixed` 均 rc=0；`git diff --check` 干净。

---

## 第三部分：旧需求清单收尾（2026-12-10 起，来源 `docs/NEXT_PLAN.md`）

> R / A 树均已收口，按用户指令逐个清理 NEXT_PLAN 遗留 P2 项。每完成一项即 commit。

- [x] **P2-1 跨模块路径虚线标注**（已完成并验收）
  - [x] P2-1.1 判定口径统一到 `navisv/path_utils.is_cross_module`（top-level 第一段不同），
    `graphviz_exporter._is_cross_module` 保留薄封装对外名称不变。
  - [x] P2-1.2 DOT 原有 `dashed` + `跨模块` 标签锁定不回退。
  - [x] P2-1.3 Mermaid 跨模块边用虚线：普通边 `-.->`、CDC 边 `-.-`，保留 `[跨]` 后缀；
    risk / verify 两个导出器都覆盖，非跨模块边逐字节不变。
  - [x] P2-1.4 ELK 补齐：edge `properties.cross_module` + viewer `<line>` inline
    `stroke-dasharray="6,3"` + CSS `.edge.cross-module` 兜底 + 静态 SVG 导出虚线 +
    viewer 内 Mermaid 导出虚线 + 详情面板/图例。label 文本刻意不改，保持输出字节不变。
  - 证据：`tests/test_p21_cross_module.py` 17 项；全量 **886 passed**（869 + 17）；
    四件套 + `check_command_surface.py` + `check_graph_fingerprint.py` + 真实语料均 rc=0；
    `git diff --check` 干净。

- [ ] **P2-2 约束 → Covergroup 代码生成**（用户改为 P2-4 之后，见下方顺序调整）
- [x] **P2-4 路径层级/跳数标注**（2026-12-11 完成；用户把顺序提前到 P2-2 之前）
  - 载体（因可视化层移除而定）：**文本 + JSON，不依赖图**。落点 `path_tracer.py` 两个 builder，
    覆盖 `trace` / `batch-trace`；不与 V/C 树冲突。
  - [x] P2-4.1 逐边 `edge.hop_index`（1-based，进入该节点的第几条边；起点为 None），
    两个 builder（图路径 `_build_trace_result` / netlist fallback `_build_trace_from_netlist`）同口径。
  - [x] P2-4.2 路径级 `summary.hops`（边数 = 节点数-1），与 `summary.path_length`（节点数）并列；
    not_found / netlist-not-found / batch 全部字段一致，缺字段时 CLI 有兼容回退。
  - [x] P2-4.3 文本输出：`trace` 路径逐跳 `name[hop=N]` + 头部 `路径 (N 跳)` + `跳数/节点数` 行；
    `batch-trace` 每路径 `hops=N`。
  - [x] P2-4.4 口径显式化：hop=边数、path_length=节点数，修正 README 两处把 `len(path)` 称"跳"的旧口径。
  - 证据：`tests/test_p24_path_hops.py` 10 项；全量 **896 passed**（886+10）；门禁见更新日志。

### 明确不做（评审结论 + 用户决策，写入计划防止回潮）

1. 不把 risk / cdc / coverage 结果整体持久化缓存：key 不含分析器版本与参数，陈旧契约结论比慢更糟。
2. 不先并行化 / 上原生扩展：先修邻接索引（差 5 个数量级），再评估原生方案。
3. 不把 6+ 套信号路径解析入口合并成单一 `resolve_path()`：返回契约不同，合并会抹平 ambiguous/unknown 语义。
4. **不做 RTL diff（原 P3-1）**：用户 2026-12-11 决策，从 `docs/NEXT_PLAN.md` 第三轮移除，后续不排期。
5. **不做 CDC 安全级别评分（原待讨论项）**：CDC 整体移除，讨论项作废。

---

## 第四部分：范围裁剪与后续聚焦（2026-12-11 起，用户决策）

> 用户 2026-12-11 决策：**可视化层彻底移除、CDC 移除、RTL diff 不做**；
> 之后聚焦 **P2-2 → P2-4 → 时序相关内容**。
> 本轮只做**标记与只读勘察**，代码一律不动；V/C 两树为"已标记/待执行"，执行需另行指令。
> 影响范围来自 2026-12-11 只读勘察（very thorough），下列行号为当时快照，执行前需复核。

- [x] **X0 决策固化与边界勘察**（本轮完成）
  - [x] X0.1 可视化层边界：CLI 3 条命令（`dot` / `mermaid` / `elk`）+ 顶层 `--format` 的
    `dot|mermaid|all` 取值；专用模块 8 个；专门测试 411 项；命令基线 30 条需联动改。
  - [x] X0.2 CDC 边界：`cdc` 命令 + `eco --mode cdc` + 各命令的 `--cdc-highlight`；
    纯 CDC 实现集中在 `cdc_analyzer.py`，但 `eco_analyzer.py` 与时序共用单文件。
  - [x] X0.3 **关键边界：CDC 移除 ≠ 时序移除**。`clock-stats`、`contracts.py` 的
    `CLOCK_EDGE_KINDS/RESET_EDGE_KINDS/TIMING_EDGE_KINDS`、`timing`/`fanout`/`temporal`/
    `sva-align`、`path_tracer.cross_clock*`、真实语料的 `CLOCK_FIXTURE` 与 P1-3 探针均属时序，保留。
  - [x] X0.4 P2-4 载体**已定**：用户未指定，按"可视化移除"前提取合理默认——文本 + JSON，
    落 `path_tracer.py` 两个 builder，不依赖图；已在 P2-4 实现并验收。
  - 本轮不改 README / CLAIMS / 测试台账：避免"代码未动而文档先声称已移除"；统一在 V/C 执行时更新。
    （P2-4 为保持口径一致，单独修正了 README 两处旧"跳"口径示例，与 V/C 无关。）

- [ ] **V 树：可视化层彻底移除**（已标记，待执行；预计影响面最大）
  - [ ] V1 CLI 表面：`cli.py` 的 `dot`(519-532) / `mermaid`(534-547) / `elk`(549-568) 注册与
    dispatch(784-789)、handler `run_dot`(1038) / `run_mermaid`(1104) / `run_elk`(1161)；
    顶层 `--format` 的 `choices`(440-441)、`_resolve_format`(1589)、`_write_multi_output`(1603)。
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
    view 层 `dot/elk/mermaid/risk`）、`check_command_surface.py`(33-50,149-155)、
    `check_completion.py`(33-39)、`test_capabilities.py`(64-69)、`test_contract_c8.py`(26-33)、
    README 测试台账(1250,1254)。
  - [ ] V5 **复用耦合（最高风险）**：`graphviz_exporter.py` 同时被 `run_temporal` /
    `run_sva_align` / `run_verify_map` / `run_risk` 的输出路径调用，`--format dot|mermaid|all`
    是这四条**保留命令**的共用开关；`_get_cdc_edge_pairs/_get_cdc_node_set` 也被
    `run_temporal`/`run_risk` 直接 import。移除时须逐条替换输出路径，不能整文件删除了事。
    `path_utils.is_cross_module` 是共享判定（非可视化专属），保留。
  - [ ] V6 文档：README §2.5/§交互式可视化整节、`docs/ELKJS_PLAN.md` / `ELKJS_SPEC.md`
    两份整篇可视化文档，以及 STATUS_AUDIT / DEVELOPMENT_CHECKLIST / GETTING_STARTED 等引用。

- [ ] **C 树：CDC 移除**（已标记，待执行；与 V 树 V5 有交叉，建议 V 后 C 或合并处理）
  - [ ] C1 `cdc` 命令：`cli.py`(671-679, dispatch 808-810) + `cdc_analyzer.py`(302 行，纯 CDC，
    含 `CDCPath/CDCReport/CDCAnalyzer/run_cdc/_cdc_to_dict`)。
  - [ ] C2 `eco --mode cdc`：`cli.py`(690-701) + `eco_analyzer.py` 的 `CDCPath:58` /
    `CDCImpactReport:72` / `CDCDeltaAnalyzer:301-337` / `_cdc_delta_to_dict:380-400` /
    `_run_cdc_mode:472-491` / `_format_cdc_impact:537-566`；**impact 模式与 `test_eco_contract` 3 项保留**，
    不得整文件删除。
  - [ ] C3 `--cdc-highlight`：`dot/mermaid/elk/temporal/risk` 五处开关及高亮实现，
    `graphviz_exporter` / `elk_exporter` / `elk_html_template` / viewer js|css 的 cdc 痕迹；
    与 V 树重叠部分在 V 阶段一起处理。
  - [ ] C4 测试/门禁：`test_contract_cdc_clock.py` 4 项用一条 parametrize 把 `cdc` 与
    `clock-stats` 绑定，须拆开保留 clock 的 2 项；`test_a4_report_split.py` 2 项锁定 timing
    Markdown 的 `## CDC Risks` 段；`test_a3_runtime.py` 2 项、`check_command_surface.py`(86-102)、
    `check_real_corpus.py`(30,152,157-162) 均硬编码 cdc，需改。
  - [ ] C5 **耦合保留项**：`report_formatters.py` 单文件同时生成 timing 报告主体与 CDC Risks 段
    （只删后者，sha256 基线需重锁）；`path_tracer.py` 的 `cross_clock*` 属时序，保留；
    `examples/04_fanout_analysis.py` 的 CDC 打印需改。

- [x] **X1 后续聚焦顺序**（用户 2026-12-11 确认；当日用户把 P2-4 提前）
  - 顺序（已调整）：`P2-4 边层级/跳数标注`（已完成）→ `P2-2 约束 → Covergroup 代码生成`（下一步）
    → 时序相关内容。
  - 时序具体内容待用户细化；已知候选（来自 NEXT_PLAN）为长组合链层级量化、高扇出量化增强，
    但须先完成 V/C 裁剪后再定范围，避免在不确定的命令面上做增强。

- [ ] **X2 执行后统一同步**（V/C 执行完才做，本轮不做）
  - 全量测试数从 886 下调并逐项核对；README / CLAIMS / KNOWN_LIMITATIONS / COMPLETION_RECORD /
    `test_f4_cleanup.py` / `test_contract_c8.py` 的文档断言统一更新；重跑四件套 + 命令面 +
    指纹 + gpgpum 真实语料（真实语料脚本的 `QUICK_COMMANDS` 须先适配）。

---

## 更新日志

- 2026-12-11 09:2x：用户决策「可视化层彻底移除、CDC 移除、diff 不做；后续做 P2-2/P2-4/时序」。
  本轮仅标记：第三部分标记 P2-2/P2-4 顺序与不做项；新增第四部分 X 树（X0 边界勘察完成，
  V/C 两树待执行，X1 顺序确认，X2 执行后同步待做）。**未改任何功能代码**。
- 2026-12-11 09:3x：用户指令「先做 2-4」。P2-4 完成：逐边 `edge.hop_index` + 路径 `summary.hops`
  落到 `path_tracer.py` 两个 builder（trace/batch-trace 的 JSON + 文本），载体为文本/JSON 不依赖图；
  显式区分 hops（边数）与 path_length（节点数），修正 README 两处旧"跳"口径。
  新增 `test_p24_path_hops.py`（10 项）；全量 **896 passed**；四件套 + 命令面 + 指纹 + 真实语料均 rc=0。
- 2026-12-07 22:43：建树。R0 完成，R1–R7 待开始。
- 2026-12-07 23:0x：R1–R6 全部修复并各自回归；R4 期间发现并修复 filelist 缓存串设计。
- 2026-12-07 23:1x：R7 验收通过（832 passed、真实语料 `--expect-fixed` rc=0），状态同步完成。
- 2026-12-08 09:1x：提交并推送 `95ff7c6`；完成架构评审报告；R 树标记为历史并补记推送状态；
  新增 A 树（A0–A4 共 4 阶段 + 18 个动作节点），A0.2 优先顺序待用户决定。
- 2026-12-09 11:5x：用户确认先做 A1。A1.1–A1.4 全部完成，新增 3 个测试文件（11 项）；
  全量 843 passed；四件套验收通过。当日 12:0x 按用户指令**仅 commit**（`41c1b69`），未 push。
- 2026-12-09 12:0x：用户指令「先 commit 再 A2」。A2.1–A2.5 全部完成，新增 `test_a2_hotpath.py`（6 项）；
  全量 849 passed；四件套 + `check_graph_fingerprint.py` + 真实语料 `--expect-fixed` 均 rc=0。
  期间确认 slang-netlist 产物跨进程非确定，已写入 KNOWN_LIMITATIONS 第 25 条并调整指纹验收口径。
  **A2 未 commit / 未 push**，等待用户决定。当日 13:0x 按用户指令提交 A2：`73058b1`（未推送）。
- 2026-12-09 13:1x：继续 A3。A3.1–A3.4 全部完成：runtime 分层、三 handler 与 21 份模板统一
  `design_session`、边类型常量口径；新增 `test_a3_runtime.py`（6 项）；全量 855 passed，
  四件套 + 命令面门禁 + 真实语料均 rc=0。**A3 未 commit / 未 push**，等待用户决定。
  当日 13:4x 按用户指令提交 A3：`1cde49a`（未推送）。
- 2026-12-09 13:5x：继续 A4。A4.1（纯函数拆分）/ A4.2（共享后缀索引与 scope 打分）/
  A4.3（DOT 渲染归属统一）全部完成，新增 3 个测试文件（14 项）；全量 869 passed，
  四件套 + 命令面门禁 + 真实语料均 rc=0。
- 2026-12-10 17:5x：用户确立强制约定「每次改完都要 commit」。重新验收 A4（869 passed、
  全部门禁 rc=0）后提交 `e4b21f6`（未 push）。当日 18:0x 用户授权「先推送」，
  A1–A4 四个提交全部 push（95ff7c6..e4b21f6），本地与 origin/main 同步。
- 2026-12-10 18:5x：用户指令「来做 p2-1」。P2-1.1–P2-1.4 全部完成：共享判定、Mermaid/ELK
  虚线、三视图图例/详情；新增 `test_p21_cross_module.py`（17 项）；全量 886 passed，
  四件套 + 命令面 + 指纹 + 真实语料均 rc=0。按强制约定改完即 commit（见 git log）。
