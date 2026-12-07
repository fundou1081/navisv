# navisv 评审：对照《Agent 面向工具的设计模式与规范》

- 评审日期：2026-12-06
- 评审依据：NAS `/FTP/agent工具设计模式与规范.pdf`（11 页，P1–P22，本地副本 `issue_reports/agent工具设计模式与规范.pdf`）
- 评审对象：`fundou1081/navisv` main，含 F0–F4 全部本地修复并已推送（最新 `2b2ab4c`）
- 方法：四路只读代码审计（A: P1–P6 / B: P7–P11 / C: P12–P17 / D: P18–P22），关键结论由主审逐条复核代码。
- **方法自身的限制（P20）**：本次评审由 AI 完成、无独立 oracle、无真实语料验证，因此本报告是「可复核的观察 + 推断」，不是认证结论。下表每条均给出 file:line，可直接复验。

## 1. 总体结论

**navisv 是一个「功能覆盖很强、agent 契约很弱」的工具。** 22 个模式中：**0 项完全满足、16 项部分满足、6 项缺失**。F0–F4 已经把「信号查询不静默猜、CLI 严格失败、canonical id、risk 双口径」做对了，这些正是 P14/P5/P12 的核心；但规范里的 MVP 层（P1 四态结果、P7 错误单源、P8 失败分层、P9 envelope、P4 capabilities）基本没有落地，验证与演化层（P18 反事实、P19 门禁、P22 指纹）几乎空白。

按文档的落地清单定位：navisv 目前处于「成长期前段」——有 712 个测试和较完整的功能面，但缺少让 agent 可以稳定消费输出的契约层。**712 passed 主要证明功能 regression，不证明语义正确**（P19）。

### 1.1 评级总表

| # | 模式 | 评级 | 一句话证据 |
|---|------|------|-----------|
| P1 | 四态结果 | 部分 | status 只有 `found/not_found/ambiguous`（`design_graph.py:148,155-202`）+ `uncertain`（`path_tracer.py:54`）；无 `unknown`，依赖缺失误报 not_found（`path_tracer.py:51-56`），深搜截断静默（`design_graph.py:455-536`） |
| P2 | 验证状态机 | 缺失 | 无 verified/contradicted/unknown；`verify_mapper.py:233` 靠 `cp_name.replace('cp_','')` 猜覆盖，`sva_aligner.py:242-263` 子串匹配即置 covered |
| P3 | 证据分级 + claim 台账 | 部分 | 无 CLAIMS.md；README 的 2290 节点绑本机路径（`README.md:619,675`），且 `README.md:683` 引用的 `examples/opentitan_example.py` 不存在 |
| P4 | 能力边界显式化 | 部分 | 无 `capabilities --json`；`tools` 不支持 json（`cli.py:315-331`）；`design_driver.py:335-347` 解析失败静默建空图 |
| P5 | hint ≠ conclusion | 部分 | 正面：`design_graph.py:169` 保留 query + resolved、`sva_aligner.py:73-82` 独立 suggestions；反面：`eco_analyzer.py:177-185` 猜测模块名直接写入 `Change.module` |
| P6 | 降级显式化 | 部分 | `path_tracer.py:137-144` 静默 fallback、`risk_analyzer.py:109-122` 三个 `except Exception` 置空 centrality 无标记 |
| P7 | 错误词汇单源 | 部分 | `signal_errors.py` 只有异常类；`not_found/found` 字面量散落 14 处；CLI 手工重建 payload（`cli.py:705-709`）而非复用 `to_dict()` |
| P8 | 失败语义分层 | 缺失 | `cli.py:637-694` 分发丢弃全部 handler 返回值；`{'success': False}`（`:161,190,239,720,...`）一律 rc=0，只有异常才 rc=1 |
| P9 | envelope + schema | 缺失 | 26 处裸 `json.dumps`，无 `ok/op/result/error/params`、无 schema_version、无 ratchet |
| P10 | 单一概念权威 | 部分 | `path_utils.py` 是规范化单源（好），但 `canonicalize_signal`（`design_graph.py:135-202`）与 `_find_condition_key`（`:654-718`）两套匹配；数据边定义在 `risk_analyzer`/`elk_exporter`/`cli`/`path_tracer` 各一套 |
| P11 | 确定性契约 | 缺失 | `cli.py:1201` 直接 `json.dumps(list(set))`；缓存 key 用 mtime+size（`cache_manager.py:113-149`）；无 byte-identical 测试 |
| P12 | 结论带口径 | 部分 | risk 已带 `scope_filter/graph_nodes`（`risk_analyzer.py:55-58`）；但 path 结果无 mode，DOT 截断静默（`graphviz_exporter.py:269-281`） |
| P13 | 词汇控制 | 部分 | 转换函数命名含方向（`path_utils.py:24,64`）；但 `export_risk_dot` 双实现（`risk_analyzer.py:616` vs `graphviz_exporter.py:412`），`bit_width` 元组/int 混用 |
| P14 | canonical identity | 部分 | CLI 严格解析 + 歧义候选（`cli.py:57-76,695-711`）做得好；但默认 API `strict=False` 绕过 alias（`design_graph.py:204-218`），`_find_condition_key` 多匹配静默取最短（`:668,677`） |
| P15 | 只读默认 | 部分 | 中间产物在临时目录、缓存在 `~/.cache`；但 `dot/mermaid/elk -o` 无覆盖校验（`cli.py:989-992,1039-1042,1122-1159`），可覆盖源文件 |
| P16 | 归因纪律 | 部分 | netlist 失败明确标注工具错误（`design_driver.py:302-311`，测试 `test_netlist_driver_error.py`）；但 `REVIEW.md:62-65,156-159` 旧归因未回填更正 |
| P17 | 分层承诺 | 缺失 | 全部子命令平铺注册（`cli.py:373-634`）+ if/elif 分发，无 core/view/exp 层、无注册表门禁 |
| P18 | 反事实四件套 | 部分 | 有 true-positive/true-negative（`test_signal_resolution.py:70-101`）；mutation 与独立 oracle 全仓零匹配 |
| P19 | 机械门禁 | 部分 | 无 CI、无 `check_*.py`；`test_navisv.py:50-59,391` 存在 smoke 断言与永真断言，`probe_graph_health.py` 只 print 不设门禁 |
| P20 | 审查独立性 | 部分 | 审查产物已存档，但 F0–F4 执行记录由实现者同批提交自写自证（`FIX_PLAN:217-309`），且 `:213,251,269,288,307` 仍写「未 commit / 未 push」，与已推送事实矛盾 |
| P21 | 完成契约 | 部分 | 代码+测试+文档齐备，但核心验收用 synthetic 代理，F1/F2/F3 自标「ibex 语料未复测」（`:253,271,290`）即勾选完成 |
| P22 | 重构指纹 | 缺失 | F3 大规模路径规范化无前后 canonical hash 对比；探针与改动同批落地，无基线落盘 |

