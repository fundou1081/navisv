# navisv 架构评审与优化建议（2026-12-07）

> 范围：只读评审。三路独立勘察（分层与模块依赖 / 命令面与数据流 / 性能与演进成本），
> 加上对关键结论的实测核验。本报告**不修改任何代码**；所有优化均为建议，待确认后实施。
> 证据格式：`文件路径:行号`，均可在当前工作树核查。

## 0. 结论摘要

架构骨架是**扎实的**：单一 JSON 出口、统一 envelope、统一 rc 映射、命令分层注册表、
图指纹与反事实门禁，这些都是很多工具项目缺的。真正的问题不在"骨架没搭"，而在三类结构性欠账：

1. **契约有缺口**：`eco` 完全不走 envelope（实测 `--json` 失败时 stdout 为 0 字节）；
   `--format dot|mermaid` 与 `--json` 同时给出时裸输出图文本；graph 层反向依赖 cli。
2. **性能架构押错了层**：缓存已经覆盖最贵的 `DesignGraph`，但冷启动仍要跑
   `_add_edges` 的约 **16.75 亿次**线性边比较——这是数据结构问题，不是缓存问题。
3. **知识重复且口径易漂移**：信号路径解析 7+ 份、时钟域推断 4 份、
   handler 建图模板 21 份；文档宣称的三层架构与实际拓扑已经不符。

建议顺序：**先收口契约（阶段 1）→ 再修数据结构（阶段 2）→ 再治理依赖反向（阶段 3）→ 最后才谈大拆分（阶段 4）**。
前三阶段都是低到中风险、可机械验收；阶段 4 收益不确定，建议暂缓。

---

## 1. 架构现状

### 1.1 文档宣称 vs 实际拓扑

`navisv/__init__.py:7-10` 和 `README.md:1210-1233` 都宣称**三层架构**：

```
DesignDriver → Parsers → Graph → slang/slang-netlist
```

实际拓扑（箭头为 import 方向）：

```
                         ┌──────────────────────────────┐
                         │ cli.py  (2617 行, 46 函数)    │
                         │  30 命令 / if-elif 分发       │
                         └──┬───────┬────────────┬───────┘
                            │       │ ↑反向      │
              ┌─────────────┘       │ │          └──────────┐
              ▼                     ▼ │                     ▼
   drivers/design_driver.py   graph/{cdc,clock}_analyzer  parsers/*  tools/*
        (612 行, orchestrator      (从 cli import 私有函数)   (8 文件   (ELK/SVG)
         + facade + cache)         graph/eco_analyzer
              │                      (从 navisv 门面 import)
       ┌──────┴──────┐                      │
       ▼             ▼                      │
  drivers/*     parsers/* (7)               │
  slang/netlist  ast/netlist/cg/sva/...     │
       │             │                      │
       └──────┬──────┘                      │
              ▼                             │
        graph/graph_builder.py (1221 行) ────┘
              ▼
        graph/design_graph.py (1325 行) → analyzers (risk/path/coverage/...)
              ▼
        contracts.make_envelope → format_cli_json → stdout + rc
```

三处**反向依赖**靠函数内延迟 import 维系（没有 import 期硬环，但很脆弱）：

| 位置 | 证据 | 说明 |
|---|---|---|
| `graph/cdc_analyzer.py:207` | `from cli import _resolve_design_input, build_design_driver, format_cli_json, report_failure` | 图算法层依赖入口层私有函数（上一轮修 P1-1 时引入） |
| `graph/clock_stats.py:78` | 同上四件套 | 同上 |
| `graph/eco_analyzer.py:346,372,409` | `from navisv import DesignDriver` | 依赖包门面，而门面又导出 graph |

只要有人把上述 import 提到模块顶层，或把 `cdc_analyzer`/`clock_stats` 加进
`graph/__init__.py:3-13` 的急切导出，立刻形成真实 import 环。

### 1.2 分层清单（代码规模）

| 层 | 文件数 | 行数 | 代表文件 |
|---|---:|---:|---|
| graph | 23 | 11,771 | `design_graph.py` 1325 / `ast_analyzer.py` 1321 / `graph_builder.py` 1221 |
| tests | 37 | 9,560 | `test_elk_viewer.py` 2117 |
| parsers | 8 | 3,369 | `constraint_parser.py` 1006 |
| cli | 1 | 2,618 | `cli.py` |
| examples | 10 | 2,019 | — |
| drivers | 5 | 1,896 | `design_driver.py` 612 / `slang_driver.py` 507 |
| scripts | 7 | 907 | 4 个门禁脚本 |
| 包根模块 | 7 | 674 | `contracts.py` 151 / `validators.py` 159 |
| tools | 3 | 378 | ELK / SVG |

### 1.3 数据流与缓存分层

