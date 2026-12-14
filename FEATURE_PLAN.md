# navisv Feature Plan

> **历史规划文档**。当前权威状态见根目录 `plantree.md` 与 `docs/NEXT_PLAN.md`。
> 本文保留需求背景；涉及 DOT/Mermaid/ELK/CDC 的条目已于 2026-12-13 按用户决策移除，
> 「待做」仅表示历史候选，不代表当前排期。最近同步：2026-12-14。

## P0: 技术债修复 (历史)

### DesignGraph 错误模型
- **问题**: Agent 不能区分“真的没路径”和“工具没追到”
- **方案**: 路径追踪返回 `{result, status, error}` 结构
  - `status`: `found` / `not_found` / `uncertain`
  - `uncertain` 时附带原因（如“slang-netlist 拼接表达式限制”）
- **优先级**: 🔴

### 代码重构
- **问题**: constraint_parser.py / graph_builder.py 超过 700 行，嵌套深
- **方案**:
  - AST 遍历和图构建分离
  - 每个解析器独立模块
  - 抽取公共 AST 遍历工具
- **优先级**: 🔴

### 增量构建
- **现状**: `CacheManager` + `DesignDriver` 已提供**整图级缓存**（编译输入 hash 命中即复用）
- **待做**: 细粒度增量（只重建变化模块）；当前缓存未命中时仍全量构建
- **优先级**: 🟡

### 多文件自动发现
- **现状**: 自动扫描 include + 递归扫描已在 `6f56dd7` 主动删除；现方案为显式 `--filelist`，真实设计用 `--single-unit` 编跨文件宏
- **待做**: 是否重新引入自动发现需重新决策；不能沿用旧描述
- **优先级**: 🟡

### CLI 简化
- **问题**: 命令太多，用户记不住
- **方案**: 合并核心命令，或做交互式模式
- **优先级**: 🟢

---

## P1: Covergroup 分析 ✅

### 痛点

1. **bin 与 constraint 一致性**: coverage 中的 bin 定义是否与 constraint 约束一致？是否漏定义了 illegal bin？
2. **coverage 质量评估**: RTL 收集的 coverage 是否合理？
   - sample 条件是否合适
   - bin 定义是否反映信号特性
     - data 类信号: 关心数值范围、极值
     - control 类信号: 关心 cross、大小关系、特殊值
   - 涉及的相关信号是否被覆盖（需要图来描述数据关系）

### 功能设计

#### 1. bin-constraint 一致性检查
- 输入: covergroup 定义 + 对应 class 的 constraint
- 输出: 一致性报告
  - 哪些 bin 的取值范围与 constraint 冲突（永远 hit 不到的 bin）
  - 哪些 constraint 约束的取值范围没有对应的 bin（遗漏覆盖）
  - 哪些 illegal bin 缺失（constraint 允许但不应该出现的值）
- 依赖: ConstraintGraph

#### 2. coverage 质量评估
- 输入: covergroup 定义 + RTL 信号信息 (DesignGraph)
- 输出: 质量报告
  - sample 条件分析: 采样时机是否合理
  - bin 策略评估:
    - data 类信号: 是否覆盖范围边界、极值、典型值
    - control 类信号: 是否有 cross 覆盖、特殊值覆盖
  - 关联信号覆盖: 基于 DesignGraph 的信号关系，检查相关信号是否被联合覆盖

#### 3. 图的关系
- ConstraintGraph: 提供变量约束关系 → 判断 bin 合法性
- DesignGraph: 提供信号驱动/负载关系 → 判断关联信号覆盖
- 需要新增: CoverGroup 解析 → 提取 bin/sample/cross 定义

### 实现思路

```
CoverGroupParser (新增)
  ↓ 解析 covergroup 定义
  ├── bins 定义 (名称、范围、条件)
  ├── illegal_bins 定义
  ├── ignore_bins 定义
  ├── cross 覆盖
  └── sample 事件/条件
       ↓
CoverGroupAnalyzer (新增)
  ├── bin_constraint_check()  ← 对比 ConstraintGraph
  ├── coverage_quality_check() ← 对比 DesignGraph
  └── related_signal_check()  ← 基于图的关系追踪
```

