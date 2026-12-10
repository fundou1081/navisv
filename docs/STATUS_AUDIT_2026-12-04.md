# navisv 状态体检报告

> 日期：2026-12-04
> 范围：`ISSUES.md`、`FEATURE_PLAN.md`、`REVIEW.md`、`docs/ISSUES_AND_REQS.md`、`docs/NEXT_PLAN.md` 中记录的 issue 与增强项
> 方式：静态代码审计 + 本地测试基线，未修改任何代码，未提交、未 push
> 仓库：`fundou1081/navisv`，本地路径 `/Users/fundou/WorkBuddy/navisv_issue/navisv`

---

## 0. 结论摘要

1. **GitHub Issues 为空**。项目所有 issue 都写在 Markdown 文档里，且文档状态严重过时：同一功能在 `FEATURE_PLAN.md` 中同时出现「✅ 已完成」和「待做」。
2. **真正待做的核心问题**集中在三类：
   - 实例 / 结构解析：Issue-B（R-1 实例节点）、parameter 提取、generate、跨实例与接口连接、struct/typedef
   - 建边保真度：Issue-H/R-6（内部 Net 节点）、R-3（ContinuousAssign 直接建边）、R-8（组合逻辑驱动补全）
   - 工程化：增量构建、信号名模糊匹配、CoverGroup 关联信号覆盖、测试基础设施
3. **很多「待做」其实已经实现**：CDC、clock-stats、batch-trace、timing、eco、DOT/ELK 可视化、uncertain 节点标注、条件覆盖率等，代码和 CLI 命令都在。
4. **部分 issue 无法在当前环境判定**（Issue-M/N/D/L）：它们依赖真实开源设计（serv_decode、darkriscv、CVA6 等）跑 slang 生成图，仓库里没有这些设计样本；不能仅凭文档下结论。
5. **测试基线**：635 个测试，602 通过、2 失败、31 错误。**全部 33 个失败/错误来自同一个环境原因**——测试硬编码了 `/tmp/UART-Implementation/...`，该目录在本机不存在；不是代码回归。详见第 1 节。

---

## 1. 测试与环境基线

| 项目 | 结果 |
|------|------|
| Python | 3.13.12（WorkBuddy 自带 python 无 pytest）；实际使用 `/usr/bin/python3` + pytest 8.4.2 |
| slang | `/Users/fundou/my_dv_proj/slang/slang`（存在，不在 PATH；`config.py` 默认路径可用） |
| slang-netlist | `/Users/fundou/my_dv_proj/slang-netlist/build/tools/driver/slang-netlist`（存在，`config.py` 默认路径可用） |
| 测试总数 | 635（16 个测试文件） |
| 基线结果 | **602 passed, 2 failed, 31 errors**（17 秒） |
| 失败原因 | `tests/test_navisv.py:32-34` 硬编码 `/tmp/UART-Implementation/...`，目录不存在 → `NetlistDriverError: ... No such file or directory` |
| 影响范围 | `tests/test_navisv.py` 与 `tests/test_sva_parser.py` 中依赖 UART fixture 的用例 |
| 结论 | 环境问题，**不是 navisv 代码 bug**；但测试硬编码路径本身是 REVIEW.md P1-5 的未修复项 |

> 注意：`REVIEW.md` 声称「测试路径可配置」已修复（用 `pytest.fixture` + `tmp_path`），但 `tests/conftest.py` 中的 fixture 并未被这些用例使用，`tests/test_navisv.py:32-34` 的硬编码路径仍在。

---

## 2. 逐项状态核对

### 2.1 结构解析类

