# navisv Agent 契约修复计划（2026-12-06）

- 来源：`docs/AGENT_PATTERN_REVIEW_2026-12-06.md`（对照 NAS《Agent 面向工具的设计模式与规范》P1–P22 的评审）
- 目标：把 navisv 从「功能覆盖强、agent 契约弱」推进到 MVP 契约层完整，再补语义可信度与演化机制。
- 执行方式：**按阶段逐个修复**，每阶段结束跑全量 pytest + `git diff --check`，把结果写回本文件第 4 节；全部本地修改，是否 commit/push 由用户决定。
- 非目标：本计划不新增 RTL 分析功能；文本输出保持现状；Python API 默认行为保持兼容（除非阶段明确说明）。

## 1. 阶段总览与依赖

| 阶段 | 对应模式 | 主题 | 依赖 | 状态 |
|------|---------|------|------|------|
| C0 | P7/P9 | 错误码单源 + 统一 versioned envelope + ratchet | 无 | ✅ 已完成 |
| C1 | P8 | 失败语义分层与退出码契约 | C0 | ✅ 已完成 |
| C2 | P1/P6/P2 | 四态结果、截断可观测、禁静默降级 | C0 | ✅ 已完成 |
| C3 | P4 | 机器可读 capabilities + KNOWN_LIMITATIONS | C0 | ✅ 已完成 |
| C4 | P14/P10/P13 | canonical ID 全链路 + 单一概念权威 | C0 | ✅ 已完成 |
| C5 | P12/P15 | 口径字段 + 只读安全 + 输出路径校验 | C0/C1 | ✅ 已完成 |
| C6 | P11/P3/P16/P22 | 确定性 + 证据台账 + 重构指纹 + stale 文档修正 | C0 | ✅ 已完成 |
| C7 | P18/P19 | 反事实四件套 + 机械门禁 + CI | C2/C6 | ✅ 已完成 |
| C8 | P17/P20/P21 | 命令分层 + 独立审查协议 + 完成契约 | C7 | ✅ 已完成 |

排序理由：C0 定义所有后续阶段共用的输出形状与错误词汇，必须先做；C1/C2 决定 rc 与状态语义，是 agent 消费输出的基础；C3–C6 是可并行的语义增强；C7/C8 是演化机制，需要前面已有可门禁的契约。

## 2. 各阶段详细任务

### C0 — 错误码单源 + 统一 envelope（P7/P9）

**问题**：26 处 `json.dumps` 裸业务对象，`not_found/ambiguous/found` 字面量散落 14 处，CLI 手工重建错误 payload（`cli.py:705-709`）而不复用异常 `to_dict()`。

**改动范围**
1. 新增零依赖模块 `navisv/contracts.py`（或 `errors.py`）：封闭 `ERROR_CODES`（`E_SIGNAL_NOT_FOUND` / `E_AMBIGUOUS_SIGNAL` / `E_INVALID_REQUEST` / `E_TOOL_UNAVAILABLE` / `E_COMPILE_FAILED` / `E_HANDLER_FAILED` 等）与 `STATUSES`（`found` / `not_found` / `ambiguous` / `unknown` / `uncertain`）；异常类引用常量而不是硬编码字符串。
2. 定义 `make_envelope(op, result=None, errors=None, status=None, scope=None, schema_version=...)`：统一字段 `schema_version / ok / op / result / errors / status / scope / params`。
3. CLI `--json` 全部改走 envelope；文本输出不变。错误路径复用 `SignalNotFoundError.to_dict()` / `AmbiguousSignalError.to_dict()`。
4. 建立命令面基线文件（命令名 + envelope 形状 + schema_version）与 `check_command_surface.py`，形状变化未升版本即失败。

**验收**
- 契约测试：错误码集合封闭、envelope 字段齐全、两个异常类的 `to_dict()` 与 CLI JSON 一致。
- ratchet 门禁：基线文件入库，命令新增/形状变化必须显式更新。
- 全量 pytest 不退化；`git diff --check` 干净。