### 优先级

| 功能 | 优先级 | 依赖 | 状态 |
|------|--------|------|------|
| CoverGroup 解析 (AST) | P0 | slang AST | ✅ 完成 (33 测试) |
| bin-constraint 一致性 | P0 | ConstraintGraph | ✅ 完成 (12 测试) |
| coverage 质量评估 | P1 | DesignGraph | ✅ 完成 (9 测试) |
| 关联信号覆盖 | P1 | DesignGraph + ConstraintGraph | 待做 |

---

## P2: DesignGraph 可靠性修复

| 问题 | 根因 | 状态 |
|------|------|------|
| netlist 只传顶层文件 | 多文件传递 | ✅ |
| 中间节点断链 | Assignment/Conditional 无 path 被跳过 | ✅ |
| 条件信号无边 | netlist 不建模 if 块数据流 | ✅ |
| 拼接表达式断链 | netlist 不建模 {a,b,c} 数据依赖 | ✅ |
| always_comb 条件未提取 | AST 分析未覆盖组合逻辑 | ✅ |

UART 测试: 60% → 100% (10/10)
Benchmark: 94% (75/79, 剩余 4 个是 pipeline 跨域路径)

---

## P3: true_condition 标注

从 AST 提取条件表达式标注到图的边上。

| 场景 | 状态 |
|------|------|
| if/else if/else 链 | ✅ |
| 嵌套 if | ✅ |
| case 语句 | ✅ |
| 三元运算符 | ✅ |
| 连续赋值 (assign) | ✅ |

测试: 9 个

---

## P3: UVM Testbench 静态结构提取

### 目标
从代码中提取 UVM testbench 的静态组成结构，构建组件关系图。

### 依赖
- UVM 特定用法：`uvm_component_utils`、`uvm_sequence_utils`、`new()`、`build_phase` 中的 `create` 等
- 需要识别 UVM 组件继承关系 (extends uvm_driver / uvm_monitor / uvm_scoreboard 等)

### 待讨论
- ~~具体 spec 和输出格式~~ ✅
- ~~覆盖哪些 UVM 组件类型~~ ✅
- ~~与 CallGraph 的关系~~ ✅

### 已完成
- 组件发现 (env/driver/monitor/scoreboard/agent/test) ✅
- 组件层级 (build_phase 中的 new()) ✅
- Sequence/SequenceItem 继承 ✅
- Phase 方法识别 ✅
- Sequence 使用关系 ✅
- Port Connection (connect_phase 中的 connect()) ✅
- config_db::set/get 配置流 ✅
- plusargs ($value$plusargs / $test$plusargs) ✅
- plusargs 对 config_db 的影响追踪 ✅
- DOT/Mermaid 导出 ✅

测试: 43 个 (26 结构 + 17 config/plusargs)

---

## P3: 函数调用图 (Call Graph) ✅

### 目标
生成 class 内的函数调用图，理解 UVM testbench/sequence/driver 行为。

### 功能
1. **函数/任务调用图**: function → function / function → task 调用关系 ✅
2. **fork/join 建模**: 区分 fork...join / fork...join_any / fork...join_none ✅
3. **randomize 标记**: 标记 randomize() 调用位置和对象 ✅
4. **super 调用**: 继承链上的调用追踪 ✅
5. **UVM phase**: run_phase / main_phase 等入口识别 ✅
6. **DOT/Mermaid 导出**: 可视化输出 ✅

### 测试
17 个

---

## P2: 高级分析功能

### 1. fan-out 分析增强
- **目标**: 利用时序属性识别跨时钟域的 fan-out
- **输入**: 信号路径、DesignGraph
- **输出**: fan-out 列表，标注每个 load 的时钟域和时序属性
- **判断逻辑**:
  - 同 clock domain → 直接标记
  - 跨 clock domain → 标记为 `cross_clock_domain`
  - 异步 path → 标记为 `async_path`
- **应用场景**: 跨时钟域路径统计（CDC 安全分析已移除；`timing` 保留跨时钟域汇总）