| Issue / 需求 | 判定 | 代码证据 | 缺口 |
|--------------|------|----------|------|
| Issue-B / R-1 实例节点解析 | **部分实现** | `navisv/parsers/ast_parser.py:194,216-223` 能找到 `kind == 'Instance'` 节点；`navisv/graph/graph_builder.py:79-92` 只建 Port/State 节点 | AST 层能找到实例，但图构建层没有把它们变成节点；顶层节点数仍远少于实际 |
| Issue-G / R-5 parameter 值提取 | **真待做** | `navisv/`、`tests/` 中无 parameter 值提取实现（仅文档提及） | 需要提取 SV parameter 定义和实例覆盖值 |
| Issue-J / R-7 generate 语句处理 | **真待做** | `navisv/` 中无 Generate / 条件实例化处理 | generate 分支在图中完全不可见 |
| R-9 跨实例信号追踪 | **真待做** | `navisv/graph/design_graph.py` 无跨实例端口映射；跨模块仅靠 netlist 展平 | 需先完成 R-1，再建立实例端口 ↔ 顶层信号映射 |
| R-10 struct / typedef 支持 | **真待做** | 仅 `docs/ISSUES_AND_REQS.md:145-149` 提及 | 结构体成员信号未被建模 |
| ISSUES.md #5 接口跨模块连接 | **真待做** | 代码中无 InterfaceDef / Modport 节点构建 | modport 信息提取后未建立跨模块边 |
| ISSUES.md #10 Interface 内部信号追踪 | **真待做** | `graph_builder.py:79-92` 只建 Port/State | Interface 内部信号不进图 |

### 2.2 建边 / 驱动关系类

| Issue / 需求 | 判定 | 代码证据 | 缺口 |
|--------------|------|----------|------|
| Issue-C getDrivers self-loop | **已解决** | `navisv/parsers/netlist_parser.py:49-62` 用 PathFinder fallback；`graph_builder.py:213` 过滤自环 | 无 |
| Issue-M PathFinder 边数减少 | **无法验证** | 无静态 fallback 代码；需真实设计跑 slang | 缺 serv_decode 设计样本与预期边列表；文档称 17→3 |
| Issue-N 多节点设计无边 | **无法验证** | 同上 | 缺 darkriscv / tiny-gpu 样本 |
| Issue-D 全 Input 端口无法建边 | **无法验证** | 同上 | 缺 bs_mult 样本 |
| Issue-L CVA6 可见节点极少 | **无法验证** | 同上 | 缺 CVA6 样本 |
| Issue-E / Issue-F 信号缺驱动边 | **无法验证** | 同上 | 缺 serv_alu / serv_decode 样本 |
| Issue-H / R-6 内部 Net 信号节点 | **真待做** | `graph_builder.py:79-92` 只建 Port/State | 内部 net 不作为节点，驱动关系不完整 |
| R-8 组合逻辑驱动补全 | **部分实现** | `navisv/graph/condition_annotator.py:147-201,235-251` 处理了条件分支与拼接表达式 | 通用组合逻辑驱动补全未验证 |
| R-3 ContinuousAssign 直接建边 | **真待做** | `navisv/` 中无 ContinuousAssign 直接建边；`slang_driver.py:134` 虽请求 AST，但项目未用它提取驱动边 | 绕过 PathFinder、直接从 slang AST 建边 |
| ISSUES.md P0 #1 拼接表达式依赖 | **已解决** | `condition_annotator.py:84,147-201` | 无 |
| ISSUES.md P0 #2 中间节点断链 | **已解决** | `condition_annotator.py:235-251`、`graph_builder.py:167-211` | 无 |

### 2.3 功能计划类

#### CLI 命令（15 个均真实可用）

`cdc`、`clock-stats`、`batch-trace`、`timing`、`eco`、`dot`、`mermaid`、`elk`、`coverage`、`cg-list`、`cg-check`、`cg-quality`、`verify-map`、`risk`、`cache` 都具备「注册 → 分发 → handler → 底层分析器」完整链路，不是空壳。已发现的缺口：