**兼容策略**：推荐一次性切换 `--json` 到 versioned envelope（旧消费者需按 `result` 取业务数据）；文本模式与 Python API 不变。若用户要求严格向后兼容，则保留原字段为顶层别名并标记 deprecated，C0 工作量增加。

### C1 — 失败语义分层与退出码（P8）

**问题**：`cli.py:637-694` 分发丢弃 handler 返回值；`{'success': False}`（`:161,190,239,720,...`）一律 rc=0，只有异常 rc=1。

**改动范围**
1. 统一 handler 返回协议：所有 `run_*` 返回 envelope dict（由 C0 的 helper 生成），不再返回裸 `{'success': False}`。
2. `main()` 收集 handler 返回值，按封闭规则决定 rc：operational failure → rc=1 且 `ok=false`；业务未找到 → rc=0、`ok=true`、业务 `status=not_found`；hybrid 部分失败 → rc=0、`ok=false` + `errors[]`（封闭例外，需 rationale）。
3. 补「命令 × 失败输入 × rc × ok × status」矩阵测试，覆盖文件缺失、编译失败、信号未找到、歧义、工具缺失五类。

**验收**：任意命令的 rc 与 JSON `ok` 不再矛盾；例外清单有测试锁定；矩阵测试 100% 通过。

### C2 — 四态结果与截断可观测（P1/P6/P2）

**问题**：无 `unknown`；依赖缺失报 `not_found`（`path_tracer.py:51-56`）；深搜截断静默（`design_graph.py:455-536`）；解析失败建空图（`design_driver.py:335-347`）；centrality 异常置空无标记（`risk_analyzer.py:109-122`）。

**改动范围**
1. 在 C0 的 `STATUSES` 中加入并使用 `unknown`；区分「端点不存在」与「依赖缺失/预算耗尽」。
2. 图枚举类 API 加显式 work budget；任何截断输出 `truncated=true` + `truncation_reason` + `coverage{checked,total}`。
3. 解析失败/工具缺失不再静默建空图，返回结构化错误或带 `degraded` 标记的图。
4. `verify-map` / `sva-align` 的抽样（各取前 10）进入 `coverage` 字段，顶层状态按机械准入条件降级；移除把名称猜测直接当 `is_covered` 的逻辑（改走 hint 字段，P5）。

**验收**：构造无 slang/netlist、depth 截断、centrality 失败、抽样覆盖四个场景，输出状态可区分；反事实测试证明「检查逻辑关闭时测试变红」。

### C3 — 能力边界显式化（P4）

1. 新增 `capabilities --json`，从命令注册表生成（C0 的基线即注册表来源），含显式不支持项与结构化错误码。
2. 新增 `KNOWN_LIMITATIONS.md`：写清「什么输入 → 什么错误输出」，替代 `docs/RULES_REVIEW.md` 的散文式限制。
3. 验收：capabilities 输出与实际可调用命令集合一致（机械校验）；不支持操作返回 `E_UNSUPPORTED_OP` 而非空。

### C4 — canonical ID 全链路与单一概念权威（P14/P10/P13）

1. 默认 API（`strict=False`）也走 alias 解析，不再直接返回原串（`design_graph.py:204-218`）。
2. 合并 `canonicalize_signal` 与 `_find_condition_key` / `resolve_signal_path` 的匹配逻辑；多匹配返回歧义，不再 `min(..., key=len)` 静默取最短。
3. 数据边/时钟边策略收敛为单一常量源；`risk_analyzer` / `elk_exporter` / `cli` / `path_tracer` 共用；`export_risk_dot` 去重。
4. 验收：同一信号在所有命令中 id 一致；歧义场景有候选；跨命令边语义一致测试。

### C5 — 口径字段与只读安全（P12/P15）