### 2. 条件覆盖率
- **目标**: 分析哪些条件组合从未触发
- **输入**: 信号的所有条件列表
- **输出**: 条件覆盖率报告
- **判断逻辑**:
  - 列出信号的所有 driving 条件
  - 识别 never-true / never-false 的条件
  - 标记为 `redundant` 或 `dead_code`
- **应用场景**: 验证 completeness、检查死代码

### 3. 路径分析增强
- **目标**: 结合 reset_kind 识别异步 reset 路径
- **输入**: 起止信号路径
- **输出**: 路径上每个节点的 reset_kind 和 clock_domain
- **判断逻辑**:
  - 追踪 data flow 路径
  - 识别路径上的 reset 类型 (async/sync/none)
  - 标记路径的 reset_safe 等级
- **应用场景**: 验证 reset 策略、检查亚稳态风险

---

## P3: 高级用户接口与可视化（历史；图输出已移除）

### 1. 多信号批量分析 API
- **目标**: 支持一次分析多个信号，批量获取 fan-in/fan-out/conditions
- **输入**: 信号路径列表、DesignGraph
- **输出**: 每个信号的完整信息字典
- **判断逻辑**:
  - 批量调用 `get_signal_info`
  - 并行处理加速
  - 结果聚合到单个报告
- **应用场景**: 批量报告生成、测试向量生成

### 2. Timing Report Generator
- **目标**: 生成完整的时序分析报告
- **输入**: DesignGraph、配置选项
- **输出**: 格式化报告（text/markdown/json）
- **判断逻辑**:
  - 按 clock domain 分组
  - 列出所有寄存器及其 timing 属性
  - 标记跨时钟域路径
  - 生成诊断摘要
- **应用场景**: 设计 review、签出检查

### 3. DOT Graph Visualization
- **目标**: 支持导出 DOT 格式用于可视化
- **输入**: 信号路径、子图范围
- **输出**: DOT 文件或 SVG/PNG 图片
- **判断逻辑**:
  - 利用 networkx DOT 生成
  - 支持节点/边属性标注
  - 支持子图聚类
- **应用场景**: 设计文档、调试可视化

---

## 已完成功能 ✅

### 跨模块支持
- **状态**: ✅ 已支持
- **说明**: 支持完整路径查询如 `module.signal`，slang 解析时自动保留模块层次

### 多模块 SOC 设计
- **状态**: ✅ 已支持
- **说明**: 设计中已正确处理模块前缀，通过 `_signal_conditions` 字典维护

---

## 优先级

| Feature | Priority | 预计工作量 | 状态 |
|---------|----------|-----------|------|
| fan-out 分析增强 | P2-1 | 中 | ✅ 已完成 |
| 条件覆盖率 | P2-2 | 中 | ✅ 已完成 (get_condition_coverage) |
| 路径分析增强 | P2-3 | 中 | ✅ 已完成 |
| 多信号批量分析 API | P3-1 | 小 | 🟡 历史候选（CLI `batch-trace` 已覆盖主要场景） |
| Timing Report Generator | P3-3 | 中 | ✅ 已完成；T1 增加最长组合链量化 |
| DOT Graph Visualization | P3-4 | 中 | ⛔ 已随 V 树移除（历史曾完成） |
| **APB PRDATA 路径修复** | **P1** | **中** | **✅ 已完成** |
| **FSM 内部路径建模** | **P1** | **大** | **✅ 已完成** |
| **组合逻辑出边修复** | **P1** | **小** | **✅ 已完成** |
| 条件分支标注 | **P1** | **小** | ⚠️ 文本/JSON 保留 condition；图视图已移除 |
| **CDC 标注** | **P1** | **中** | ⛔ 已随 C 树移除（历史曾完成） |
| **路径置信度评分** | **P1** | **小** | **✅ 已完成** |

---

## 测试发现与改进项

### 开源项目测试: UART Controller

**测试对象**: embedded-explorer/UART-Implementation
- 7个模块，172个节点，148条边
- 包含 APB 接口、FIFO、UART TX/RX、波特率生成器

#### 测试结果