## 2. 已经做对的部分（应保持）

1. **严格信号解析 + 候选返回（P14/P5）**：`cli.py:57-76` + `:695-711`，未知/歧义信号 stderr 输出真实候选、rc=1，不静默猜；API 默认兼容。
2. **canonical id 与 alias（P14）**：`navisv/path_utils.py:24-48` 单源规范化；`graph_builder.py:497-520` 合并节点、旧 id 存 `attributes.aliases`；`DesignGraph.resolve_path_alias()` 可查旧 id。
3. **risk 口径显式化（P12）**：F3 后 `risk` 默认统计全图，显式 `--module` 时同时打印全图与当前范围，`graph_nodes/graph_edges/scope_filter` 进入 JSON。
4. **工具错误归因（P16）**：netlist driver 缺失抛 `NetlistDriverError` 并注明是工具错误而非 navisv bug，且有独立测试。
5. **测试基础设施（P0 后）**：合成 UART fixture 替代 `/tmp` 硬编码；712 个测试形成较广的回归网。

## 3. 优先修复建议

### P0 — MVP 契约缺口（按依赖顺序做）

**R1. 失败语义分层（P8，最高优先级）**
- 现状：`main()` 的 `if/elif` 分发丢弃 handler 返回值（`cli.py:637-694`），`{'success': False}` 全部 rc=0；只有异常路径 rc=1（`cli.py:711`）。
- 动作：统一 handler 返回契约 `{ok, result, errors, status}`；`main()` 据此决定 rc；写一张「命令 × 失败输入 × rc × ok × status」矩阵测试，覆盖 operational failure / 业务未找到 / 部分失败三类。
- 验收：任意命令的 rc 与 JSON `ok` 不再矛盾；封闭例外清单入库并被测试锁定。

**R2. 四态结果 + 截断可观测（P1/P6）**
- 现状：`status` 无 `unknown`；解析失败建空图（`design_driver.py:335-347`）；`except Exception: bc = {}`（`risk_analyzer.py:109-122`）；深度截断静默。
- 动作：引入 `unknown` + `truncation_reason` + `coverage` 字段；遍历加显式 work budget；解析/依赖缺失返回结构化错误而非空图/空结果；所有 `except: pass` 的关键路径至少输出 degraded 标记。
- 验收：构造「无 netlist binary」「depth 截断」「 centrality 计算失败」三个场景，输出可区分且 rc 正确。