1. path 结果增加 `mode`（data / structural / netlist-fallback）与截断口径；DOT 截断进 JSON。
2. 所有 `-o` 输出路径校验：不得指向任一输入源文件；未知扩展名拒绝；新增 `--dry-run`（写操作默认预览）。
3. 从 C4 移入的 hint ≠ conclusion：`verify-map` 的 coverpoint 名猜测、`eco_analyzer._guess_module` 的文件名猜测改走独立 hint 字段，不修改 `is_covered` / `Change.module` 的真相层；`elk` 的 controlflow/modules 视图在输出中声明复用 dataflow 口径。
4. 验收：运行时指纹测试证明只读命令不修改源目录；`-o design.sv` 被拒绝；猜测字段与结论字段分离且有测试。

### C6 — 确定性、证据台账与 stale 文档（P11/P3/P16/P22）

1. 所有 `set→list` 的 JSON 输出固定排序（`cli.py:1201` 等）；缓存 key 改内容 hash（或记录 mtime 不可作为确定性证据）。
2. 双次构建 byte-identical 回归 + canonical graph hash 基线（可作为 C7 门禁与后续重构指纹）。
3. 新增 `CLAIMS.md`：登记 README 的规模/覆盖宣称，字段含 claim / 证据等级（fixture / snapshot / real-corpus / runtime）/ 复现命令 / 状态。
4. 修正 stale 文档：`FIX_PLAN:213,251,269,288,307` 的「未 commit/push」、`REVIEW.md:62-65,156-159` 的旧归因、`README.md:683` 指向不存在的 `examples/opentitan_example.py`。
5. 验收：PYTHONHASHSEED 变化下两次输出一致；CLAIMS 中每条宣称可复现或标 unverified。

### C7 — 反事实四件套与机械门禁（P18/P19）

1. 为验证器补 true-positive / true-negative / mutation（关闭检查逻辑测试必须红）/ independent oracle。
2. `scripts/probe_graph_health.py` 升级为有退出码的门禁；新增 `check_*.py` 系列；接 CI（`.github/workflows`）。
3. 验收：mutation 测试至少覆盖信号解析、图健康、F4 清理三个检查器；CI 在测试失败时阻断。

### C8 — 分层承诺与独立审查（P17/P20/P21）

1. CLI 命令分层注册表（core / view / exp / dev / out），未登记命令报错；experimental 隔离。
2. P0/P1 或语义/cache 改动引入独立只读审查与原文存档；「完成」必须含语义契约影响说明 + claim ledger 更新 + 真实语料执行（或明确标 unverified）。
3. 验收：分层门禁生效；至少一次独立审查产物存档；完成判定清单可执行。

## 3. 全局约束

- 每阶段结束：全量 pytest、`git diff --check`、更新本文件执行记录；不自动 commit/push。
- 任何新行为必须有测试；任何状态/形状变化必须同步本计划与 README 对应段落。
- 遇真实语料不可得（Ibex/OpenTitan）时，明确标 `unverified`，不得用 synthetic 结果冒充 real-corpus。
- 若阶段内发现评审误判，先在本计划记录更正（P16），再改代码。

## 4. 执行记录

（每阶段完成后追加：日期、commit（如有）、改动文件、测试结果、遗留问题。）