```
输入(filelist/single-file) --cli._resolve_design_input:242-->
  DesignDriver.build:146 ──缓存判定──┐
       ├─命中→ design_driver.pkl + design_graph.pkl (design_driver.py:205-226)
       │        └─ 仍无条件 _parse_jsons() (:213) ← 可省
       └─未命中→
          1 slang_driver → <dir>/ast.json + diag.json     (slang_driver.py:107-221)
          2 netlist_driver → <dir>/netlist.json           (netlist_driver.py:137-160)
          3 ASTParser + NetlistParser → 对象              (design_driver.py:343-363)
          4 5 个旁路分析器(约束/covergroup/SVA/callgraph/UVM) (:411-475)
          5 GraphBuilder.build → nx.MultiDiGraph           (graph_builder.py:400-434)
          6 旁挂 design_graph.pkl                          (design_driver.py:258-260)
  → DesignGraph 查询门面 → 业务 analyzer → envelope → rc
```

缓存 key（`cache_manager.py:180-203`）覆盖源字节、include 字节、filelist 文本及其列出文件、
defines/params/single_unit，版本前缀 `navisv-cache-v3:`。**不含** slang 版本、`--top`、
分析器代码版本、分析参数。持久化到分析结果为止（`DesignGraph`），risk/cdc/coverage 结果零缓存。

### 1.4 命令面与契约骨架（做得好的部分）

- 30 条命令 / 28 个 handler（`cvar`/`ccons`/`crel` 共用 `run_constraint_query`），
  分发在 `cli.py:881-940` 的 if/elif 链。
- 5 层命令分层：`core` 23 / `view` 4 / `dev` 3 / `exp` 0 / `out` 0（`docs/command_tiers.json`）。
  门禁在 `cli.py:865-878`，早于 handler、文件写入和 `check_tools()`。
- `format_cli_json()`（`cli.py:60-68`）是 `cli.py` 唯一的 `json.dumps`；
  `make_envelope()`（`contracts.py:73-126`）是唯一信封构造；
  `exit_code_for()`（`contracts.py:144-151`）是唯一 rc 映射。机械门禁 `check_command_surface.py` 守护三者。
- `check_contract_invariants.py` 的 self-test 含 mutation / independent oracle，是仓库里质量最高的一环。

---

## 2. 核心发现（按严重度）

### A 级 — 契约与依赖完整性

**A1. `eco` 命令完全绕过 envelope（实测确认）**
`navisv/graph/eco_analyzer.py:343-437` 全文无 `args.json` 判断、无 `format_cli_json` 调用，
错误只 `print(..., file=sys.stderr)` 后 `return {'success': False}`。
实测 `navisv --json eco examples/e2e_rtl_to_coverage.sv`：**rc=1、stdout 0 字节**，
stderr 只有 `错误: 需要 --diff 或 --before+--after`。这直接违反 C0/C1：
`--json` 下失败也应给出 envelope。`main` 在 `cli.py:934-936` 调用它后，
`cli.py:963` 仅凭 `{'success': True}` 推 rc，无法补上 envelope。

**A2. `--format dot|mermaid` 与 `--json` 冲突时裸输出**
`_resolve_format()`（`cli.py:1824-1830`）让 `--format` 优先于 `--json`；
`_write_output()`（`cli.py:2117-2125`）无 `-o` 时直接 `print(content)`。
`run_temporal` / `run_sva_align` / `run_verify_map` / `run_risk` 的图输出分支
（`cli.py:2185-2188,2239-2242,2288-2291,2364-2367,2442-2445,2549-2552`）
因此可在 `--json` 下输出裸图文本。静态门禁 `check_command_surface.py:58-63` 的
raw-print 黑名单只有 5 个精确字符串，覆盖不到这里。

**A3. 已注册但无分发分支 → rc=0 假成功（防御性缺口）**
`main()` 的 if/elif（`cli.py:881-940`）没有 `else`。若命令同时在 argparse 与注册表里、
但漏了分发分支，`result` 保持 `None`；`make_envelope` 对 `result=None` 走
`contracts.py:105-106` 的 `ok = True`，最终 `cli.py:963` 返回 **rc=0**。
当前门禁保证三份列表一致，所以这是人为制造不一致时才会触发的防御缺口，不是现行 bug。

**A4. graph → cli 反向依赖（上一轮修复引入的技术债）**
P1-1 修复把 `cdc`/`clock_stats` 改成走统一 driver 构造，但复用了 `cli` 的四个私有函数
（`cdc_analyzer.py:207`、`clock_stats.py:78`）。这解决了当时的崩溃，却把依赖方向搞反了。
`eco_analyzer.py:346/372/409` 也反向依赖包门面。

### B 级 — 性能架构

