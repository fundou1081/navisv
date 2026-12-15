# navisv 开发清单（设计工程师视角）

> 本文件是**历史需求清单的当前状态视图**。权威计划与顺序见根目录 `plantree.md`
> 与 `docs/NEXT_PLAN.md`；本文只保留逐项完成/裁剪状态，不重复排期。
> 状态：✅ 已完成 · ⚠️ 载体变化 · ⛔ 已移除/不做 · 🟡 候选未排期
>
> 最近同步：2026-12-15（C1 / M1 完成后）。命令面 26 条，全量 507 passed。

---

## P1 - 高优先

### P1-1: 不确定结果显式标记
- ✅ `NodeAttr.confidence` 与四态/降级口径已实现。
- ⛔ 原 DOT/Mermaid uncertain 虚线/问号标注随可视化层移除；不要让这条需求回潮为图输出。

### P1-2: 时钟/复位扇出统计
- ✅ `ClockStatsAnalyzer` + `navisv clock-stats`（含 `--format text|json`）。
- ✅ UART / pipeline fixture 回归保留在测试台账中。

### P1-3: CDC 路径列表
- ⛔ `cdc` 命令、`cdc_analyzer.py`、`eco --mode cdc` 与 `--cdc-highlight` 已于 2026-12-13 移除。
- 边界：跨时钟域路径的**统计**仍在 `timing` 报告中；这不等于 CDC 安全分析。

---

## P2 - 中优先

### P2-1: 跨模块路径标注
- ✅ 判定口径统一到 `navisv.path_utils.is_cross_module`。
- ⚠️ 原 DOT/Mermaid/ELK 虚线标注随可视化层移除；`is_cross_module` 仍供 `eco` 使用。

### P2-2: 约束/条件 → Covergroup 代码生成
- ✅ `conditions_to_coverage_suggestions()` 输出可粘贴 SystemVerilog covergroup。
- ✅ slang 编译验证；CLI 为 `coverage --emit-covergroup [--covergroup-clock clk]`。
- ✅ JSON 结果位于 `result.covergroup_suggestion.code`。

### P2-3: Risk 图 confidence 标签
- ⛔ 图视图随可视化层移除；`risk` 文本/JSON 中的 degraded / coverage 口径保留。

### P2-4: 路径层级与跳数标注
- ✅ 载体为文本 + JSON：逐边 `edge.hop_index`（1-based）与 `summary.hops`（边数）。
- ✅ `trace` / `batch-trace` 回归见 `tests/test_p24_path_hops.py`。

---

## P3 - 长期 / 候选（未排期）

### P3-1: RTL diff
- ⛔ 用户 2026-12-11 决策不做；代码/网表 diff 的输入格式讨论作废。

### 其他候选（来自 `ISSUES.md` / `FEATURE_PLAN.md`，仅记录，不构成承诺）
- ✅ Interface 内部信号与跨模块 interface 连接建模（M1 已完成；边界：数组/嵌套 interface 端口仍未建模）。
- 🟡 多文件自动发现重新引入（当前显式 `--filelist`，`auto-discover` 为不支持项）。
- 🟡 细粒度增量构建（当前仅整图级 hash 缓存）。
- ✅ 信号名大小写不敏感匹配（C1 已完成：敏感优先、唯一回退、多候选 ambiguous）。
- 🟡 Enum/Struct 完整类型系统、CLI 交互模式、仿真波形集成。

---

## 技术债务（当前状态）

- ✅ 全量测试数量与 README/CLAIMS 同步：**507 passed**（2026-12-15）。
- ✅ `TODO_IMPROVEMENTS.md` 已不存在，原清理项作废。
- 🟡 `NodeAttr.confidence` 全场景覆盖审查未单独立项；已有 `test_contract_c2` 覆盖四态口径。
- 🟡 跨模块 / 参数化模块 / 嵌套 generate 的边界用例可持续补充，当前不设完成期限。

---

## 测试项目（历史验证素材）

| 项目 | 用途 | 当前状态 |
|------|------|----------|
| UART | P1-1 / P1-2 历史验证 | fixture 回归保留 |
| pipeline | P1-2 历史验证 | fixture 回归保留 |
| chipsonar | P1-2 / P2-4 历史验证 | 小规模测试保留 |
| gpgpum | 真实语料契约验证 | `scripts/check_real_corpus.py --repo ../gpgpum --expect-fixed` |

---

## 备注

- 活跃待办只看 `plantree.md` 第一部分；本文件不做排期。
- V/C 裁剪后报告只保留 text/json，任何“图视图增强”条目都应视为历史记录。