| 追踪路径 | 结果 | 说明 |
|---------|------|------|
| APB → TX FIFO | ✓ | 完整路径追踪到寄存器 |
| RX → FIFO | ✓ | 跨模块路径正确 |
| Clock → Baud Gen | ✓ | 时钟路径追踪 |
| APB → Reg WR Enable | ✓ | 控制信号路径 |
| TX FIFO → TX Module | ✓ | 2寄存器路径 |
| RX FIFO → APB PRDATA | ✗ | APB 读数据路径断裂 |
| TX FIFO → UART TX Out | ✗ | TX FSM 内部路径断裂 |
| Baud Div → RX Clock | ✗ | 组合逻辑赋值边未生成 |
| Reset → TX FIFO | ✗ | 多路复位信号命名问题 |

**通过率: 60% (6/10)**

#### 根因分析

| 问题 | 根因 | 需要的改进 |
|------|------|-----------|
| APB PRDATA 路径 | `s_apb_prdata_o` 节点无入边 | 需要处理 `assign` 语句的反向追踪 |
| TX FSM 内部路径 | TX 状态机内部逻辑未完整建模 | FSM 状态转换路径需要建模 |
| Baud Div 出边 | `baud_div_o` 来自组合赋值但无出边 | 组合逻辑赋值需要生成驱动边 |
| Reset 路径 | 目标节点名称不匹配 (`_rst_n` vs `_presetn`) | 复位信号命名规范和匹配逻辑 |

#### Agent Debug 场景评估

**✓ 有帮助的场景:**
- 追踪数据流根因: `s_apb_pwdata_i → ... → tx_fifo_wr_data → TX`
- 识别关键寄存器: 路径上经过几个寄存器
- 时钟域识别: 标注路径所属时钟域

**✗ 不足之处:**

| 需求 | 当前状态 | 优先级 |
|------|---------|--------|
| 条件分支信息 | 只记录了 `condition`，未在路径中体现 | **高** |
| 跨时钟域识别 | 未标注 CDC 路径 | **高** |
| FSM 内部追踪 | TX/RX FSM 内部状态机路径断裂 | **高** |
| 时序约束信息 | 缺失 setup/hold 路径 | 中 |

### 改进任务清单

#### P1: 关键路径修复 (必须)

- [x] **APB PRDATA 路径**: 为 `assign` 语句生成反向驱动边，使读数据路径可追踪 ✅
- [x] **FSM 内部路径**: 完善 always 块内的状态转换路径建模 ✅
- [x] **组合逻辑出边**: 修复组合赋值信号的出边生成逻辑 ✅

#### P1: Agent 可用性增强

- [x] **条件分支标注**: 文本/JSON 路径保留 `condition` / `true_condition`；图视图已移除
- [x] **跨时钟域统计**: `timing` 保留汇总；CDC 标注与 C 树已移除
- [x] **路径置信度**: 增加 `path_confidence` 分数 (0-1) ✅

#### P2: 高级分析 (后续)

- [x] **条件覆盖率**: 分析哪些条件组合从未触发 (已在 P2-2)
- [x] **Timing Report**: 生成完整时序分析报告 (已在 P3-3)
- [x] **时序报告**: `timing` 报告已由 T1 增加最长组合链量化
- [x] **条件 → covergroup 代码生成**: P2-2 已完成
- [ ] **DOT 可视化**: 历史已完成，2026-12-13 移除，不再排期

---

## 状态

- [x] fan-out 分析增强 (P2-1)
- [x] 条件覆盖率 (P2-2) - ✅ 已完成 (get_condition_coverage)
- [x] 路径分析增强 (P2-3)
- [ ] 多信号批量分析 API (P3-1) - 🟡 历史候选，未排期
- [x] Timing Report Generator (P3-3) - ✅ 已完成，T1 增加最长组合链量化
- [x] DOT Graph Visualization (P3-4) - ⛔ 历史已完成，2026-12-13 移除
- [x] APB PRDATA 路径修复 (P1)
- [x] FSM 内部路径建模 (P1)
- [x] 组合逻辑出边修复 (P1)
- [x] 条件分支标注 (P1) - 文本/JSON 保留，图视图已移除
- [x] 跨时钟域统计 (P1) - CDC 标注/分析已移除
- [x] 路径置信度评分 (P1)