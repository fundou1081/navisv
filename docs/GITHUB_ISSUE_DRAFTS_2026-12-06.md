# GitHub Issue 草稿（7 条，未发布）

> **状态更正（2026-12-07, C6/P16）**：下文各条的「未提交」是拟稿时的快照。
> F0–F4 已推送到 `origin/main`（`03c85cc`/`37c3ba4`/`3d55df4`/`7ccac01`）；
> C0–C8 契约修复亦于同日推送（`3449e18`/`8789a93`/`b690362`）。
> 因此下文「已修复，未提交」应按「已修复且已推送」理解，原句保留为历史快照。
> 但这些仍是**本地草稿**：按约定未创建任何真实 GitHub issue，也未回填编号。

> 来源：`issue_reports/navisv_issues.md`（2026-12-03 联调报告）。
> 用户确认：**只准备本地草稿，不访问 GitHub、不创建真实 issue**。
> 状态字段对应 `docs/FIX_PLAN_2026-12-04.md` 的 F0–F4 执行记录（第 10–14 节）。

---

## Draft 1 — 未知信号名与“确实没有驱动”返回完全一样（空 + rc=0）

- Labels: `bug`, `priority: high`
- 状态：**已在本地修复（F2）**，未提交
- 计划：FIX_PLAN §12

### 现象
`navisv info/trace/fanin-cone` 查询未知信号、叶子名、短前缀或 typo 时返回空结果与真实“没有驱动”完全一致，CLI 退出码仍为 0。真实 id 可得 25 个驱动，其他形态一律 0。

### 复现（原始报告环境）
1. 编译 ibex_core 设计图。
2. 对真实 id、`rf_reg_q`、`typo` 分别执行驱动查询。
3. 后三者均返回空，rc=0，无法区分“没找到”与“没有驱动”。

### 期望
- API：`strict=True` 时抛出 `SignalNotFoundError` / `AmbiguousSignalError`，异常带候选。
- CLI：stderr 输出候选（最多 10 个），退出码非 0，JSON 结果带 `status` / `error` / `candidates`。
- 四级解析：精确 → 通配 → 前缀 → 叶子名；歧义必须显式报错。

### 本地修复
`DesignGraph.canonicalize_signal()`、`navisv/graph/signal_errors.py`、CLI `resolve_cli_signal()`；32 个新增测试覆盖。

---

## Draft 2 — 使用 `--scope` 时 AST 被解析成空树且静默成功

- Labels: `bug`, `priority: high`
- 状态：**已在本地修复（F2）**，未提交
- 计划：FIX_PLAN §12

### 现象
slang `--ast-json-scope TOP` 输出没有 `design` 键，旧 `ASTParser._build_tree()` 取到空 dict，root 变成 `''/Unknown`、children=0，但命令仍成功。

### 期望
无 `design` 键时把整个 JSON 根作为 design 根；full 与 scope 两种形状都应产生可查询的 AST 树。

### 本地修复
`ASTParser._build_tree()` 兼容两种 JSON 形状；用 slang 11.0.0 实测 full=Root/2 children、scope=Instance/1 children。

---

## Draft 3 — 图里约一半节点是前缀重复拼接出来的孤儿

- Labels: `bug`, `priority: high`
- 状态：**已在本地修复（F3，synthetic 验收）**，未提交
- 计划：FIX_PLAN §13
- 待补：Ibex 真实语料复测

### 现象
ibex_core 图：2669 节点 / 8096 边，孤立节点 1306（49%），1240 个 id 含重复段，其中 1177 个是孤儿；同一叶子名最多对应 31 个 id。样本：`ibex_core.ibex_core.ibex_core.core_busy_o`。

### 根因（本地定位）
1. `_build_symbol_map()` 无条件为 `edge.symbol.path` 建 placeholder，但这些节点从不作为边端点。
2. `_add_named_nodes()` / `_add_edges()` 直接使用原始 path，重复前缀进入图。
3. `ASTParser._parse_node()` 逐层拼接 `parent_path.name`。
4. `run_risk()` 自动推断首个模块前缀，导致过滤后计数与直接数图不一致。