**R3. 统一 envelope + 错误码单源（P7/P9）**
- 现状：26 处 `json.dumps` 裸输出；状态字面量散落 14 处；CLI 手工重建错误 payload。
- 动作：新增零依赖 `errors.py`（封闭 `E_*` 常量 + status 常量），所有输出走 `{schema_version, ok, op, result, errors, params, scope}` envelope；CLI 复用异常 `to_dict()`；建立 command surface baseline 与 ratchet。
- 验收：契约测试锁定错误码集合与 envelope 形状；形状变更必须升 schema_version。

### P1 — 语义可信度

**R4. 能力边界机器可读（P4）**：新增 `capabilities --json`（从命令注册表生成），显式列出不支持的操作与结构化错误码；补 `KNOWN_LIMITATIONS.md`（什么输入 → 什么错误输出）。
**R5. canonical ID 全链路（P14/P10）**：默认 API 也走 alias 解析；`_find_condition_key` 多匹配改为返回歧义而不是 `min(..., key=len)`；合并 `canonicalize_signal` 与 `resolve_signal_path`，统一边策略常量。
**R6. 口径字段与只读安全（P12/P15/P13）**：path 结果加 `mode`；DOT 截断进 JSON；`export_risk_dot` 去重；`-o` 校验目标不是输入源文件并提供 dry-run；`bit_width` 统一类型。
**R7. 确定性与证据台账（P11/P3/P22/P16）**：所有 `set→list` 输出固定排序；双次构建 byte-identical 回归 + canonical graph hash 基线；`CLAIMS.md` 登记 README 的每个规模/覆盖宣称（证据等级+复现命令）；修正 stale 文档（FIX_PLAN 的「未 commit/push」、REVIEW 的旧归因、README 指向不存在的 `opentitan_example.py`）。

### P2 — 演化机制

**R8. 反事实 + 门禁（P18/P19）**：给验证器补 mutation 测试（关闭检查逻辑必须红）与独立 oracle；把 `probe_graph_health.py` 升级为有退出码的门禁；接 CI。
**R9. 分层与独立审查（P17/P20/P21）**：命令分层注册表 + 门禁；P0/P1 语义改动引入独立只读审查与原文存档；「完成」必须包含语义契约影响说明与真实语料执行（或明确标 unverified）。

## 4. 需要用户决策的点

- **真实语料**：Ibex / OpenTitan 语料不在本机，F1–F3 的核心验收一直是 synthetic 代理（P3/P21）。若继续，建议优先在语料环境跑 `scripts/probe_graph_health.py` 并把输出登记为 real-corpus 证据。
- **是否实施修复**：本报告只评审、未改代码。若按 P0 推进，建议先做 R1+R2（失败语义与结果模型），它们决定后续 envelope 的形状。
- **发布 issue**：P0/P1 的 9 项建议可拆为 GitHub issue；`docs/GITHUB_ISSUE_DRAFTS_2026-12-06.md` 已有 7 条旧草稿，可合并去重后再发布。

## 5. 与既有文档的关系

- 本文是 `docs/STATUS_AUDIT_2026-12-04.md`（issue 状态体检）的补充：那份看「功能做没做」，本文看「输出能不能被 agent 当事实消费」。
- F0–F4 的修复记录见 `docs/FIX_PLAN_2026-12-04.md` 第 10–14 节；本文指出的 P8/P9/P11 属于 F0–F4 未覆盖的契约层。

## 6. 闭环状态（2026-12-07 补记）

本评审的 R1–R9 已转化为 `docs/CONTRACT_FIX_PLAN_2026-12-06.md` 的 C0–C8 并全部执行完毕：

| 建议 | 阶段 | 状态 |
|------|------|------|
| R1 失败语义 | C0/C1 | ✅ |
| R2 四态与截断 | C2/C5 | ✅ |
| R3 envelope + 错误码 | C0 | ✅ |
| R4 能力边界 | C3 | ✅ |
| R5 canonical ID | C4 | ✅ |
| R6 口径与只读安全 | C5 | ✅ |
| R7 确定性与证据台账 | C6 | ✅ |
| R8 反事实与门禁 | C7 | ✅ |
| R9 分层与独立审查 | C8 | ✅ |

独立审查产物见 `docs/INDEPENDENT_REVIEW_2026-12-07.md`，完成判定见
`docs/COMPLETION_RECORD_2026-12-07.md` 与 `scripts/check_completion.py`。
第 4 节「真实语料」仍是唯一未闭环项，明确标记 `real-corpus: unverified`。

**发布状态（2026-12-07 补记）**：C0–C8 已分 3 个 commit 推送到 `origin/main`
（`3449e18` / `8789a93` / `b690362`，范围 `2b2ab4c..b690362`）。第 3 节 P20
对「FIX_PLAN 仍写未 commit/push」的批评记录的是评审当时的事实，已在
`docs/FIX_PLAN_2026-12-04.md` 抬头与本文件 C6 阶段更正为历史快照。