- 2026-12-06：计划创建，来源 `AGENT_PATTERN_REVIEW_2026-12-06.md`。
- 2026-12-06 **C0 完成**：
  - 用户选择「一次性切换」JSON envelope 兼容策略。
  - 新增 `navisv/contracts.py`：`SCHEMA_VERSION='1.0'`、封闭 `ERROR_CODES` / `STATUSES`、`make_envelope()`。
  - `navisv/graph/signal_errors.py` 改用契约常量，`to_dict()` 输出 `error_code/error/query/status/candidates`，CLI 错误路径直接复用。
  - `cli.py` 新增 `format_cli_json()` 作为唯一 JSON 出口（26 处裸 `json.dumps` 全部收口）；文件输出也包 envelope。
  - 新增 `docs/command_surface_baseline.json`（29 个命令）+ `scripts/check_command_surface.py` 棘轮门禁（命令集合变化、JSON 出口唯一性、契约常量存在）。
  - 新增 `tests/test_contract_envelope.py`（11 个测试：封闭词汇、envelope 字段、状态提升、异常 to_dict、单一序列化出口、门禁通过性）。
  - 相关回归：`test_signal_resolution.py` 改读 `errors[0].candidates`，`test_single_unit.py` 改读 `result.*`。
  - 验证：`test_contract_envelope.py + test_signal_resolution.py + test_single_unit.py` → 58 passed；全量 → **723 passed**；`git diff --check` 干净；端到端 `--json check` 与 `--json fanin-cone <未知信号>` envelope/rc 正确。
  - 遗留：`[cache HIT]` 日志仍打印到 stdout（旧行为，测试已兼容），C1/C6 再决定是否移到 stderr；rc 与业务结果仍未统一（C1）；未 commit / 未 push。
- 2026-12-06 **C1 完成**：
  - `contracts.exit_code_for()` 定义唯一 rc 映射：envelope.ok=true → 0，false → 1；封闭例外清单当前为空。
  - `cli.main()` 捕获全部 handler 返回值（29 个分发分支），统一包装后按 `exit_code_for()` 退出；`__main__` 改为 `sys.exit(main())`。
  - 新增 `report_failure()`：stderr 文本 + `--json` envelope 双通道；工具缺失改用 `E_TOOL_UNAVAILABLE`，其他结构化失败用 `E_HANDLER_FAILED`。替换所有 `check_tools()` 失败分支及 ConstraintGraph/CovergroupAnalyzer 未构建、filelist 二选一等分支。
  - 修复 `SlangDriver.compile_check()`：slang 非零返回但 diagnostics 为空（如文件不存在）不再误判成功，补充 stderr 为错误证据。
  - 新增/更新测试：`test_contract_envelope.py` 增至 20 个测试（exit_code 映射、缺失文件 ×5 命令矩阵、工具缺失、成功路径）；`test_single_unit.py` 的编译失败断言改为 rc=1/ok=false。
  - 验证：契约测试 20 passed；全量 **732 passed**；`git diff --check` 干净；端到端缺失文件、工具缺失、未知信号均 rc=1 且 envelope.ok=false。
  - 行为变化：`navisv check` 遇到编译错误现在 rc=1（此前 rc=0），属于 P8 要求的可观察失败。
  - 遗留：hybrid 例外清单为空，若后续出现「部分失败仍 rc=0」需求必须显式改契约；未 commit / 未 push。
- 2026-12-06 **C2 完成**：
  - `DesignGraph` 新增 `degraded` / `degradation_reason`；降级图上的信号解析返回 `unknown` 而非 `not_found`，strict 查询抛 `SignalAnalysisUnavailableError`（`E_TOOL_UNAVAILABLE`）。`DesignDriver` 空图路径显式标记降级。
  - 新增 `get_fanin_cone_explain()` / `get_fanout_cone_explain()`：work budget 默认 10000，深度/预算截断返回 `truncated` + `truncation_reason` + `coverage`；旧 `*_cone()` 仍返回集合。CLI `fanin-cone` 把截断信息放进 envelope.scope，文本警告走 stderr。
  - `RiskReport` 新增 `degraded` / `degradation_reasons`；centrality 异常不再静默置空；上游图降级也会传播；`export_risk_json()` 输出这些字段。
  - `PathTracer` 无 netlist driver 时状态从 `not_found` 改为 `unknown`；路径结果增加 `source`（graph / netlist-fallback / none / unavailable），fallback 不再完全隐身。
  - `SVAAligner` 暴露 `sampling_metadata()`；`sva-align --json` 输出抽样口径与降级原因，SVA parser 缺失时 `status=unknown` + `E_TOOL_UNAVAILABLE`（rc=1），不再把「没 parser」伪装成「未覆盖」。
  - 新增 `tests/test_contract_c2.py`（11 个测试：四态、深度/预算截断、legacy API、路径 unknown、risk 降级传播、抽样元数据）。
  - 验证：C2 测试 11 passed；全量 **743 passed**；`git diff --check` 干净；端到端 `--json fanin-cone` 的 scope 与 `--json risk` 的 degraded 字段正常。
  - 遗留：`verify-map` 的启发式覆盖判断（名称猜测）仍会把 hint 当结论，留 C4；`[cache HIT]` 日志仍污染 stdout，留 C6；未 commit / 未 push。