| 命令 | 判定 | 代码证据 | 缺口 |
|------|------|----------|------|
| cdc | 已实现（带缺口） | `cli.py:526,612-614` → `cdc_analyzer.py:203` | `cdc_analyzer.py:219` 忽略 `--filelist`，且传了嵌套 list；搜索深度硬编码为 10（`:130,171`） |
| clock-stats | 已实现（带缺口） | `cli.py:535,615-617` → `clock_stats.py:74` | `clock_stats.py:86` 忽略 `--filelist`；复位用 `NegEdge` 近似，未覆盖异步复位语义 |
| eco | 已实现（带缺口） | `cli.py:543,618-620` → `eco_analyzer.py:340` | `cli.py:544` 的 file / `--filelist` 未被 handler 使用，实际输入走 `--diff` / `--before`+`--after` |
| mermaid | 已实现（带缺口） | `cli.py:403,590-591` → `:915` | `cli.py:936-942` 未传 `cluster_depth` / `no_legend`，但 `:948-950` 打印称已应用 |
| 其余 11 个 | 已实现 | 见命令注册行与对应 analyzer | 无 |

#### NEXT_PLAN 六项

| 项 | 判定 | 代码证据 | 缺口 |
|----|------|----------|------|
| ① uncertain 节点虚线/灰色标注 | **已实现** | `graphviz_exporter.py:356-361`；`elk_viewer.css:268-286`；`elk_exporter.py:338-366` | DOT 用橙色双八边形 + `?`，非虚线灰；ELK 有虚线灰但无 `?`；Mermaid 无标注 |
| ② 时钟/复位扇出统计 | **已实现** | `clock_stats.py:33-71,115-138` | `--filelist` 失效；复位语义仅近似 |
| ③ CDC 路径列表 | **已实现** | `cdc_analyzer.py:45-198,252-303` | 同 ② 的 filelist 问题；深度硬编码 10 |
| ④ 跨模块路径标注 | **已实现（2026-12-10 P2-1 补齐）** | `graphviz_exporter.py` / `elk_exporter.py` / `elk_viewer.js` / `render_svg.py`；`path_utils.is_cross_module` | 无遗留；三视图虚线一致 |
| ⑤ 约束 → Covergroup 代码生成 | **真待做** | `conditions_to_coverage_suggestions` 全仓不存在；`covergroup_analyzer.py:394,449,456,465,486,494` 只有文本建议 | 需从零实现可粘贴的 covergroup 代码 |
| ⑥ 边层级标注 | **真待做** | 边标签仅 condition/timing 语义（`graphviz_exporter.py:387`、`elk_exporter.py:425-438`） | 图上边无跳数/路径深度标签 |

#### FEATURE_PLAN / ISSUES 其它增强项

| 项 | 判定 | 代码证据 | 缺口 |
|----|------|----------|------|
| 条件覆盖率 | **已实现** | `coverage_analyzer.py:22,152`；`design_graph.py:841-849`；`cli.py:383` | 无 |
| 多信号批量分析 API | **已实现（带缺口）** | `design_graph.py:734`；`path_tracer.py:172`；`cli.py:668` | 计划要求「并行处理加速」，实际 `design_graph.py:766` 为串行循环 |
| Timing Report Generator | **已实现** | `design_graph.py:832`；`path_tracer.py:653`；`cli.py:716,731` | 无 |
| DOT 导出 | **已实现** | `design_graph.py:851`；`cli.py:860` | 无 |
| 错误模型 `{result,status,error}` | **部分实现** | `path_tracer.py:142-160,295` | status 三值齐全，但**没有 `result` 键**；实际返回 `{from,to,success,status,error,path,summary}` |
| 增量构建 | **部分实现（整图级缓存）** | `cache_manager.py:5,111-149`（MD5 key）；`design_driver.py:143-161,200` | 命中缓存直接加载 pickle 并跳过 slang；不是细粒度「只重建变化部分」 |
| 信号名模糊匹配 | **部分实现** | `design_graph.py:110-119,140-149,431-432,548-560,1047` 用 `fnmatch` 支持 `*`/`?` | 大小写不敏感未实现（Unix 下 `fnmatch` 大小写敏感） |
| 多文件自动发现 | **真待做（被主动删除）** | `design_driver.py:64-66` 明确注释 `_auto_discover_files 已删除`；git `6f56dd7` | 现方案是显式 `--filelist`（`slang_driver.py:342-366`），不是 include 解析 + 递归扫描 |
| CoverGroup 关联信号覆盖 | **真待做** | `covergroup_analyzer.py:25` 构造只接 `constraint_graph`，无 `design_graph`；无 `related_signal_check` | 需引入 DesignGraph 并实现联合覆盖检查 |

