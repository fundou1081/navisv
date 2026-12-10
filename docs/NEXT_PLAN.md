# navisv 下一步开发计划 (设计工程师视角)

> 来源: 设计工程师需求清单
> 日期: 2026-05-29
> 状态: 讨论中
> 范围: 不含面积/功耗/商业工具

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
| 不确定结果明确标记 | ✅ confidence 字段 + ELK 虚线/灰标注已实现 | 保持 |

### 2. CDC / 时序

| 需求 | 现状 | 目标 |
|------|------|------|
| 列出所有跨时钟域路径 | ✅ `cdc` 命令 + `cdc_analyzer.py` 已实现 | 保持；filelist 参数问题另见 |
| 长组合链量化 | ✅ longest_path 已实现 | 显示路径层级数、节点数 |
| 高扇出网络量化 | ✅ `clock-stats` 已实现 | 保持 |
| 路径层级量化提示 | ❌ 图上无边层级标注 | 边标签显示路径深度/跳数 |

### 3. 重构 / ECO

| 需求 | 现状 | 目标 |
|------|------|------|
| 改信号前看影响范围 | ✅ risk + verify-map | 已有，保持 |
| 跨模块路径标注 | ✅ DOT/Mermaid/ELK 均已实现（2026-12-10 P2-1） | 保持；共享 `is_cross_module` 判定 |
| 条件驱动显式标注 | ✅ 边 condition 已显示 | 保持，加 TRUE/FALSE 分支标签 |

### 4. SVA / Coverage

| 需求 | 现状 | 目标 |
|------|------|------|
| 指出无覆盖的高风险路径 | ✅ verify-map 已实现 | 已有，保持 |
| 约束 → Coverage 建议 | ❌ 仅有文本建议；`conditions_to_coverage_suggestions` 不存在 | 实现可粘贴的 covergroup 代码生成 |

### 5. 可视化 & 自动化

| 需求 | 现状 | 目标 |
|------|------|------|
| 图能快速理解复杂模块 | ✅ DOT/Mermaid | 持续优化布局 |
| 图更新足够自动化 | ✅ CLI 可集成 CI | 保持 |
| uncertain 节点可见 | ✅ ELK 虚线/灰标注已实现 | 保持 |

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

**③ CDC 路径列表 (P1-1)**
- 基于 `TimingAnalyzer._reg_graph`
- 识别所有源时钟域 ≠ 目标时钟域的路径
- 输出: `navisv cdc design.sv` → CDC 路径表格

### 第二轮 (2-3周)

**④ 跨模块路径标注 (P2-1) — 已完成 2026-12-10**
- 模块边界节点用特殊形状 (e.g. box with double border)：DOT 已实现
- 路径跨模块时边用虚线：DOT / Mermaid（`-.->`，CDC 为 `-.-`）/ ELK（viewer+SVG dashed）全部实现
- 判定口径统一到 `navisv/path_utils.is_cross_module`，17 项回归见 `tests/test_p21_cross_module.py`

**⑤ 约束 → Coverage 代码生成 (P2-2)**
- 现状：只有文本建议，`conditions_to_coverage_suggestions()` 尚不存在
- 目标：新增该函数，输出可直接粘贴的 covergroup 代码段

**⑥ 边层级标注 (P2-4, 新增)**
- 图上每条边标注"第几跳"或路径深度

### 第三轮 (长期, 待定)

**⑦ RTL diff** — 改动前后影响范围对比 (P3-1)

---

## 待讨论

1. **CDC 路径列表**: 要不要加"安全级别"？(SAFE/UNSAFE/CRITICAL)
   - 如果要，需要定义规则。目前可以先只列路径不打分。
2. **约束 → Coverage**: 输出形式是"文本建议"还是"可直接运行的 covergroup 代码"？后者需要语法正确性验证。
3. **跨模块路径**: 现在 navisv 的模块实例边界追踪已经做到什么程度？有没有可以测试的真实多模块设计？
4. **图的自动化**: 要不要在 CI 里自动更新 PNG 并推送到 GitHub Pages？

---

## 当前 navisv vs 需求对照

| 功能 | navisv 已有 | 需求 |
|------|-----------|------|
| 语义 AST | ✅ slang | ✅ |
| trace-driver/load | ✅ | ✅ |
| find-path | ✅ | ✅ |
| risk 分析 | ✅ | ✅ |
| verify-map | ✅ | ✅ |
| CDC 路径列表 | ✅ | ✅ |
| 时钟扇出统计 | ✅ | ✅ |
| uncertain 标记 | ✅ | ✅ |
| 跨模块路径 | ✅ | P2-1 已完成（DOT/Mermaid/ELK 三视图虚线） |
| 条件 TRUE/FALSE | ✅ | ✅ |
| Coverage 建议代码 | ❌ | P2-2 |
| 图自动化 | ✅ | ✅ |