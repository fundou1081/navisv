# navisv 下一步开发计划 (设计工程师视角)

> 来源: 设计工程师需求清单
> 日期: 2026-05-29
> 状态: 活跃待办（权威顺序见根目录 `plantree.md` 第一部分；本文保留需求背景与历史表格）
> 范围: 不含面积/功耗/商业工具
> **2026-12-13 决策更新（优先级高于下方历史表格）**：
> - 可视化层（DOT/Mermaid/ELK/SVG/viewer）**已彻底移除**；CDC 相关功能**已移除**；RTL diff（P3-1）**不做**。
>   V/C 裁剪已于 2026-12-13 执行完成：命令 30→26，全量 468 passed，详见 `plantree.md` 更新日志。
> - 后续聚焦顺序：P2-2（covergroup 代码生成）、时序 T1（长组合链量化）均已完成；
>   **唯一活跃待办是「时序剩余内容」，范围待用户细化**。P2-4 已完成。
> - 2026-12-14 增补：C1 大小写不敏感信号匹配已完成（敏感优先 + 唯一回退 + 多候选歧义）；
>   M1 interface/modport 跨模块建模已完成（AST 提取 + 节点/边标注 + trace/info 输出）。
> - 候选但未排期：见 `ISSUES.md` 的增量构建 / Enum-Struct / CLI 交互模式 / 波形集成 /
>   interface 数组与嵌套端口；这些不进入当前计划，除非用户明确排期。
> - 注意：`clock-stats`、clock/timing 常量、temporal/timing/fanout/sva-align 属**时序**，不在移除范围。
> - 下方表格保留历史原貌供追溯；其中"可视化/CDC ✅"的现状列已过时，以本决策块为准。

---

## 背景

设计工程师的核心诉求：
> "帮我少改一轮 RTL、少漏一个 CDC、少一次 ECO 而返工"

---

## 需求清单 (按关注维度组织)

### 1. 可信度

| 需求 | 现状 | 目标 |
|------|------|------|
| 语义 AST + 位精确 | ✅ 基于 slang | 保持 |
| 不确定结果明确标记 | ✅ confidence 字段 + ELK 虚线/灰标注已实现 | confidence 保留；ELK 标注随可视化层移除 |

### 2. CDC / 时序（CDC 部分 2026-12-11 决策移除；时序保留）

| 需求 | 现状 | 目标 |
|------|------|------|
| 列出所有跨时钟域路径 | ✅ `cdc` 命令 + `cdc_analyzer.py` 已实现 | **移除**（2026-12-11 决策） |
| 长组合链量化 | ✅ T1 已完成（2026-12-14）：`timing` 报告 `comb_chains` + `summary.longest_comb_hops/nodes`，默认 `max_hops=16` | 保持；更深的链需显著放宽搜索上限时再评估 |
| 高扇出网络量化 | ✅ `clock-stats` 已实现 | 保持 |
| 路径层级量化提示 | ✅ P2-4 已完成（2026-12-11）：逐边 `edge.hop_index` + `summary.hops` 边数 | 保持；载体为文本/JSON，不依赖图 |

### 3. 重构 / ECO

| 需求 | 现状 | 目标 |
|------|------|------|
| 改信号前看影响范围 | ✅ risk + verify-map | 已有，保持 |
| 跨模块路径标注 | ✅ DOT/Mermaid/ELK 均已实现（2026-12-10 P2-1） | 判定口径 `is_cross_module` 保留；标注随可视化层移除 |
| 条件驱动显式标注 | ✅ 边 `condition` / `true_condition` 已保留在文本与 JSON 中 | 保持当前文本/JSON 口径；图上的 TRUE/FALSE 标签随可视化层移除，不再排期 |

### 4. SVA / Coverage

| 需求 | 现状 | 目标 |
|------|------|------|
| 指出无覆盖的高风险路径 | ✅ verify-map 已实现 | 已有，保持 |
| 约束 → Coverage 建议 | ✅ P2-2 已提供 `conditions_to_coverage_suggestions()`，输出可粘贴 covergroup 代码 | 保持；CLI 用 `coverage --emit-covergroup` 调用 |

### 5. 可视化 & 自动化（可视化 2026-12-11 决策整体移除）

| 需求 | 现状 | 目标 |
|------|------|------|
| 图能快速理解复杂模块 | ✅ DOT/Mermaid | **移除可视化层，不再优化布局** |
| 图更新足够自动化 | ✅ CLI 可集成 CI | 保持 |
| uncertain 节点可见 | ✅ ELK 虚线/灰标注已实现 | 随 ELK 移除；confidence 字段保留 |