**B1. `_add_edges` 的 O(3·I·E) 全表扫描（冷启动主瓶颈）**
`graph_builder.py:898-913`：`for _ in range(3)` → 遍历 `intermediate_info` →
内层 `for edge in self.netlist.edges: if edge.source == nid` 线性找边。
本机 gpgpum 缓存产物 `netlist.json` 实测：`nodes=42,555`、`edges=103,479`、
中间节点 26,772、其中会进内层扫描的 5,397 个 → 约 **16.75 亿次**比较，
与修复前 221.6s 的量级吻合。`intermediate_info` 已是 dict，但"按 source 取边"没有邻接索引。
> 注：缓存恢复到 `design_graph.pkl` 后命中降到 2.25s，但**冷启动仍跑同一算法**。

**B2. 条件增强 O(S·E)** — `graph_builder.py:1077-1091` 对每个有条件的信号遍历整个 `_edge_attrs`。
**B3. PathTracer 全图扫描** — `path_tracer.py:504-519` 对每个信号 `for src,dst,edge_data in self._graph.edges(data=True)`，
原意只是取 `dst == signal`，等价于 `in_edges(signal)`。
**B4. 缓存命中仍全量解析 JSON** — `design_driver.py:213` 无条件 `_parse_jsons()`，
37 MB `netlist.json` + AST 每次命中都重解析。不能简单删：`_source_files` 被
`_build_constraint_graph()`（`:416`）使用，需要拆"轻量路径设置"和"重解析"。
**B5. `CacheEntry.graph_data` 语义错位** — 列名/文档称 "pickled DesignGraph"（`cache_manager.py:72`），
实际写入 `pickle.dumps(self._slang_driver)`（`design_driver.py:273`）；真正的图在旁挂 `design_graph.pkl`。

### C 级 — 职责边界与重复

**C1. 信号路径解析 7+ 份实现**：`path_utils.py:24`（normalize）、`ast_analyzer.py:739-873`（作用域消歧）、
`design_graph.py:145`（canonicalize）、`:686`（_find_condition_key）、`:724`（resolve_signal_path）、
`eco_analyzer.py:276`、`cli.py:216`。generate 下标规则还有两套：`path_utils.py:15,21` 用正则
`\[\d+\]$`，`ast_analyzer.py:788` 用 `part.split('[')`。
**C2. 时钟域推断 4 份**：`ast_analyzer.py:341-416`、`temporal_analyzer.py:289-304`、
`cdc_analyzer.py:83-105`、`clock_stats.py:41-71` 各自硬编码 `PosEdge/NegEdge`；
而 `contracts.py:46-49` 已定义 `CLOCK_EDGE_KINDS` 等常量，只有 `risk_analyzer.py` 真在用。
**C3. God object**：`DesignGraph` 1277 行/49 方法、`ASTAnalyzer` 1292 行/38 方法、
`cli.main()` 410 行、`_extract_assignments_from_expr()` 215 行。
**C4. handler 模板 21 份**：mkdtemp → `_resolve_design_input` → `build_design_driver` → `dd.build()` →
格式化 → `report_failure` → rmtree，在 cli 里重复 21 次，加上跨模块 2 次。
**C5. DOT 导出两份**：`design_graph.py:1046-1194`（149 行）与 `graphviz_exporter.py:235-411`（cli 实际走后者）。

### D 级 — 可测性与门禁

**D1. 测试 skip 守卫覆盖不全**：35 个 `test_*.py` 中只有 7 个文件/16 个函数带 `HAS_TOOLS` skip；
另有 16 个文件/636 个测试函数直接调 `DesignDriver` 无守卫。CI 上因此按设计跳过 `full-tests`
并标注 `unverified`——这是"跳过"而非"验证"。
**D2. 静态门禁可被绕过**：`check_command_surface.py:30` 只匹配字面量 `sub.add_parser('...')`；
`:51-55` 只数 `cli.py` 内 `json.dumps` 次数；`validators.py:26-36` 的 F4 扫描是 7 个文件的白名单。
把逻辑移到别的文件或换写法即可绕过（关掉 `NAVISV_DISABLE_VALIDATORS` 会被 self-test 抓到，这部分是好的）。
**D3. `check_real_corpus.py` 不在 `check_all.py` 的 GATES 里**（`check_all.py:18-24`），
需显式 `--repo ../gpgpum --all --expect-fixed` 才跑。

---

## 3. 优化建议（分阶段，按收益/风险排序）

### 阶段 1 — 契约收口（低风险，高收益，建议优先）