### 期望
一个信号只有一个规范 id；原始 id 保留为 alias 可查；孤儿只保留真实未连接信号；risk 报数与原始图一致或显式标注范围。

### 本地修复
`navisv/path_utils.py` 全链路规范化；placeholder 只在必要时生成；`RiskReport` 增加全图/范围双口径；`scripts/probe_graph_health.py` 可复测真实设计。

---

## Draft 4 — 安装脚本里 slang-netlist 仓库地址 404

- Labels: `bug`, `priority: blocker`
- 状态：**已在本地修复（F0）**，未提交
- 计划：FIX_PLAN §10

### 现象
`scripts/install_dependencies.sh` 使用 `MikePopoloski/slang-netlist`，GitHub API 返回 404；真实仓库为 `jameshanlon/slang-netlist`。

### 期望
默认 URL 可用；允许覆盖；clone 失败打印日志且退出码非 0；Windows checkout 后脚本仍可执行。

### 本地修复
默认仓库改为 `jameshanlon/slang-netlist`；新增 `--netlist-repo`；失败打印末尾日志；新增 `.gitattributes` 与 CRLF 检测。

---

## Draft 5 — CLI 未暴露 `--single-unit`，Ibex 这类设计编不过

- Labels: `enhancement`, `priority: medium`
- 状态：**已在本地修复（F1）**，未提交
- 计划：FIX_PLAN §11
- 待补：Ibex 真实语料复测

### 现象
多文件真实设计依赖跨文件宏与 include；不加 single-unit 报 `unknown macro`，无法完成编译。

### 期望
所有设计子命令支持 `--single-unit` / `--no-single-unit`，opt-in 默认 False；AST、netlist、缓存 key 全链路一致。

### 本地修复
`cli.py` 统一 helper；`NetlistDriver` / `SlangDriver` / `CacheManager` 透传 single_unit；15 个新增测试覆盖命令、include、缓存隔离。

---

## Draft 6 — `registers` 触发 navisv 自家的 DeprecationWarning

- Labels: `bug`, `priority: low`
- 状态：**已在本地修复（F4）**，未提交
- 计划：FIX_PLAN §14

### 现象
CLI 与 examples 直接访问 `dg._signal_conditions`，触发项目自己发出的废弃警告；PathTracer / CoverageAnalyzer 还绕过 name mangling 读私有字段。

### 期望
内部调用零 DeprecationWarning；公开 API 提供单信号与全量条件访问；外部访问旧属性仍保留废弃警告以兼容。

### 本地修复
新增 `DesignGraph.get_all_signal_conditions()`；清理 CLI / examples / PathTracer / CoverageAnalyzer / 诊断脚本的私有旁路；新增静态与 CLI 告警测试。

---

## Draft 7 — 没有 `.gitattributes`，Windows checkout 后安装脚本变 CRLF

- Labels: `bug`, `priority: low`
- 状态：**已在本地修复（F0）**，未提交
- 计划：FIX_PLAN §10

### 现象
Windows checkout 把 shell/Python 文件转成 CRLF；WSL 执行报 `$'\r': command not found`，但脚本退出码仍为 0。

### 期望
仓库固定文本文件为 LF；脚本执行前检测 CR 并以非 0 退出，错误信息可读。

### 本地修复
新增 `.gitattributes`（`*.sh` / `*.bash` / `*.py` → `eol=lf`）；安装脚本开头 CRLF 检测；实测人为转 CRLF 后 rc=1。

---

## 发布映射（供后续人工执行）

| Draft | 对应修复阶段 | FIX_PLAN 章节 | 本地状态 |
|---|---|---|---|
| 1 | F2 | §12 | 已修复，未提交 |
| 2 | F2 | §12 | 已修复，未提交 |
| 3 | F3 | §13 | 已修复（synthetic），未提交 |
| 4 | F0 | §10 | 已修复，未提交 |
| 5 | F1 | §11 | 已修复（synthetic），未提交 |
| 6 | F4 | §14 | 已修复，未提交 |
| 7 | F0 | §10 | 已修复，未提交 |

发布后应把真实 issue 编号回填到本文件与 `FIX_PLAN` 的对应章节。