---

## 实现优先级 (精简版)

### 第一轮 (1-2周)

**① uncertain 节点显式标记 (P1-3)**
- `NodeAttr` 有 `confidence` 字段，图上 uncertain 用虚线边框 + "?" 标注
- 改动小，立竿见影

**② 时钟/复位扇出统计 (P1-2)**
- 收集所有 `timing='state'` 边的时钟信号
- 统计每个时钟驱动的寄存器数量
- 新增 CLI: `navisv clock-stats design.sv`

**③ CDC 路径列表 (P1-1) — 已实现但 2026-12-11 决策移除**
- 基于 `TimingAnalyzer._reg_graph`
- 识别所有源时钟域 ≠ 目标时钟域的路径
- 输出: `navisv cdc design.sv` → CDC 路径表格
- 见 `plantree.md` C 树；`clock-stats`（P1-2）属时序，不在移除范围。

### 第二轮 (2-3周)

**④ 跨模块路径标注 (P2-1) — 已完成 2026-12-10**
- 模块边界节点用特殊形状 (e.g. box with double border)：DOT 已实现
- 路径跨模块时边用虚线：DOT / Mermaid（`-.->`，CDC 为 `-.-`）/ ELK（viewer+SVG dashed）全部实现
- 判定口径统一到 `navisv/path_utils.is_cross_module`，17 项回归见 `tests/test_p21_cross_module.py`

**⑤ 约束 → Coverage 代码生成 (P2-2) — 已完成 2026-12-13**
- 已新增 `navisv.graph.coverage_analyzer.conditions_to_coverage_suggestions()`，
  输出可粘贴的 covergroup 代码段（coverpoint/cross + 条件注释）。
- CLI：`navisv coverage <file> <signal> --emit-covergroup [--covergroup-clock clk]`；
  JSON 结果放在 `result.covergroup_suggestion.code`。
- 生成代码由 slang 编译回归验证；纯函数不访问私有字段。

**⑥ 边层级标注 (P2-4, 新增) — 已完成 2026-12-11**
- 载体因可视化层移除改为文本 + JSON：`trace`/`batch-trace` 的每条路径节点 `edge.hop_index`（1-based 跳序），
  `summary.hops`（边数 = 节点数-1，与 `path_length` 节点数区分）；文本按 `name[hop=N]` 逐跳渲染。
- 10 项回归见 `tests/test_p24_path_hops.py`；全量 896 passed。

### 第三轮 (长期, 待定)

**⑦ RTL diff** — ~~改动前后影响范围对比 (P3-1)~~ **2026-12-11 决策不做**

---

## 待讨论

1. ~~**CDC 路径列表**: 要不要加"安全级别"？(SAFE/UNSAFE/CRITICAL)~~ — 2026-12-11 CDC 整体移除，作废。
2. ~~**约束 → Coverage**: 输出形式是"文本建议"还是"可直接运行的 covergroup 代码"？~~ → **P2-2 已完成**：输出代码段，slang 编译验证。
3. ~~**跨模块路径**: 判定口径 `is_cross_module` 保留；图上的跨模块标注随可视化移除，跳数标注改由文本/JSON 承载（P2-4 已完成）。~~ — 已闭环。
4. ~~**图的自动化**: CI 自动更新 PNG 并推送 GitHub Pages~~ — 可视化层移除，作废。
5. **时序剩余范围**：唯一开放问题；需用户给出具体场景/指标后再排期。

---

## 当前 navisv vs 需求对照

| 功能 | navisv 已有 | 需求 |
|------|-----------|------|
| 语义 AST | ✅ slang | ✅ |
| trace-driver/load | ✅ | ✅ |
| find-path | ✅ | ✅ |
| risk 分析 | ✅ | ✅ |
| verify-map | ✅ | ✅ |
| CDC 路径列表 | ✅ | **2026-12-11 决策移除** |
| 时钟扇出统计 | ✅ | ✅（时序，保留） |
| uncertain 标记 | ✅ | ✅ |
| 跨模块路径 | ✅ | P2-1 已完成；三视图标注随可视化移除，`is_cross_module` 判定保留 |
| 条件 TRUE/FALSE | ✅ | ✅ |
| Coverage 建议代码 | ✅ P2-2 已生成可粘贴 covergroup | ✅ |
| 图自动化 | ✅ | 可视化层整体移除 |