### 2.4 Code Review 遗留项

| 项目 | 判定 | 代码证据 | 缺口 |
|------|------|----------|------|
| P0-1 `_signal_conditions` 封装 | **部分实现** | `design_graph.py:24,113` 改为 `__signal_conditions`；`design_graph.py:115` 提供 `get_signal_conditions()` | 顶层消费方仍直接用 `dg._graph_builder._signal_conditions`（`cli.py:1004,1018,1030,1042,1091,1201` 等），绕过封装 |
| P0-2 多文件编译 0 节点 | **已实现** | `slang_driver.py:63-87` 生成临时 filelist 调 `slang -F`；`design_driver.py:140-153` 接入 | 本环境因缺 UART fixture 无法端到端验证 |
| P1-3 路径精确匹配 | **部分实现** | `design_graph.py` 有 `_find_condition_key()` 与 `resolve_signal_path()` | `graph_builder.py:114-120`、`graphviz_exporter.py:82`、`elk_exporter.py:575` 仍有 `signal in path` 式模糊匹配 |
| P1-4 错误处理吞异常 | **已实现** | `slang_driver.py:155,187,225` 用 `logger.warning`；`slang_driver.py:196-203` 返回 `parse_error` 字段 | 仍有宽泛 `except Exception`，但不再静默吞掉 |
| P1-5 测试硬编码路径 | **真待做** | `tests/test_navisv.py:32-34` 硬编码 `/tmp/UART-Implementation`，被 8 处引用 | `tests/conftest.py` 的 fixture 未被使用；这是本次 33 个失败/错误的根因 |
| P2 公共方法类型注解 | **真待做** | 16 个源文件中仅 6 个有函数签名注解；无 mypy 配置 | 需从公共 API 起补注解 |

---

## 3. 文档冲突清单

| 文档位置 | 写的状态 | 实际状态 |
|----------|----------|----------|
| `FEATURE_PLAN.md:266,270` vs `:354,358` | 条件覆盖率 / DOT 导出「待做」↔「✅ 已完成」 | 同一文件自相矛盾；实际均已实现 |
| `FEATURE_PLAN.md:271-276,359-364` vs `:333-341` | APB PRDATA / FSM / 组合逻辑出边 / 条件分支可视化 / CDC 标注 / 路径置信度「待做」↔「[x] ✅」 | 同一文件第二组自相矛盾；需按代码统一 |
| `docs/NEXT_PLAN.md:24,56,118` | uncertain 节点「❌ confidence 不显示 / P1 任务」 | 最新提交 `950535f` 已实现 ELK 虚线灰标注 |
| `docs/NEXT_PLAN.md:30,116` | CDC 路径列表「⚠️ 不完整 / ❌」 | `cdc` 命令与 `cdc_analyzer.py` 已实现（但 filelist 失效） |
| `docs/NEXT_PLAN.md:32,117` | 时钟扇出统计「❌ 只有拓扑 / ❌」 | `clock-stats` 已实现（但 filelist 失效） |
| `docs/NEXT_PLAN.md:40,119` | 跨模块路径标注「⚠️」 | DOT 已实现，ELK/Mermaid 未实现 → 部分实现 |
| `docs/NEXT_PLAN.md:48` | 声称已有 `conditions_to_coverage_suggestions` | 全仓不存在该函数，文档描述虚构 |
| `FEATURE_PLAN.md:20-23`、`ISSUES.md:43-45`、`REVIEW.md:139-143,186-188` | 「每次 build() 从零解析 / 不支持增量」 | `cache_manager.py` + `design_driver.py` 已有整图级缓存 |
| `ISSUES.md:47-49` | 「信号名必须精确匹配」 | `design_graph.py` 已用 `fnmatch` 支持 `*` / `?` |
| `ISSUES.md:37-39`、`FEATURE_PLAN.md:25-28` | 「多文件自动发现：解析 include + 递归扫描」待做 | 代码在 `6f56dd7` 主动删除自动发现，改为显式 `--filelist`；需求本身仍未满足但方案已变 |
| `REVIEW.md:175-178` | 「测试路径可配置」✅ 已修复 | `tests/test_navisv.py:32-34` 仍硬编码 `/tmp/UART-Implementation`，本次测试 33 个失败/错误即由此产生 |
| `REVIEW.md:182-184` | 类型注解 TODO 未勾 | `design_graph.py` 42 个 def 中 39 个已有返回注解；`graph_builder.py` 27 个中 16 个 |