- 2026-12-06 **C3 完成**：
  - 新增 `capabilities` 子命令：`capabilities --json` 输出从 `docs/command_surface_baseline.json` 生成的命令清单、封闭错误码/状态集合、显式不支持项；`capabilities <op>` 可查单个 op。
  - 不支持项集合 `UNSUPPORTED_OPS`：`auto-discover` / `slang-arg-passthrough` / `incremental-build` / `real-corpus-ibex`，请求时返回 `E_UNSUPPORTED_OP` + rc=1；未知 op 返回 `E_INVALID_REQUEST`。
  - 命令面基线加入 `capabilities`，棘轮门禁继续通过。
  - 新增 `docs/KNOWN_LIMITATIONS.md`：逐条写清「输入 → 输出/错误」，覆盖跨文件宏、信号匹配、有界枚举、risk 降级、SVA 抽样、输出路径、真实语料证据。
  - 新增 `tests/test_capabilities.py`（7 个测试：manifest 形状、不支持/未知 op、单 op 查询、基线与门禁一致性、限制文档）。
  - 验证：C3 测试 7 passed；全量 **750 passed**；`git diff --check` 干净；端到端 `capabilities --json` 与 `capabilities auto-discover` 行为正确。
  - 遗留：写操作隔离与 `-o` 覆盖校验留 C5；未 commit / 未 push。
- 2026-12-06 **C4 完成**：
  - `DesignGraph._resolve_signal_for_query()` 在 `strict=False` 时也先走 `resolve_path_alias()`，旧 id 在默认 API 中不再被当新信号；`top.top.q` 可查到 `top.q`。
  - `_find_condition_key()` 新增 `strict=True`：多匹配抛 `AmbiguousSignalError` 并带候选；`get_all_conditions(strict=...)` 暴露该能力，默认兼容旧的最短匹配。
  - `contracts.py` 新增边语义常量 `CLOCK_EDGE_KINDS` / `RESET_EDGE_KINDS` / `TIMING_EDGE_KINDS` / `DATA_EDGE_EXCLUDED`；`risk_analyzer.py` 全部改为引用常量，不再硬编码 `PosEdge/NegEdge`。
  - `export_risk_dot/mermaid` 去重：`risk_analyzer` 版改名 `*_from_report`，`graphviz_exporter` 保留 `export_risk_dot/mermaid`；CLI 调用同步。
  - 尝试把 `ElkExporter.filter_clock_reset` 默认值改为 True 以与 CLI 对齐，导致 16 个可视化测试失败（既有语义依赖默认 False），**已回退**；CLI 仍显式传参，用户可见口径一致。
  - 新增 `tests/test_contract_c4.py`（9 个测试：alias 默认解析、条件歧义、边常量、导出函数去重、CLI risk 端到端）。
  - 验证：C4 测试 9 passed；全量 **759 passed**；`git diff --check` 干净。
  - **移入 C5 的遗留**：`verify-map` 按 coverpoint 名猜信号、`eco_analyzer._guess_module` 按文件名猜模块仍把 hint 当结论（P5）；`elk` 的 controlflow/modules 视图复用 dataflow 配置；这些与 C5 的口径/隔离改动同一片区，合并处理。未 commit / 未 push。