| 编号 | 动作 | 证据/验收 |
|---|---|---|
| O1 | `eco` 接入 `format_cli_json`/`report_failure`/`exit_code_for`，补 envelope 与 `-o`/`--dry-run` | 实测 `--json eco` 失败时 stdout 有合法 envelope；新增回归 |
| O2 | 统一输出策略：`--json` 时 `_write_output` 不裸 print；或明确 docs 声明 `--format` 优先级并让门禁覆盖 | `--json --format dot` stdout 仍为 envelope；扩展 raw-print 黑名单 |
| O3 | `main()` 分发加 `else`：`result is None` → `E_INVALID_REQUEST` rc=1；`make_envelope` 对 `result=None` 改为 `ok=False` | 构造"已注册无 handler"场景必须 rc=1 |
| O4 | 补测试 skip 守卫：16 个无守卫文件中依赖 slang 的 fixture 统一加 `HAS_TOOLS` | 无 slang 环境下 `pytest -q` 全绿（skip 而非 fail） |

### 阶段 2 — 数据结构与热路径（低风险，极高收益）

| 编号 | 动作 | 预期 | 验收 |
|---|---|---|---|
| O5 | `_add_edges` 第一趟顺带建 `out_edges_by_id` 邻接索引，传播时 O(1) 取边 | 16.75 亿次 → 万级；冷启动分钟级 → 秒级 | `check_graph_fingerprint.py` + 冷启动计时 |
| O6 | `_enrich_edges_with_conditions` 建 `by_dst` 索引 | O(S·E) → O(S+E) | 图指纹不变 |
| O7 | `path_tracer.py:511` 改 `self._graph.in_edges(signal, data=True)` | O(P·E) → O(P·deg) | 路径追踪回归 |
| O8 | `DesignGraph` 惰性复用单个 `PathTracer`，避免每次深拷贝全部条件 | 批量追踪提速 | 现有 trace 测试 |
| O9 | 拆分 `_parse_jsons()`：命中缓存时只设路径，跳过重解析；保留 `_source_files` 给轻量分析器 | 命中开销进一步下降 | 缓存回归 + P2-1 探针 |

### 阶段 3 — 依赖反转治理（中风险）

| 编号 | 动作 | 说明 |
|---|---|---|
| O10 | 把 `_resolve_design_input`/`build_design_driver`/`format_cli_json`/`report_failure` 提到独立模块（如 `navisv/runtime.py`），cli 与 graph handler 都从它导入 | 消除 `graph → cli` 和 `graph → 门面` 反向边，解开隐藏环 |
| O11 | `eco` 一并迁到 runtime，与 cdc/clock-stats 共享同一 handler 模板 | 顺带完成 O1，三处重复归一 |
| O12 | 把 21 份建图模板收敛为统一 runner（handler 注册或装饰器） | **必须同步改** `check_command_surface.py:30` 的正则门禁与 tier 基线；否则门禁失效 |
| O13 | 把 `CLOCK_EDGE_KINDS` 等常量在 4 处时钟推断中真正用起来 | 低风险口径统一；补静态探针防回退 |

### 阶段 4 — 大拆分（高风险，建议暂缓）

`DesignGraph`/`ASTAnalyzer`/`cli.py` 的 God object 拆分、七套路径解析的索引层抽取、
DOT 导出合并。这些改动面大、回归成本高，且当前没有明确的外部需求驱动。
**建议`：先完成阶段 1-3，用真实语料与门禁证明没有回归，再决定是否启动。**

---

## 4. 看起来该做、但不该做的三件事

1. **不要把 risk/cdc/coverage 结果整体持久化缓存**。缓存 key 不含分析器代码版本与
   `--module`/`--limit` 等参数；这些是契约敏感结论，陈旧结论比慢更糟。图缓存后命中已 2.25s，收益空间很小。
2. **不要先并行化或上原生扩展**。瓶颈是 Python 层 16.75 亿次线性比较，改成邻接字典是万级，
   差 5 个数量级且只改几行；并行化还要处理 37 MB netlist 的共享与边顺序确定性（`graph_builder.py:977-1002`）。
3. **不要把 6 套信号解析入口合并成一个 `resolve_path()`**。它们的返回契约不同：
   `canonicalize_signal()` 返回 `{status, matches}`，`_find_condition_key()` 返回单个键且默认取最短，
   `resolve_signal_path()` 返回多匹配列表，`_extract_expr_path()` 多候选返回空串表示 unknown。
   合并会抹平 C2/C5 的 ambiguous/unknown 语义。正确做法是抽取**共享底层索引**
   （后缀索引、scope 打分器），保留各入口的策略外壳。

---

## 5. 建议的下一步

建议按阶段 1 → 2 → 3 推进，每阶段单独提交，并继续用 `plantree.md` 追踪节点状态。
验收组合保持现有四件套：

```bash
python3 -m pytest -q
python3 scripts/check_all.py
python3 scripts/check_completion.py
python3 scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed
```

**待确认**：先做阶段 1（契约收口），还是先做阶段 2（性能数据结构）？
若希望一次性解决"图 → cli 反向依赖 + eco 绕契约 + handler 模板重复"，
也可以把阶段 1 和阶段 3 的 O10/O11 合并成一个"运行时模块抽取"任务来做。