---

## 4. 优先级建议

| 优先级 | 事项 | 理由 |
|--------|------|------|
| **P0** | 修复测试基础设施：把 UART 样本纳入仓库或让 fixture 真正生效；缺依赖时 skip 而非 error | 当前 33/635 用例无法验证，任何后续改动都缺乏可靠回归保护；这是 REVIEW.md P1-5 的遗留项 |
| **P0** | 清理文档状态：按本报告统一 `FEATURE_PLAN.md` / `ISSUES.md` / `NEXT_PLAN.md` 的勾选 | 文档互相矛盾会误导后续 issue 分派 |
| **P1** | Issue-B / R-1 实例节点解析 | OpenChip QA 的 P0；是跨实例追踪（R-9）和大模块可见性（Issue-L）的前置 |
| **P1** | Issue-H / R-6 内部 Net 节点 + R-8 组合逻辑驱动 | 直接影响路径追踪完整率，且已有 ConditionAnnotator 可复用 |
| **P1** | 用真实设计复现 Issue-M/N/D/L | 这 4 项目前只是文档描述，缺样本无法判定；先补样本与基线边数再决定修不修 |
| **P1** | 修 CLI 已实现功能的缺口：`cdc` / `clock-stats` 忽略 `--filelist`、`eco` 忽略文件参数、`mermaid` 未透传参数 | 用户以为参数生效但实际被忽略，属于真 bug；改动小 |
| **P2** | R-5 parameter、R-7 generate、接口跨模块连接、R-10 struct/typedef | 结构语义增强，依赖 R-1 |
| **P2** | CoverGroup 关联信号覆盖、约束→Covergroup 代码生成、边层级标注 | 分析/可视化增强，当前文档已明确为待做 |
| **P2** | 大小写不敏感匹配、错误模型补 `result` 键、批量 API 并行化 | 小改动补齐计划语义 |
| **P2** | 重新决策多文件自动发现（现方案是显式 `--filelist`）与细粒度增量构建 | 整图缓存已存在，是否做细粒度增量需看实际 build 耗时 |
| **P3** | CLI 交互式模式、仿真波形集成、代码生成 | 远期规划 |

---

## 5. 本次变更

- 仅新增本报告 `docs/STATUS_AUDIT_2026-12-04.md`
- **未修改任何代码**，未创建 commit，未 push

> **状态更正（2026-12-07, C6）**：本审计本身未改代码（上文属实）；其后 F0–F4 的修复已推送到 `origin/main`（`950535f..7ccac01`）。
- 测试基线如第 1 节所述，报告本身不引入回归
