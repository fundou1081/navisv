# navisv

> 基于 slang 的 SystemVerilog 语义导航工具，为 AI Agent 提供 RTL 调试能力

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-869%20passed-brightgreen.svg)](#测试状态)

navisv 将 RTL 设计转化为结构化查询，让 AI Agent 能够直接回答：
- 这个信号从哪来？到哪去？
- 这个变量被哪些约束限制？
- 这个 coverpoint 的 bin 定义合理吗？
- **哪些关键信号还没有被验证覆盖？** ← navisv 独有的能力

## ✨ 核心特性

- **路径追踪** - 两点间完整路径，自动识别时序/组合/条件关系
- **验证覆盖缺口检测** - 自动发现未覆盖的高风险信号
- **CDC 跨时钟域分析** - 识别跨时钟域路径、同步器缺失
- **约束 / CoverGroup / SVA 查询** - 三者交叉验证
- **多格式可视化** - Graphviz DOT / Mermaid 两重输出，支持 CDC 高亮
- **Python API + CLI 双接口** - Agent 可编程、设计师可直接调用

## 📑 目录

- [🔥 杀手级应用: 验证覆盖缺口检测](#-杀手级应用-验证覆盖缺口检测)
- [从零上手（实跑验证）](docs/GETTING_STARTED.md)
- [快速上手](#快速上手)
  - [1. 安装依赖](#1-安装依赖)
  - [2. 5 分钟上手](#2-5-分钟上手)
  - [2.5 图形可视化 (DOT / Mermaid)](#25-图形可视化-dot--mermaid)
- [3. Python API (推荐 Agent 使用)](#3-python-api-推荐-agent-使用)
- [能力总览](#能力总览)
- [功能一览](#功能一览)
- [实际效果示例](#实际效果示例)
- [API 参考](#api-参考)
- [CLI 命令速查](#cli-命令速查)
- [架构](#架构)
- [测试状态](#测试状态)
- [项目结构](#项目结构)
- [环境要求](#环境要求)
- [许可证](#许可证)

## 🔥 杀手级应用: 验证覆盖缺口检测

> "我写了这么多 assertion 和 covergroup，到底哪些关键信号还没被覆盖到？"

navisv 用 **risk + verify-map** 工作流回答这个问题。

```bash
python3 examples/verify_coverage_workflow.py top.sv -I ./RTL/
```

**工作原理:**

```
Step 1: navisv risk    →  找出 critical/high 风险信号 (功能+时序复杂度)
Step 2: navisv verify-map →  检查这些信号有没有 SVA 或 CoverGroup 覆盖
Step 3: 输出待验证清单   →  "这 5 个高风险信号完全没有覆盖"
```

**实际输出:**
```
⏱️ Step 1: 风险分析
高风险信号 (24 个):
  reg_data_o     综合=88.0  critical  高入度(12), 大Fan-in锥(117)
  tx_fifo_rd_en  综合=83.5  critical  中出度(5), 大Fan-in锥(117)
  next_state    综合=82.5  critical  高入度(19), 高出度(14)

时序关键路径 (Top 3):
  1: uart_rst_n → stop_bit → curr_state → tik_count → parity_bit → uart_tx_o (深度=8)

🔍 Step 2: 覆盖缺口检测
  🔴 未覆盖: 0    🟢 双覆盖: 0

📋 Step 3: 高风险信号覆盖状态
  ✅ 所有高风险信号已覆盖

✅ 工作流完成
```

**覆盖状态图 (verify-map 输出):**
```
🔴 红色节点 = 没有 SVA 也没有 CoverGroup
🟡 黄色节点 = 只有 SVA assertion
🔵 蓝色节点 = 只有 CoverGroup
🟢 绿色节点 = SVA + CoverGroup 双覆盖
```

查看具体用例: `examples/verify_coverage_workflow.py`

详细文档: `docs/verification_coverage_analysis.md`

## 快速上手

### 1. 安装依赖

**第 0 步 — 获取代码与 Python 依赖**（一键脚本只编译 C++ 工具链，不装 Python 依赖）:

```bash
git clone https://github.com/fundou1081/navisv.git && cd navisv
python3 -m pip install -r requirements.txt      # 唯一运行时依赖: networkx
python3 -c "import networkx; print(networkx.__version__)"
```

> 必须用 `python3 -m pip`，不要写裸 `pip`：两者指向不同解释器时，装完仍会报
> `ModuleNotFoundError: No module named 'networkx'`。`bin/navisv` 遇到缺依赖会
> 打印当前解释器路径与修复命令。

**推荐方式 — 一键编译脚本 (跨平台):**

```bash
# 编译 slang + slang-netlist (Release 模式, 自动并行)
./scripts/install_dependencies.sh

# 编译完后 source 环境变量（同时把仓库 bin/ 加进 PATH）
source .navisv_env

# 验证（三种写法等价）
navisv --json tools
./bin/navisv --json tools
python3 cli.py --json tools
```

`navisv` 命令由仓库自带的 `bin/navisv` 提供，**不需要 pip 安装本项目**；
未 `source .navisv_env` 时，本文后面的 `navisv ...` 示例请改用 `python3 cli.py ...`。
完整从零流程（含实跑输出与排错表）见 [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)。

**支持的平台:**

| 平台 | 包管理器 |
|------|---------|
| macOS (arm64 / x86_64) | Homebrew |
| Linux (Ubuntu/Debian) | apt |
| Linux (Fedora/RHEL) | dnf / yum |
| Linux (Arch/Manjaro) | pacman |
| Linux (Alpine) | apk |
| Linux (openSUSE) | zypper |
| Linux (WSL) | 同 Linux |
| Windows (Git Bash / MSYS2) | choco / scoop / winget |
| Windows (Cygwin) | choco / scoop |

脚本会自动:
- 检测平台和 CPU 核心数
- 检测已安装的 C++ 编译器 (clang++ / g++ / MSVC)
- 处理 Windows 的 .exe 后缀差异
- 提示适合当前平台的依赖安装命令

**脚本高级用法:**

```bash
./scripts/install_dependencies.sh --clean         # 清理后重新编译
./scripts/install_dependencies.sh --debug         # Debug 构建
./scripts/install_dependencies.sh --prefix /opt/navisv/bin   # 安装到指定目录
./scripts/install_dependencies.sh --skip-netlist  # 只编译 slang
./scripts/install_dependencies.sh --netlist-repo https://github.com/jameshanlon/slang-netlist.git  # 覆盖 slang-netlist 来源
./scripts/install_dependencies.sh --help          # 查看所有选项

# 默认 slang-netlist 来源: https://github.com/jameshanlon/slang-netlist.git
# 原 MikePopoloski/slang-netlist 已失效 (404)；上游再次迁移时用 --netlist-repo 覆盖。
```

**编译单元与 include 语义:**

```bash
# 跨文件宏: a_defs.svh 定义 `DATA_W，b_top.sv 直接使用（没有 `include）
# 默认多编译单元会报 unknown macro；加 --single-unit 后两个文件视为同一编译单元
navisv check a_defs.svh b_top.sv                    # 失败
navisv check --single-unit a_defs.svh b_top.sv      # 成功

# --no-single-unit 可显式恢复默认行为；所有接受设计文件的子命令都支持该开关
navisv registers --single-unit -F core.f        # filelist 同样支持
```

Python API 对应 `DesignDriver(files, single_unit=True)`；该开关会同时传给 slang 与 slang-netlist，并计入缓存 key，不会与默认模式串用缓存。默认 `False`，不改变现有行为。

include 搜索路径有两种写法，可同时使用：

- `--include DIR` / `-I DIR`：显式传入 slang（全局参数，放在子命令之前；`elk` / `eco` 也接受子命令后的 `-I`）。
- filelist 里的 `+incdir+DIR` / `-I DIR`：由 slang `-F` 解析；相对路径基于 filelist 所在目录。

两者同时出现时，`-I` 指定的目录先进入搜索路径。当前没有通用的 `--slang-arg` 原样透传参数，新增 slang 开关需要显式接线。

**手动方式 (不推荐):**

```bash
# 前置条件: cmake, C++ 编译器
# macOS: xcode-select --install
# Ubuntu: apt install cmake g++

# Python 依赖（用同一个解释器）
python3 -m pip install -r requirements.txt

# 编译 slang (SystemVerilog 前端)
git clone https://github.com/MikePopoloski/slang.git
cd slang && cmake -B build && cmake --build build -j$(nproc)
export NAVISV_SLANG_BIN=$(pwd)/build/bin/slang  # cmake 构建产物

# 编译 slang-netlist (网表提取, DesignGraph 需要)
# 注意: slang-netlist 依赖 slang, 请先编译 slang
git clone https://github.com/jameshanlon/slang-netlist.git
cd slang-netlist && cmake -B build && cmake --build build -j$(nproc)
export NAVISV_NETLIST_BIN=$(pwd)/build/tools/driver/slang-netlist
```

手动方式不会生成 `.navisv_env`；回到 navisv 仓库根目录后，用
`./bin/navisv` / `python3 cli.py` 即可，或自行把仓库 `bin/` 加入 PATH。

### 2. 5 分钟上手

以下命令可直接运行：仓库自带可编译的最小设计 `examples/e2e_rtl_to_coverage.sv`，
不需要先准备自己的 `design.sv`。换成自己的设计时把 `SV` 指过去即可。

```bash
SV=examples/e2e_rtl_to_coverage.sv

python3 cli.py --json check "$SV"                 # 语法检查
python3 cli.py --json registers "$SV"             # 寄存器列表
python3 cli.py --json info "$SV" e2e_coverage_demo.data_in
python3 cli.py --json trace "$SV" e2e_coverage_demo.data_in e2e_coverage_demo.data_out
python3 cli.py --json constraints "$SV"           # 随机约束
python3 cli.py --json cg-list "$SV"               # covergroup / coverpoint / bins
python3 cli.py --json risk "$SV"                  # 风险分析
```

`--json` 的 stdout 永远是同一个 envelope（`schema_version / ok / op / result /
errors / status / scope / params`），`rc` 与 `ok` 一致；诊断日志走 stderr。
其他命令见 [CLI 命令速查](#cli-命令速查)。

### 2.5 图形可视化 (DOT / Mermaid)

navisv 支持生成带信号关系的可视化图，**每个节点 = 信号，每个边 = 数据/时钟/条件关系**。

```bash
# ── DOT 格式（Graphviz，适合生成高清 PNG）────────────────────────
# 1. 风险分析图
navisv dot design.sv -o /tmp/risk.dot
dot -Tpng /tmp/risk.dot -Gbgcolor=white -o /tmp/risk.png

# 2. 验证覆盖图
navisv dot design.sv -s top.fifo -o /tmp/fifo.dot
dot -Tpng /tmp/fifo.dot -Gbgcolor=white -o /tmp/fifo.png

# 3. CDC 高亮（跨时钟域路径用粉红粗边标注）
navisv dot design.sv --cdc-highlight -o /tmp/cdc.dot

# ── Mermaid 格式（可直接粘贴到 GitHub / Typora / 飞书）─────────
navisv mermaid design.sv -o /tmp/design.mmd
# 或直接输出到标准输出
navisv mermaid design.sv -s top.submodule --cdc-highlight

# ── 其他分析命令（均支持 --cdc-highlight）──────────────────────
navisv temporal design.sv --cdc-highlight        # 时序关系图
navisv risk design.sv --cdc-highlight           # 风险分析图
```

**布局选项**:
| 参数 | 效果 |
|------|------|
| `--rankdir LR` | 左右排列（默认，输入靠左，输出靠右） |
| `--rankdir TB` | 上下排列（深图/层级结构） |
| `--subgraph X` | 只显示指定子模块（过滤节点数量） |
| `--cluster-depth N` | 模块聚类深度（默认2，即子模块级别） |
| `--no-legend` | 隐藏图例面板 |

**图例说明:**

| 节点颜色 | 含义 |
|---------|------|
| 🔴 红色 | critical (风险≥80) |
| 🟠 橙色 | high (风险≥60) |
| 🟡 黄色 | medium (风险≥40) |
| 🟢 绿色 | low (风险<40) |

| 边样式 | 含义 |
|--------|------|
| 🔵 蓝虚线 | 组合逻辑驱动 |
| 🔴 红粗线 | 寄存器时钟驱动 |
| 🟠 橙实线 | 条件控制 |
| ⚡ 粉红粗线 | CDC 跨时钟域路径（需加 `--cdc-highlight`） |
| ⚪ 虚线 + 跨模块 / `[跨]` | 跨顶层模块路径（DOT/Mermaid/ELK 三视图一致；优先级高于线型语义） |

### 实际测试效果

在真实 UART 控制器项目上测试的图形输出:

**uart_controller 全局视图（完整节点，无限制）**
![risk-LR](docs/img/UART_risk_LR.png)
*风险图 LR — 163KB，Input/Output Port 左右对齐，polyline 柔和折线，正方比例*

**子模块分析示例（uart_tx 状态机）**
```bash
# 只看 uart_tx 子模块，带 CDC 高亮
navisv dot design.sv -s uart_controller.uart_tx --cdc-highlight -o /tmp/uart_tx.dot
dot -Tpng /tmp/uart_tx.dot -Gbgcolor=white -o /tmp/uart_tx.png
```

**生成命令对照表**:

| 命令 | 输出格式 | 适用场景 |
|------|---------|---------|
| `navisv dot` | Graphviz DOT | 高清 PNG、专业报告 |
| `navisv mermaid` | Mermaid | 快速预览、嵌入文档 |
| `navisv temporal` | DOT + Mermaid | 时序路径分析 |
| `navisv risk` | DOT + Mermaid | 风险等级分析 |

| 项目 | 节点数 | risk 图大小 | 特点 |
|------|--------|-----------|------|
| UART | ~150 | 163KB | Input/Output Port 左右对齐，正方比例 |
| pipeline | 75 | 21KB | 轻量快速 |
| chipsonar | 115 | 44KB | 中等规模 |

**Python API (更灵活):**
```python
from navisv import DesignDriver
from navisv.graph.risk_analyzer import RiskAnalyzer
from navisv.graph.graphviz_exporter import export_risk_dot, export_risk_mermaid

dd = DesignDriver(['design.sv'], output_dir='/tmp/navisv_out', include_dirs=['./'])
dd.build()

analyzer = RiskAnalyzer(dd.design_graph, 'top')
analyzer.analyze()

# DOT (Graphviz) - 适合生成高清图
dot = export_risk_dot(
    dd.design_graph,
    module_prefix='top',
    max_nodes=100, max_edges=200,
    rankdir='LR',              # 布局方向: LR/TB/BT/RL
    cdc_highlight=True,         # CDC 路径高亮
    show_legend=True,           # 显示图例
    cluster_depth=2,            # 模块聚类深度
)

# Mermaid - 适合粘贴到文档
mmd = export_risk_mermaid(
    dd.design_graph,
    module_prefix='top',
    max_nodes=80,
    rankdir='LR',
    cdc_highlight=True,
)

# 验证覆盖图
from navisv.graph.verify_mapper import VerifyMapper
from navisv.graph.graphviz_exporter import export_verify_dot
mapper = VerifyMapper(dd.design_graph)
vreport = mapper.analyze('top')
dot = export_verify_dot(
    dd.design_graph,
    module_prefix='top',
    max_nodes=100,
    verify_report=vreport,
    rankdir='LR',
    cdc_highlight=True,
    show_legend=True,
)
```

| 参数 | 说明 |
|------|------|
| `module_prefix` | 模块前缀，按模块筛选节点 |
| `max_nodes` | 最大节点数，按度数排序裁剪 |
| `max_edges` | 最大边数，按重要性排序裁剪 |
| `rankdir` | 布局方向: `LR`（左右，默认）/ `TB`（上下）/ `BT`/`RL` |
| `cdc_highlight` | `True` 时高亮 CDC 跨时钟域路径（粉红粗边） |
| `show_legend` | `True` 时显示图例面板（默认） |
| `cluster_depth` | 模块聚类深度（默认2，子模块级别） |
| `verify_report` | verify-map 的报告，用于着色覆盖状态 |

### 3. Python API (推荐 Agent 使用)

```python
from navisv import DesignDriver

dd = DesignDriver(['design.sv'])
dd.build()

# 信号路径
dg = dd.design_graph
dg.trace_full_path('top.src', 'top.dst')

# 约束查询
cg = dd.constraint_graph
cg.get_constraints_for_variable('pkg.Class.var')

# SVA 提取
sva = dd.sva
for a in sva.assertions:
    print(f'{a.kind}: {a.expression}')

# UVM 结构
uvm = dd.uvm_tb
uvm.get_port_connections()

# 调用图
call = dd.call_graph
call.to_mermaid()
```

## 能力总览

navisv 提供 9 大能力模块，覆盖 RTL 设计分析的完整链路：

## 功能一览

| 功能 | CLI 命令 | 说明 |
|------|----------|------|
| **信号路径追踪** | `trace` | 两点间完整路径，含时序和条件 |
| **信号分析** | `info` | fan-in/fan-out/条件列表 |
| **约束查询** | `cvar` / `ccons` / `crel` | 变量↔约束关系 |
| **CoverGroup 分析** | `cg-list` / `cg-check` / `cg-quality` | bins 一致性 + 质量评估 |
| **SVA 提取** | (Python API) | 从 AST 提取 assert/assume/cover/restrict |
| **UVM TB 结构** | (Python API) | 组件层级/Sequence/Port/config_db/plusargs |
| **调用图** | (Python API) | 函数调用图、fork、randomize 标记 |
| **SVA 生成** | (Python API) | 从信号关系生成 assert property |
| **编译检查** | `check` | 快速语法检查 |
| **时序分析** | `timing` / `fanout` | 时钟域/CDC 分析 |
| **验证覆盖工作流** | `examples/verify_coverage_workflow.py` | **🔥 杀手级: risk + verify-map 缺口检测** |
| **时序关系分析** | `temporal` | 自动发现信号间时序约束 |
| **SVA 时序对齐** | `sva-align` | 检查 SVA 与 RTL 时序一致性 |
| **验证覆盖率地图** | `verify-map` | SVA + Coverage 叠加在信号图上 |
| **信号风险分析** | `risk` | 功能+时序复杂度，风险等级评估 |
| **图形可视化** | `-f dot/mermaid` | **🔥 信号关系图 + 风险/覆盖状态着色** |

---

## 实际效果示例

### 示例 1: 信号路径追踪

```bash
$ python3 cli.py trace uart_controller.sv uart_controller.s_apb_pwdata_i uart_controller.uart_tx.tx_fifo_data_i
```

```
✅ APB WDATA → TX FIFO    path=9  confidence=0.52

路径: s_apb_pwdata_i → apb_interface.s_apb_pwdata_i → ... → uart_tx.tx_fifo_data_i
```

Agent 用这个能力回答："这个 FIFO 数据是从 APB 总线的 pwdata 写入的"。

### 示例 2: 约束查询 (Q1)

```bash
$ python3 cli.py cvar tests/sv/realworld_ethernet.sv ethernet_pkg.packet.ipg
```

```
变量 ipg 的约束 (4):

  packet::C_ipg
    expr: ipg inside { 10:50 }

  packet_bringup::C_bringup
    expr: ipg == 10

  packet_small_ipg::C_ipg
    expr: ipg inside { 1:10 }

  packet_zero_ipg::C_ipg
    expr: ipg == 0
```

Agent 用这个能力回答："ipg 被 4 个约束限制，基类允许 10-50，子类分别覆盖为 10、1-10、0"。

### 示例 3: bin-constraint 一致性检查

```bash
$ python3 cli.py cg-check tests/sv/covergroup_constraint_check.sv \
    cg_check_pkg.dead_bin_cls.data dead_bin_cls.cg cp_data
```

```
data 的一致性检查:

  ⚠️  dead_bin: bin [101:200] 被 constraint 排除, 永远无法 hit
      range: [101:200]
  ⚠️  dead_bin: bin [255:255] 被 constraint 排除, 永远无法 hit
      range: [255:255]
  ⚠️  missing_illegal_bin: constraint 禁止的取值没有标 illegal_bins
      forbidden: [101:255]
```

Agent 用这个能力回答："你的 covergroup 有 3 个问题：2 个死 bin 永远不会 hit，还有 101-255 的值应该标 illegal_bins"。

### 示例 4: true_condition (条件追踪)

```bash
$ python3 cli.py --json trace true_condition.sv true_condition.a true_condition.out_if
```

边上带 `true_condition` 字段：

```json
{
  "src": "a", "dst": "out_if",
  "true_condition": "!!rst_n && sel == 2'b0"
}
```

Agent 用这个能力回答："信号 a 只在 `rst_n` 有效且 `sel==0` 时才会传递到 out_if"。

### 示例 5: covergroup 质量评估

```bash
$ python3 cli.py cg-quality tests/sv/covergroup_quality.sv \
    cg_quality_pkg.data_bad_cls.data data_bad_cls.cg cp_data -t data
```

```
data_bad_cls.data 的质量评估 (score=0.50):

  ⚠️  缺少极值 bin: 建议添加 bins zero = {0}
  ⚠️  缺少极值 bin: 建议添加 bins max = {255}
  ⚠️  bin 数量较少 (2), 建议细化范围划分
```

### 示例 6: 变量间约束关系 (Q3)

```bash
$ python3 cli.py crel tests/sv/realworld_ethernet.sv \
    ethernet_pkg.packet.mac_dst_addr ethernet_pkg.packet.mac_src_addr
```

```
变量关系:
  mac_dst_addr <-> mac_src_addr
  共享约束 (1):
    - C_bringup
```

### 示例 7: SVA 提取 (从 AST 直接解析)

```python
from navisv import DesignDriver

dd = DesignDriver(['design.sv'])
dd.build()
sva = dd.sva

for a in sva.assertions:
    print(f'{a.kind:15s} clk={a.clock} expr={a.expression}')
    if a.disable_condition:
        print(f'  disable iff ({a.disable_condition})')
```

```
Assert          clk=clk  expr: valid |-> ##1 ready
Assume          clk=clk  expr: valid |-> ##[1:3] ready
Assert          clk=clk  expr: valid |-> data != 8'd0
  disable iff (!rst_n)
Assert          clk=clk  prop=p_data_stable  expr: valid |-> ##1 $stable(data)
Restrict        clk=clk  expr: data != 8'hFF
```

Agent 用这个能力回答：“这个模块有哪些 assertion？涉及哪些信号？”

### 示例 8: 调用图 (UVM testbench 分析)

```python
cg = dd.call_graph

# 调用关系
for cls in ['my_pkg.my_seq']:
    for m in cg.get_methods(cls):
        calls = cg.get_calls_from(m['full_path'])
        for c in calls:
            flags = []
            if c['is_randomize']: flags.append('randomize')
            if c['is_constructor']: flags.append('new')
            if c['is_super']: flags.append('super')
            print(f'{m["name"]} -> {c["callee"]} {flags}')

# fork 块
for f in cg.get_forks('my_pkg.my_seq'):
    print(f'fork {[b["callee"] for b in f["branches"]]} {f["join_type"]}')

# 导出
print(cg.to_mermaid())
```

```
body -> body [super]
body -> do_tag []
do_send -> randomize [randomize]
run_phase -> new [new]
run_phase -> body []

fork ['task_a', 'task_b'] join_any
```

Agent 用这个能力回答：“这个 sequence 的执行流程是什么？哪里有 randomize？”

### 示例 9: 完整 UVM Testbench 分析 (真实 UVM 宏)

以 `tests/sv/uvm_full_test.sv` 为例，使用真实 `uvm_component_utils`、`uvm_config_db`、`$value$plusargs`：

```python
dd = DesignDriver(['uvm_full_test.sv'])
dd.build()
uvm = dd.uvm_tb

# 组件层级
for c in uvm.get_components():
    print(f'{c["name"]:20s} type={c["uvm_type"]}')

# config_db 配置流
for f in uvm.get_config_flows():
    print(f'{f["field"]:15s} {f["setter"]} -> {f["getter"]} = {f["value"]}')

# 端口连接
for conn in uvm.get_port_connections():
    print(f'{conn["source"]} -> {conn["target"]}')
```

```
=== 组件 ===
axi_driver       type=uvm_driver
axi_monitor      type=uvm_monitor
axi_scoreboard   type=uvm_scoreboard
axi_agent        type=uvm_agent
my_env           type=uvm_env

=== 层级 ===
axi_agent -> [drv, mon, sqr]
my_env    -> [agt, sb, cov]

=== config_db 配置流 ===
max_retries    my_test -> my_driver = 3
sample_count   my_test -> my_monitor = 100

=== plusargs ===
test:  VERBOSE         -> driver
value: RETRY=%d        -> max_retries

=== Port Connections ===
drv.seq_item_port -> sqr.seq_item_export
agt.mon.ap -> sb.imp
agt.mon.ap -> cov.imp
```

### 示例 10: OpenTitan UART 分析 (真实 IP)

分析 OpenTitan 的 UART IP 模块（示例历史数据：40 个依赖文件、2290 节点；证据等级 runtime / 本机语料，见 CLAIMS.md）：

```python
from navisv import DesignDriver
import tempfile, os, glob

ot = os.path.expanduser('~/my_dv_proj/opentitan/hw/')
include_dirs = [
    ot + 'ip/prim/rtl/',
    ot + 'ip/prim_generic/rtl/',
    ot + 'ip/tlul/rtl/',
    ot + 'ip/uart/rtl/',
    ot + 'top_earlgrey/rtl/',
    ot + 'top_earlgrey/rtl/autogen/',
    ot + 'vendor/lowrisc_ibex/rtl/',
    ot + 'ip/prim_xilinx/rtl/',
]

# 自动收集依赖 (OpenTitan 依赖链 40+ 文件)
def collect_deps(top_file, include_dirs):
    file_index = {}
    for d in include_dirs:
        if os.path.isdir(d):
            for f in glob.glob(d + '*.sv'):
                base = os.path.basename(f).replace('.sv', '')
                file_index.setdefault(base, []).append(f)
    files = [file_index['prim_flop_macros'][0], top_file]
    import re
    for _ in range(20):
        with tempfile.TemporaryDirectory() as od:
            dd = DesignDriver(files, output_dir=od, include_dirs=include_dirs)
            dd.build()
            errors = [d for d in dd._diagnostics if d['severity'] == 'error']
            if not errors:
                return files
            missing = set()
            for d in errors:
                m = re.search(r"unknown (?:class or package|module|macro) '(\w+)'", d['message'])
                if m: missing.add(m.group(1))
            added = False
            for name in missing:
                if name in file_index:
                    p = file_index[name][0]
                    if p not in files:
                        files.insert(0, p)
                        added = True
            if not added: break
    return files

files = collect_deps(ot + 'ip/uart/rtl/uart.sv', include_dirs)

with tempfile.TemporaryDirectory() as od:
    dd = DesignDriver(files, output_dir=od, include_dirs=include_dirs)
    dd.build()
    dg = dd.design_graph

    print(f'节点: {len(dg.graph.nodes)}')  # 2290
    print(f'寄存器: {len(dg.get_registers())}')  # 112

    # 路径追踪: UART RX → FIFO
    r = dg.trace_full_path('uart.cio_rx_i', 'uart.uart_core.rx_fifo_data')
    # P2-4: hops=边数(15)，path_length=节点数(16)；逐边跳序见每个节点的 edge.hop_index
    print(f'status={r["status"]} hops={r["summary"]["hops"]} nodes={r["summary"]["path_length"]}')
```

> 完整示例见 `examples/opentitan_example.md`（本机 OpenTitan 语料不在发布物中，数字见 [CLAIMS.md](docs/CLAIMS.md)）

### 示例 11: 端到端 RTL → Constraint → Coverage 分析

从 RTL 信号出发，追踪到约束和覆盖组，检查约束空间是否被完整覆盖：

```python
from navisv import DesignDriver
import tempfile

dd = DesignDriver(['examples/e2e_rtl_to_coverage.sv'])
dd.build()

dg = dd.design_graph
cg = dd.constraint_graph
ca = dd._covergroup_analyzer

# 1. 信号分析
loads = dg.get_loads('e2e_coverage_demo.data_in')  # 3 个负载（fixture 实测）
r = dg.trace_path('e2e_coverage_demo.data_in', 'e2e_coverage_demo.data_out')
print(f'路径: {r["success"]} nodes={len(r["path"])}')  # True, 7 节点（fixture 实测）
# 注：trace_path 是节点序列，长度为节点数；trace_full_path 的 summary.hops 才是边数。

# 2. 约束分析
for cls in cg.get_classes():
    for c in cg.get_constraints_in_class(cls['name']):
        print(f'{c["name"]}: {c["constraint_body"]}')
# c_data_range: data inside { 0:200 }
# c_mode3_limit: if (op_mode == 2'b11) { data < 100 }
# c_no_zero: data != 8'd0

# 3. 覆盖分析
for cp in ca.get_coverpoints_by_cg('cg_data'):
    bins = ca.get_bins('cg_data', cp['name'])
    for b in bins:
        print(f'{b["name"]}: {b["values"]}')
# low: [1:50], mid: [51:100], high: [101:200], extreme: [201:255]

# 4. 交叉分析: 约束 [0:200] vs bins [0:200] → ✅ 完全覆盖
```

> 完整示例见 `examples/e2e_rtl_to_coverage.py` 和 `docs/e2e_workflow.md`

### 示例 12: Debug 实战 — 信号异常排查

仿真发现信号值异常，用 navisv 快速定位根因：

```bash
# 调试信号
python3 examples/debug_signal.py debug_demo.pipeline_data
```

```python
from navisv import DesignDriver
import tempfile

dd = DesignDriver(['examples/debug_scenario.sv'])
dd.build()
dg = dd.design_graph

signal = 'debug_demo.pipeline_data'

# 向后追踪: 谁影响它?
drivers = dg.get_drivers(signal)
# → [clk, en, mux_out, rst_n]

fanin = dg.get_fanin_cone(signal, depth=5)
# → {clk, data_a, data_b, en, rst_n, sel, mux_out}

# 向前追踪: 它影响谁?
loads = dg.get_loads(signal)
# → [flag, processed]

fanout = dg.get_fanout_cone(signal, depth=5)
# → {flag, processed, result}

# 路径追踪
r = dg.trace_path('debug_demo.data_a', signal)
# data_a → mux_out → pipeline_data (3 跳)

r = dg.trace_path(signal, 'debug_demo.result')
# pipeline_data → processed → result (4 跳)

# 条件分析
cov = dg.get_condition_coverage(signal)
# 条件: rst_n (复位), en (使能)
```

> 完整示例见 `examples/debug_signal.py` 和 `docs/debug_workflow.md`

---

## API 参考

### DesignGraph (信号/路径)

```python
from navisv import DesignDriver

dd = DesignDriver(['design.sv'])
dd.build()
dg = dd.design_graph

# 路径追踪
result = dg.trace_full_path('top.src', 'top.dst')
print(result['path'])           # 路径节点
print(result['summary'])        # 置信度/时钟域/CDC

# 信号信息
info = dg.get_signal_info('top.clk')
print(info['drivers'])          # 驱动源
print(info['conditions'])       # 条件列表

# 寄存器列表
regs = dg.get_registers()

# 信号条件（单信号 / 全量）
dg.get_signal_conditions('top.reg')         # 该信号的条件列表
dg.get_all_signal_conditions()              # {signal: [cond, ...]} 全量副本
```

### ConstraintGraph (约束)

```python
cg = dd.constraint_graph

# Q1: 变量在哪些约束中
cons = cg.get_constraints_for_variable('pkg.Class.var', include_composition=True)
for c in cons:
    print(f'{c["class_name"]}::{c["constraint_name"]}')
    print(f'  body: {c["constraint_body"]}')
    print(f'  expr: {c["direct_exprs"]}')
    print(f'  bit:  {c["bit_range"]}')
    print(f'  cond: {c["is_conditional"]}')

# Q2: 约束影响哪些变量
vars = cg.get_variables_in_constraint('pkg.Class.constraint')

# Q3: 变量关系
rel = cg.get_constraint_relationship('pkg.Class.var_a', 'pkg.Class.var_b')
print(rel['shared_constraints'])
```

### CovergroupAnalyzer (覆盖)

```python
cg = dd.covergroups

# 列出 covergroup
for info in cg.get_covergroups():
    cps = cg.get_coverpoints(info['name'])
    for cp in cps:
        bins = cg.get_bins(info['name'], cp['name'])
        print(f'{cp["name"]}: {[b["name"] for b in bins]}')

# bin-constraint 一致性
issues = cg.check_bin_constraint_consistency('pkg.Class.var', 'cg_name', 'cp_name')
for issue in issues:
    print(f'{issue["type"]}: {issue["reason"]}')

# 质量评估
report = cg.check_coverage_quality('pkg.Class.var', 'cg_name', 'cp_name', signal_type='data')
```

### SVAParser (SVA 提取)

```python
sva = dd.sva

# 列出所有 assertion
for a in sva.assertions:
    print(f'{a.kind} clk={a.clock} expr={a.expression}')
    if a.disable_condition:
        print(f'  disable iff ({a.disable_condition})')

# 列出 property/sequence 定义
for name, prop in sva.properties.items():
    print(f'property {name}')
for name, seq in sva.sequences.items():
    print(f'sequence {name}')
```

### CallGraph (调用图)

```python
cg = dd.call_graph

# 方法列表 (含继承)
methods = cg.get_methods('pkg.my_class')

# 调用关系
calls = cg.get_calls_from('pkg.my_class.body')
for c in calls:
    print(f'{c["callee"]} super={c["is_super"]} randomize={c["is_randomize"]} new={c["is_constructor"]}')

# fork 块
forks = cg.get_forks('pkg.my_class')
for f in forks:
    print(f'fork {f["join_type"]}: {[b["callee"] for b in f["branches"]]}')

# 导出
dot = cg.to_dot()
mermaid = cg.to_mermaid()
```

---

## 🎨 交互式可视化 (navisv elk)

`navisv elk` 用 [elkjs](https://github.com/kieler/elkjs) (Eclipse Layout Kernel 的 JS 实现) 做交互式可视化。输出可以是:

- **HTML** (默认): 自包含 viewer, 带 bundled elkjs (~1.6MB), 离线可用, file:// 协议能开
- **SVG**: 静态 SVG, 可贴到文档里
- **PNG**: SVG → rsvg-convert → 1600px 宽
- **JSON**: ELK JSON dump (给高级用户调 elkjs 客户端)

### 快速上手

```bash
# 默认: dataflow view, HTML viewer, 纯数据流 (过滤 CLOCK/RESET/FF-update 边)
navisv elk design.sv

# 输出 PNG (适合贴到 issue / 文档)
navisv elk design.sv -o out.png

# 关闭 FF-update 边过滤 (跟 Stage 2.7 行为一致, 显示全部边)
navisv elk design.sv --no-filter-clock-reset

# 控制流视图 (always_ff / case / if)
navisv elk design.sv --view controlflow

# 模块架构视图
navisv elk design.sv --view modules

# TOP 方向 (上下布局)
navisv elk design.sv -d DOWN -o out.svg
```

### HTML viewer 交互功能

打开生成的 `.html` 后:

1. **搜索框**: 输入子串 (case-insensitive), 命中节点橙色高亮
2. **节点类型过滤器**: Port / State / Operator / Literal 复选框, 取消勾选淡出
3. **CDC toggle 按钮**: 开关跨时钟域边高亮 (off 时淡出, on 时红色加粗)
4. **点击节点/边**: 底部 info 面板显示完整属性 (kind, direction, file, line, timing 等)

### counter.sv 例子

```bash
$ navisv elk tests/fixtures/elk_counter.sv -o counter.png
✅ ELK 输出: counter.png
  view: dataflow
  filter_clock_reset: True
  direction: RIGHT
  children: 10
  edges: 11
  filtered_edges: 4
  orphan_nodes_removed: 1
```

效果:

![counter.sv navisv elk dataflow view](examples/counter_dataflow.png)

输入端口 (clk, rst_n, enable) 垂直对齐在最左列, count State 在右, 中间是 operators (`!`, `if`, `<=`, `+`, merge, merge) 和 4'b0 literal。

### 3 种视图对比

| 视图 | CLI flag | elkjs 算法 | 数据来源 | 何时用 |
|------|---------|-----------|---------|--------|
| **dataflow** | `--view dataflow` (默认) | `layered` (RIGHT) | `GraphBuilder` + operator/literal 节点 | 看信号怎么从 A 流到 B |
| **controlflow** | `--view controlflow` | `layered` | 关闭 FF 边过滤 | 看 always_ff 触发链 |
| **modules** | `--view modules` | `layered` | 复用 dataflow | 看模块层级 |

> C5 口径：controlflow / modules 尚未提供独立边语义，输出中 `view_semantics=dataflow-reuse` 明示复用关系。

### 9 个选项详解

```
navisv elk <file.sv> [options]

位置参数:
  file                                       SV 设计文件

选项:
  --view {dataflow,controlflow,modules}      默认: dataflow
  --output/-o <path.{html,svg,png,json}>     默认: <basename>.elk.html
  --filter-clock-reset/--no-filter-clock-reset  默认: 开 (纯数据流)
  --max-nodes <int>                          默认: 500
  --scope <module.path>                      子模块聚焦
  --cdc-highlight                            高亮跨时钟域
  --direction {RIGHT,DOWN,LEFT,UP}           默认: RIGHT
  --include/-I <dir>                         slang include 路径
  --preserve-operators/--no-preserve-operators  默认: 开 (Stage 2.5)
```

### Python API

```python
from navisv.graph.graph_builder import GraphBuilder
from navisv.graph.elk_exporter import ElkExporter
from navisv.tools.elk_layout import run_layout_and_render

gb = GraphBuilder(ast, nl, ast_json_path='ast.json',
                  source_files=['design.sv'], preserve_operators=True)
gb.build()

exporter = ElkExporter(
    view='dataflow',
    filter_clock_reset=True,
    cdc_highlight=True,
    max_nodes=500,
).from_graph_builder(gb)

# 输出 HTML (1.6MB, 带 bundled elkjs)
exporter.export_html('/tmp/out.html')

# 输出 SVG/PNG (走 run_layout_and_render)
from navisv.tools.elk_layout import run_elk_layout
from navisv.tools.render_svg import render_svg
elk_json = exporter.to_elk_json()
positioned = run_elk_layout(elk_json, direction='RIGHT')
svg = render_svg(positioned, title='my design', subtitle='...')
```

详见 [docs/ELKJS_SPEC.md](./docs/ELKJS_SPEC.md) 和 [docs/ELKJS_PLAN.md](./docs/ELKJS_PLAN.md)。

---

## CLI 命令速查

```bash
# 信号分析
navisv info design.sv top.clk                    # 信号完整信息
navisv trace design.sv src dst                   # 路径追踪（输出逐跳 hop_index + summary.hops 边数）
navisv fanout design.sv top.clk                  # fan-out 分析
navisv fanin-cone design.sv top.reg              # fan-in 锥
navisv timing design.sv                          # 时序报告

# 约束分析
navisv constraints design.sv                     # 列出所有 class/constraint
navisv constraints design.sv -v                  # 显示约束体内容
navisv cvar design.sv pkg.Class.var              # Q1: 变量在哪些约束中
navisv cvar -c design.sv pkg.Class.var           # Q1: 含组合穿透
navisv ccons design.sv pkg.Class.constraint      # Q2: 约束影响哪些变量
navisv crel design.sv pkg.Class.a pkg.Class.b    # Q3: 变量关系

# CoverGroup 分析
navisv cg-list design.sv                         # 列出 covergroup/coverpoint/bins
navisv cg-list design.sv -v                      # 显示 bins 详情
navisv cg-check design.sv var cg cp              # bin-constraint 一致性
navisv cg-quality design.sv var cg cp -t data    # 质量评估

# 编译检查
navisv check design.sv                           # 语法检查
navisv check -F filelist.f                       # filelist 检查
navisv check --single-unit a.svh b.sv            # 跨文件宏/真实设计

# 交互式可视化 (elkjs)
navisv elk design.sv                             # HTML viewer (默认 dataflow)
navisv elk design.sv -o out.png                  # PNG (rsvg-convert)
navisv elk design.sv -o out.svg --direction DOWN # SVG, 上下布局
navisv elk design.sv --view controlflow          # 控制流视图
navisv elk design.sv --view modules              # 模块架构视图
navisv elk design.sv --no-filter-clock-reset     # 显示全部边 (含 FF-update)
navisv elk design.sv --cdc-highlight             # 高亮跨时钟域

# 风险/覆盖
navisv risk design.sv                            # 风险分析（省略 --module 统计全图）
navisv risk design.sv --module top.cpu           # 限定模块前缀，同时打印全图/当前范围计数
navisv fanin-cone design.sv top.reg              # fan-in 锥
navisv batch-trace design.sv pairs.txt           # 批量路径追踪
navisv coverage design.sv top.reg                # 条件覆盖分析

# 通用
navisv capabilities --json                       # 机器可读能力清单 + 显式不支持项
navisv capabilities trace                        # 查询单个 op 是否支持
navisv --json <command>                          # JSON 输出（错误含 candidates/status）
navisv dot design.sv -o graph.dot --dry-run      # 预览写操作，不落盘
navisv --json dot design.sv                      # scope 里带视图裁剪口径
```

### JSON envelope（C0）

`--json` 输出统一为 versioned envelope，业务数据全部放在 `result`：

```json
{
  "schema_version": "1.0",
  "ok": true,
  "op": "check",
  "result": { "success": true },
  "errors": [],
  "status": "ok",
  "scope": {},
  "params": {}
}
```

错误路径复用异常 `to_dict()`，`errors[].error_code` 来自封闭词汇表
（`E_SIGNAL_NOT_FOUND` / `E_AMBIGUOUS_SIGNAL` / `E_HANDLER_FAILED` 等）。
Python API：`from navisv import make_envelope, ERROR_CODES, STATUSES`。

**canonical ID（C4）**：旧 id / 重复前缀 id 通过 `resolve_path_alias()` 收敛，
默认 API 也解析；条件匹配多义时可用 `get_all_conditions(signal, strict=True)`
获取候选，不再静默取最短。
命令面基线 `docs/command_surface_baseline.json` 与门禁 `scripts/check_command_surface.py`
防止命令集合和输出形状无声漂移。

已知限制随版本发布在 [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)，
机器可读版本由 `capabilities --json` 提供；不支持项返回 `E_UNSUPPORTED_OP`。

**失败语义（C1）**：退出码与 envelope 一致——`ok=true` → rc=0，`ok=false` → rc=1；
operational failure（文件缺失、编译失败、工具不可用）均 rc=1，未知/歧义信号带
`E_SIGNAL_NOT_FOUND` / `E_AMBIGUOUS_SIGNAL` 与候选列表。`navisv check` 编译失败现在
rc=1（此前为 0）。

**四态与截断（C2）**：降级图/依赖缺失时状态为 `unknown`（不是 `not_found`）；
`fanin-cone` 等有界枚举的截断信息进入 `envelope.scope`；`risk` 报告带
`degraded/degradation_reasons`；`sva-align` 抽样口径显式输出，SVA 解析器缺失时
`status=unknown` 而非「未覆盖」。

**口径与只读安全（C5）**：

- `-o` / `--dry-run` 可写在子命令前或后；输出路径在参数解析后立即校验，
  不能覆盖任一输入源文件/filelist，扩展名白名单 `.json/.dot/.mmd/.html/.svg/.png`，
  违例返回 `E_INVALID_REQUEST` + rc=1；`--dry-run` 只打印预览不写盘。
- `dot` / `mermaid --json` 的 `envelope.scope` 声明 `mode=bounded-view`、
  `truncated`、`truncation_reason` 与节点/边覆盖率（默认 200 节点 / 500 边）。
- 路径结果的 `mode` 为封闭集合 `structural` / `data` / `none` / `unknown`，
  `source` 标明证据来源；`verify-map` 的名称猜测改由
  `coverage_mode=name-heuristic` + `coverage_hint` 表达，`eco` 的模块名猜测标
  `Change.module_guessed`；`elk --view controlflow/modules` 在输出中声明
  `view_semantics=dataflow-reuse`。

**确定性与证据（C6）**：`--json` 输出按 key 排序并拒绝集合类无序容器；缓存 key
基于文件字节内容（含 include 头文件），`touch` 不改变命中结果；缓存日志只走 stderr，
stdout 是纯 envelope。不同 `PYTHONHASHSEED` 下 `registers` / `dot --json` 逐字节一致。
规范化图指纹见 `scripts/check_graph_fingerprint.py` 与
`docs/graph_fingerprint_baseline.json`；所有规模/覆盖宣称的复现命令与证据等级见
[docs/CLAIMS.md](docs/CLAIMS.md)（真实语料相关宣称仍标 `unverified`）。

**机械门禁与完成契约（C7/C8）**：`scripts/check_all.py` 统一跑命令面棘轮、
规范化图指纹基线、契约不变量 repo/self-test 四道门禁；`scripts/check_contract_invariants.py`
对每个检查器验证 true-positive / true-negative / mutation / independent-oracle，
关掉检查逻辑后自检必须变红。CI 见 `.github/workflows/contract-gate.yml`。
命令分层注册表 `docs/command_tiers.json` 把 30 条命令登记到五个封闭层级
`core` / `view` / `exp` / `dev` / `out`（当前 `core` 23 / `view` 4 / `dev` 3，
`exp` 与 `out` 为空）；未登记子命令由 argparse 先拒绝，注册表漂移由运行时
`E_INVALID_REQUEST` 兜底；`exp` 命令默认拒绝、需 `--allow-experimental`
（当前无 exp 命令）。独立审查存档与完成判定清单见
[docs/INDEPENDENT_REVIEW_2026-12-07.md](docs/INDEPENDENT_REVIEW_2026-12-07.md)、
[docs/COMPLETION_CHECKLIST.md](docs/COMPLETION_CHECKLIST.md)，
可执行门禁为 `scripts/check_completion.py`。

### 信号解析与错误契约

查询类命令（`info` / `trace` / `batch-trace` / `fanout` / `fanin-cone` / `coverage`）
对信号名做**严格解析**，按 精确 → 通配 → 前缀 → 叶子名 四级匹配图节点：

- 唯一叶子名（如 `busy`）自动解析到完整 id，并在 stderr 提示
- 未命中：stderr 输出 `not found`，退出码非 0；JSON 输出 `{"status":"not_found",...}`
- 歧义（如 `clk` 命中多个实例）：stderr 列出最多 10 个候选真实 id，退出码非 0

```bash
navisv fanin-cone design.sv rdata_xx   # rc=1，stderr: signal "rdata_xx" not found ...
navisv fanin-cone design.sv clk        # rc=1，stderr 列出候选: uart_controller.clk 等
navisv --json fanin-cone design.sv clk # envelope.errors[0].candidates + status=ambiguous
```

Python API 默认保持旧行为（未命中返回 `[]` / `set()`），需要显式失败时传 `strict=True`：

```python
from navisv import DesignGraph, SignalNotFoundError, AmbiguousSignalError

dg.canonicalize_signal('busy')       # {'status':'found', 'matches':[...], 'error':None}
dg.get_drivers('clk', strict=True)   # 未命中抛 SignalNotFoundError，歧义抛 AmbiguousSignalError
exc.candidates                       # 真实节点 id 列表（异常对象上）
```

路径追踪返回 `{result, status, error}` 契约：`status` 为 `found` / `not_found` /
`uncertain`；成功时 `result` 为路径节点列表，失败时为 `None` 且 `error` 给出原因。

**路径规范化与 alias 查询**：图构建时统一折叠重复前缀段、剥离 `$root`、归一
generate 下标；旧 id 保留在节点 `attributes.aliases` 中，查询类 API 仍接受旧 id：

```python
dg.resolve_path_alias('top.top.q')   # → 规范 id 'top.q'（若存在）
dg.node_attr('top.top.q')            # node_attr/has_node/has_edge/edge_attr 均接受 alias
```

**图健康诊断**：真实设计下排查孤儿节点、重复段 id、一名多 id 可用：

```bash
python3 scripts/probe_graph_health.py --netlist netlist.json --ast-json ast.json
# 输出 netlist/symbol/AST 三来源对比：节点、边、孤儿、重复段 id、alias 统计
```

---

## 架构

```
User / AI Agent
     ↓
DesignDriver          # 统一入口
     ↓
┌─────────────────────────────────────────┐
│  Parsers                                │
│    ├── ast_parser.py      (信号/条件)   │
│    ├── netlist_parser.py  (网表)        │
│    ├── constraint_parser.py (约束)      │
│    └── covergroup_parser.py (覆盖)      │
└─────────────────────────────────────────┘
     ↓
┌─────────────────────────────────────────┐
│  Graph Layer                            │
│    ├── design_graph.py    (信号/路径)   │
│    ├── constraint_graph.py (约束查询)   │
│    └── covergroup_analyzer.py (覆盖分析)│
└─────────────────────────────────────────┘
     ↓
slang / slang-netlist
```

### 图结构

**DesignGraph**: NetworkX MultiDiGraph
- 节点: Port / State / Net
- 边: drives / controls + `true_condition` + `edge_kind` + `condition`

**ConstraintGraph**: NetworkX MultiDiGraph
- 节点: Class / Variable / Constraint
- 边: has_var / has_constraint / binds / inherits / member_of

---

## 测试状态

全量：**869 passed**（`python3 -m pytest -q`，2026-12）。

| 模块 | 测试文件 | 数量 |
|------|---------|------|
| ELK 可视化（viewer + exporter + CLI + 渲染） | `test_elk_viewer` / `test_elk_exporter` / `test_cli_elk` / `test_render_svg` | 389 |
| 设计/驱动集成（UART fixture、错误处理） | `test_navisv` / `test_netlist_driver_error` | 57 |
| 约束 + CoverGroup（解析/一致性/质量/条件） | `test_constraint_graph` / `test_covergroup` / `test_cg_constraint_check` / `test_cg_quality` / `test_true_condition` | 106 |
| 信号解析与错误契约 | `test_signal_resolution` | 32 |
| `--single-unit` 编译单元 | `test_single_unit` | 15 |
| 图健康（假 id/孤儿/risk 口径） | `test_graph_health` | 13 |
| SVA（提取 + 生成） | `test_sva_parser` / `test_sva_generator` | 23 |
| UVM（TB 结构 + config_db） | `test_uvm_tb` / `test_uvm_config` | 43 |
| 调用图 | `test_call_graph` | 17 |
| 清理与文档一致性 | `test_f4_cleanup` | 17 |
| 输出契约 / 失败语义 / 命令面棘轮 | `test_contract_envelope` | 20 |
| 四态结果与降级可观测 | `test_contract_c2` | 11 |
| 能力边界与已知限制 | `test_capabilities` | 7 |
| canonical ID 与单一概念权威 | `test_contract_c4` | 9 |
| 口径字段 / 只读安全 / hint≠conclusion | `test_contract_c5` | 12 |
| 确定性 / 证据台账 / 内容 hash 缓存 | `test_contract_c6` | 14 |
| 反事实四件套 / 机械门禁 / CI | `test_contract_c7` | 12 |
| 命令分层 / 独立审查 / 完成契约 | `test_contract_c8` | 14 |
| 首次安装流程 / 命令入口 / 安装脚本契约 | `test_first_use` | 7 |
| 真实语料回归 / P1–P2 契约修复 | `test_real_corpus_regression`, `test_contract_cdc_clock`, `test_ast_cache`, `test_cache_filelist_key`, `test_check_mode`, `test_location_stability` | 14 |
| A1 契约收口 / 输出契约 / 无假成功 | `test_eco_contract`, `test_output_contract`, `test_no_false_success` | 11 |
| A2 热路径索引 / PathTracer 复用 / 缓存快路径 | `test_a2_hotpath` | 6 |
| A3 运行时分层 / 统一建图 runner / 边类型常量 | `test_a3_runtime` | 6 |
| A4 安全拆分 / 共享索引 / DOT 归属统一 | `test_a4_dot_export`, `test_a4_path_index`, `test_a4_report_split` | 14 |

> 修复历史见 [docs/FIX_PLAN_2026-12-04.md](docs/FIX_PLAN_2026-12-04.md)（F0–F4 执行记录）。

---

## 项目结构

```
navisv/
├── cli.py                          # CLI 入口（--single-unit / 严格错误契约 / --json）
├── bin/navisv                      # 命令入口（source .navisv_env 后可直接用 navisv）
├── requirements.txt                # 运行时依赖：networkx
├── README.md                       # 本文件
├── FEATURE_PLAN.md                 # 功能规划
├── docs/
│   ├── FIX_PLAN_2026-12-04.md      # F0–F4 修复计划与执行记录
│   ├── STATUS_AUDIT_2026-12-04.md  # issue 状态体检
│   ├── GITHUB_ISSUE_DRAFTS_2026-12-06.md  # 7 条 issue 草稿
│   └── covergroup_design.md        # CoverGroup 设计方案
├── navisv/
│   ├── config.py                   # 配置
│   ├── path_utils.py               # 路径规范化 + alias registry
│   ├── drivers/
│   │   ├── design_driver.py        # 统一入口（缓存 + single-unit）
│   │   ├── netlist_driver.py       # slang-netlist 驱动
│   │   ├── slang_driver.py         # slang 编译检查
│   │   └── cache_manager.py        # 编译输入 hash 缓存
│   ├── parsers/
│   │   ├── ast_parser.py           # AST 解析（兼容 scope/full AST）
│   │   ├── netlist_parser.py       # 网表解析
│   │   ├── constraint_parser.py    # 约束解析
│   │   └── covergroup_parser.py    # 覆盖解析
│   └── graph/
│       ├── design_graph.py         # 信号/路径查询 + 四级信号解析
│       ├── signal_errors.py        # SignalNotFoundError / AmbiguousSignalError
│       ├── graph_builder.py        # 图构建 + true_condition + 规范 id
│       ├── path_tracer.py          # {result, status, error} 路径契约
│       ├── risk_analyzer.py        # 风险分析（全图/范围双口径）
│       ├── coverage_analyzer.py    # 条件覆盖分析
│       ├── constraint_graph.py     # 约束查询
│       └── covergroup_analyzer.py  # 覆盖分析
├── scripts/
│   ├── install_dependencies.sh     # slang + slang-netlist 一键编译
│   └── probe_graph_health.py       # 图健康诊断（孤儿/重复段/alias）
└── tests/
    ├── sv/                         # 测试用 SV 文件
    ├── fixtures/                   # 合成 RTL fixture（elk_counter / test_sva 等）
    └── test_*.py                   # 869 个测试（见「测试状态」）
```

## 环境要求

- Python 3.9+（实测 3.9.6 / 3.11 / 3.13 均可）
- networkx：`python3 -m pip install -r requirements.txt`
- slang / slang-netlist（编译好的二进制；建图类命令才需要，`check` 只需 slang）
- 命令入口：仓库自带 `bin/navisv`，无需 pip 安装本项目

## 许可证

本项目采用 [MIT 许可证](LICENSE) - 详见 [LICENSE](LICENSE) 文件。

```
MIT License

Copyright (c) 2026 方浩博 (Fang Haobo)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