- 2026-12-07 **C5 完成**：
  - `-o` / `--dry-run` 同时支持「子命令前」与「子命令后」两种写法（子命令选项用 `default=argparse.SUPPRESS`，不覆盖顶层解析结果）；输出路径校验前置到参数解析之后、任何编译/建图之前，拒绝覆盖输入源文件/filelist 与白名单外扩展名。
  - `dot_export_metadata()` 把 `export_dg_dot` 的节点/边裁剪口径变成机器可读事实；`dot` / `mermaid --json` 的 `envelope.scope` 输出 `mode=bounded-view` / `truncated` / `truncation_reason` / `coverage`，文本模式在 stderr 告警；两处遗留的裸 `json.dumps` 收口到 `format_cli_json()`，棘轮门禁恢复通过。
  - `path` 结果的 `mode` 收敛为封闭集合 `PATH_MODES`（`structural` / `data` / `none` / `unknown`），`source` 标明证据来源；`trace_path()` 成功路径也补齐口径。
  - hint≠conclusion：`verify_mapper.SignalVerifyStatus` 新增 `coverage_mode` / `coverage_hint`，名称命中标记 `name-heuristic`；`eco_analyzer.Change.module_guessed` 标记文件名猜测；`elk --view controlflow/modules` 输出 `properties.view_semantics='dataflow-reuse: ...'`。
  - 新增 `tests/test_contract_c5.py`（12 个测试：path mode、视图 coverage、输出路径拒绝、dry-run、只读目录运行时指纹、hint 字段、ELK 口径声明）。
  - 文档同步：`README.md`（C5 段落 + 771 passed）、`docs/KNOWN_LIMITATIONS.md`（第 6–10 条改写为可观察口径）。
  - 验证：C5 测试 12 passed；全量 **771 passed**；`git diff --check` 干净。
  - 修复过程中发现并更正：C5 初版把 `-o` 只注册在顶层 parser，导致 `navisv dot design.sv -o out.dot` 报 argparse 错误（rc=2）；测试侧 JSON 解析按行解码多行 envelope 失败，已改为从首个 `{` 整体解码。
  - 遗留：`[cache HIT]` 仍打印到 stdout（留 C6）；`verify-map` 的 `has_coverage` 保留旧语义，靠 `coverage_mode` 区分（避免破坏既有消费者）；未 commit / 未 push。
- 2026-12-07 **C6 完成**：
  - `format_cli_json()` 增加 `sort_keys=True` 与 `_json_default()`：集合/冻集合进入 JSON 直接抛 `TypeError`，杜绝 `str(set)` 把 hash 顺序泄进输出；`cli.py` / `design_graph.py` / `temporal_analyzer.py` / `sva_aligner.py` / examples / 两个 driver 的 `defines/params` 全部改为显式排序。
  - `CacheManager` 的 source key / cache key 改为**文件字节内容 + include 目录头文件内容**（`navisv-cache-v2:`），不再使用 `st_mtime/st_size`；`touch` 不再误判 MISS，同长度内容变更不再误判 HIT；DB 里的 files/include_dirs/defines 也排序写入。`DesignDriver` 的 7 处 `[cache ...]` 日志移到 stderr（含变动的耗时），`--json` 的 stdout 现在是纯 envelope。
  - 新增 `navisv/graph_fingerprint.py`（规范化序列化 + sha256）、`scripts/check_graph_fingerprint.py`（有退出码的基线门禁）、`docs/graph_fingerprint_baseline.json`（合成参考图指纹 `c9198678…`）。
  - 新增 `docs/CLAIMS.md`：17 条 README/文档数字宣称逐条登记证据等级（fixture/snapshot/runtime/real-corpus/unverified）、复现命令与状态；OpenTitan 规模数字明确标 `unverified as real-corpus`。
  - stale 文档修正：`FIX_PLAN` 抬头与各节补「历史快照」状态更正（F0–F4 已推送 `950535f..7ccac01`）、`STATUS_AUDIT` / `GITHUB_ISSUE_DRAFTS` 同步；`REVIEW.md` 把「多文件 0 节点」的推测归因改写成实测根因（编译单元语义 + `--single-unit` + filelist）并标注旧测试数是历史基线；README 修掉 `opentitan_example.py`、759 残留、4 种视图/10 个选项、6 个负载/5 跳等与实测矛盾的数字；补齐缺失的 `examples/e2e_rtl_to_coverage.sv` 并用 `navisv check` + 示例脚本实跑验证。
  - 新增 `tests/test_contract_c6.py`（14 个测试：JSON 拒绝无序容器、key 规范化、不同 `PYTHONHASHSEED` 下 `registers`/`dot --json` 逐字节一致、缓存内容 hash 四场景、指纹插入顺序/集合归一化/语义变更/基线路由、CLAIMS 表结构、stale 引用消失）。
  - 验证：C6 测试 14 passed；全量 **785 passed**；`git diff --check` 干净；`scripts/check_graph_fingerprint.py` rc=0。
  - 遗留：真实语料（Ibex/OpenTitan）确定性仍未复测，CLAIMS 标 `unverified`；`docs/FIX_PLAN` 内部各节仍保留当时的「未 commit/push」原句（已在抬头更正为历史快照，不篡改执行记录）；未 commit / 未 push。
- 2026-12-07 **C7 完成**：
  - 新增 `navisv/validators.py`：三个检查器（`signal-resolution` / `graph-health` / `f4-cleanup`）都带显式 `enabled` mutation seam 与 `NAVISV_DISABLE_VALIDATORS` 环境开关；另有三套**独立实现**的 oracle（暴力叶子名枚举 / 字符串切分 / 正则扫描），不复用被检逻辑。
  - 新增 `scripts/check_contract_invariants.py`：`--mode repo`（仓库不变量）、`--mode self-test`（对每个检查器跑 true-positive / true-negative / mutation / independent-oracle，任一期望不满足即 rc=1）、`--mode assert-status`（供 pytest 跨进程断言）。
  - 关键机械性质：`NAVISV_DISABLE_VALIDATORS=<check> python scripts/check_contract_invariants.py --mode self-test` **必须 rc=1**；关闭检查后 true-positive 不再变红即判定门禁失效。
  - `scripts/probe_graph_health.py` 升级为可阻断门禁：新增 `--gate`，重复段 id / 悬空边符号时输出 `status=fail` + `violations` 并 rc=1；诊断模式行为不变。
  - 新增 `scripts/check_all.py`：统一跑 4 个门禁（命令面棘轮、图指纹基线、不变量 repo、不变量 self-test），任一失败 rc=1。
  - 新增 `.github/workflows/contract-gate.yml`：`gates` job 无需 slang，跑 `check_all.py` + 三个 mutation 必须变红 + C7 单测；`full-tests` job 仅在 slang/netlist 二进制可用时跑全量 pytest，否则显式 warning 并记录 `unverified`（不伪造通过）。
  - **门禁发现的真实误判并修正**：C7 初版把 `._signal_conditions` 一律视为私有旁路，误报 `PathTracer.self._signal_conditions`（那是 PathTracer 自己的属性，不是 DesignGraph 私有访问）。已按 `tests/test_f4_cleanup.py` 的原始口径拆成 A 组 dot-access 与 B 组 name-mangled 两组规则。
  - 新增 `tests/test_contract_c7.py`（12 个测试：repo/self-test/统一门禁、TP/TN 矩阵、三个 mutation 必须变红、oracle 在检查器关闭时仍检出、probe gate 退出码、CI 接线）。
  - 验证：C7 测试 12 passed；全量 **797 passed**；`scripts/check_all.py` rc=0；`git diff --check` 干净。
  - 遗留：CI 的 `full-tests` 在公共 runner 上因缺 slang 会跳过，真实语料/跨工具链确定性仍标 `unverified`；未 commit / 未 push。
- 2026-12-07 **C8 完成**：
  - 新增 `docs/command_tiers.json` + `navisv/command_tiers.py`：30 条命令逐条登记到封闭层级
    `core / view / exp / dev / out`；`validate_tiers()` 校验命令集合一致、层级定义完整、无未知层级。
  - `cli.py` 新增全局 `--allow-experimental`；运行时对未登记命令返回 `E_INVALID_REQUEST` + rc=1，
    对 `exp` 层命令默认返回 `E_UNSUPPORTED_OP` + rc=1。`capabilities --json` 输出
    `command_tiers` / `tier_definitions` / `tiers`。`scripts/check_command_surface.py` 增加分层覆盖校验。
  - 独立审查：由独立只读子代理对 C0–C7 工作区改动重新推导，产物
    `docs/INDEPENDENT_REVIEW_2026-12-07.md` 存档逐字原文摘录与编号发现；
    审查指出的 F4 检查器过宽匹配已在 C7 修正（见 C7 记录）。
  - 完成契约：`docs/COMPLETION_CHECKLIST.md`（6 组可勾选项）、
    `docs/COMPLETION_RECORD_2026-12-07.md`（语义契约影响说明 / 测试结果 / 门禁结果 /
    证据台账 / 真实语料 unverified / 独立审查 / 发布状态）、
    `scripts/check_completion.py`（可执行门禁，缺任一条件 rc=1）。
  - CI 接线：`.github/workflows/contract-gate.yml` 增加 `check_completion.py` 步骤，
    无 slang 的 `gates` job 跑 C7+C8 单测；全量 pytest 仅在工具链可用时执行并显式记录 unverified。
  - 新增 `tests/test_contract_c8.py`（14 个测试：分层覆盖、门禁拒绝缺层/未知层、
    capabilities 暴露、运行时未登记/exp 隔离、独立审查存档、完成记录与完成门禁，
    以及独立审查 P1/P2 整改的机械回归）。
  - 验证：C8 测试 14 passed；全量 **811 passed**；`check_all.py` / `check_completion.py` rc=0；
    `git diff --check` 干净。
  - 遗留：全部 C0–C8 改动**未 commit / 未 push**；真实语料与跨工具链确定性仍标 `unverified`；
    7 条 issue 仅为本地草稿。是否提交/推送由用户决定（计划全局约束：不自动 commit/push）。

  - **独立审查闭环（C8 补记）**：独立只读审查判定「存在 P1 阻断项，不建议合入」；F1（审查存档缺失）、F2（`run_ast --json` 裸打印 AST JSON）、F3（4 条命令缺 `--json` 分支）及 F4–F10 的 P2 观察全部修复并在 `docs/INDEPENDENT_REVIEW_2026-12-07.md` 末尾登记处置；修复后 `check_completion.py` rc=0、全量 **811 passed**、C8 测试增至 14 个。

### 发布状态更正（2026-12-07，推送后）

上文 C0–C8 各阶段记录末尾的「未 commit / 未 push」以及第 9 节「是否提交/推送由用户决定」，
都是**执行当时的快照**，不是当前状态。用户于 2026-12-07 确认推送后，全部改动已分
3 个 commit 推到 `origin/main`，范围 `2b2ab4c..b690362`：

| commit | 内容 |
|--------|------|
| `3449e18` | C0–C8 契约化实现 + 运行时注册表/基线数据 |
| `8789a93` | 评审、修复计划、证据台账、完成存档与 README 同步 |
| `b690362` | 机械门禁脚本、CI workflow、C0–C8 回归测试 |

推送前验收：全量 `811 passed`，`check_all.py` / `check_completion.py` rc=0，
`git diff --check` 干净。此处保留各阶段原句，不篡改执行记录（C6/P16 约定）。
主体推送后另有「发布状态同步」与「CI 环境无关性修复」两类 commit，不改变功能内容，
完整范围以 `git log 2b2ab4c..origin/main` 为准（CI 首轮失败与修复见完成记录）。
仍然开放：真实语料与跨工具链确定性 `unverified`、7 条 issue 仅为本地草稿。
