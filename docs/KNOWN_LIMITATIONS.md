# navisv 已知限制（随版本发布）

本文件只写**可观察的输入 → 输出/错误**，不写「某些情况可能有问题」。
机器可读版本见 `navisv capabilities --json`；命令面基线见
`docs/command_surface_baseline.json`。

## 1. 显式不支持的操作

（`navisv capabilities <op>` 返回 `E_UNSUPPORTED_OP` + rc=1）

| op | 输入形态 | 结果 |
|----|---------|------|
| `auto-discover` | 只给顶层文件，期待自动扫描子模块 | `E_UNSUPPORTED_OP`；使用 `--filelist` 显式列出设计文件 |
| `slang-arg-passthrough` | 期待 `--slang-arg/-D` 原样透传 slang | `E_UNSUPPORTED_OP`；新增 slang 开关需显式接线 |
| `incremental-build` | 期待只重建变化模块 | `E_UNSUPPORTED_OP`；当前只有编译输入 hash 的整图级缓存 |
| `real-corpus-ibex` | 期待内置 Ibex/OpenTitan 语料 | `E_UNSUPPORTED_OP`；语料不在发布物中，需在外部环境复测 |

## 2. 输入约束与错误契约

| 输入 | 结果 | 错误码 / 状态 |
|------|------|---------------|
| `-o` 被传给不写文件的命令（如 `timing`） | 路径仍做前置校验，但命令不落盘；不要依赖 `-o` 保存报告 | 无错误（行为限制） |
| `file` 与 `--filelist` 同时提供 | rc=1，`ok=false` | `E_HANDLER_FAILED` |
| 两者都不提供 | rc=1，`ok=false` | `E_HANDLER_FAILED` |
| slang / slang-netlist 二进制缺失或不可执行 | rc=1，`ok=false`，stderr + JSON 双通道 | `E_TOOL_UNAVAILABLE` |
| slang 进程非零返回但 diagnostics 为空（如文件不存在） | rc=1，`ok=false`，stderr 转为错误证据 | `E_HANDLER_FAILED`（业务结果 `result.success=false`） |
| 信号 id 不存在（图完整） | rc=1，`status=not_found` | `E_SIGNAL_NOT_FOUND` |
| 信号 id 歧义 | rc=1，`status=ambiguous`，`errors[0].candidates` 最多 10 项 | `E_AMBIGUOUS_SIGNAL` |
| 图来自失败/降级解析 | rc=1，`status=unknown` | `E_TOOL_UNAVAILABLE` |
| 查询 `capabilities` 的未知 op | rc=1，`ok=false` | `E_INVALID_REQUEST` |
| `-o` 指向任一输入源文件 / filelist | rc=1，`ok=false`，源文件不被改写 | `E_INVALID_REQUEST` |
| `-o` 使用白名单外扩展名（`.exe` 等） | rc=1，`ok=false`，不创建文件 | `E_INVALID_REQUEST` |
| `--dry-run` + `-o` | rc=0，不写文件，stdout 带 `[dry-run]` | 无错误 |
| 调用未在 `docs/command_tiers.json` 登记的 exp 层命令 | rc=1，`ok=false`；需显式 `--allow-experimental` | `E_UNSUPPORTED_OP` |
| 命令已注册但未登记层级（注册表漂移） | rc=1，`ok=false`（防御性兜底） | `E_INVALID_REQUEST` |
| 未登记子命令 | argparse 解析阶段先拒绝，rc=2，无 envelope | 无错误码 |
| `--format` 传 `dot` / `mermaid` / `all` | argparse 解析阶段拒绝（rc=2）；当前仅 `text` / `json` | 无 envelope |
| `-o` 指向已存在目录（对实际写文件的 `ast` / `eco`） | rc=1，`ok=false`，不写入 | `E_HANDLER_FAILED`（运行时 IO 错误；非前置校验） |

## 3. 语义边界

1. **跨文件宏**：默认多编译单元下 `a_defs.svh` 定义的宏在 `b_top.sv` 不可见，
   slang 报 `unknown macro`；使用 `--single-unit` 后两文件视为一个编译单元。
   该开关默认关闭，不改变既有行为。
2. **信号匹配**：CLI 按 精确 → 通配 → 前缀 → 叶子名 解析；唯一叶子名会自动解析
   并在 stderr 提示。Python API 默认 `strict=False`，未命中仍返回空集合（兼容旧行为）。
3. **有界枚举**：`fanin-cone` / `fanout-cone` 默认 work budget 10000；
   depth 或预算耗尽时 `envelope.scope.truncated=true` 并给出 `truncation_reason`。
   空结果不等于「确认不存在」。
4. **风险分析**：centrality 计算异常不再静默置空，`risk` 结果带
   `degraded/degradation_reasons`；`--module` 省略时统计全图。
5. **SVA 对齐**：`sva-align` 只对前 10 个输入端口与前 10 个寄存器抽样，
   `coverage.mode=sampled`；SVA 解析器缺失时 `status=unknown`，不写「未覆盖」。
6. **输出路径**：`-o` 在解析参数后、任何编译/建图之前做危险路径校验（不得指向输入源
   文件或 filelist；白名单外扩展名拒绝），违例 `E_INVALID_REQUEST` + rc=1；
   当前白名单为 `.json/.txt`。实际写文件的命令目前只有 `ast` / `eco`；其他命令即使传
   `-o` 也只做前置校验，不生成文件。`--dry-run` 对写入命令只预览不写。Python API 不
   受 CLI 写入口约束。
7. **输出格式（V/C 裁剪后）**：`--format` 只接受 `text` / `json`；`dot` / `mermaid` /
   `all` 由 argparse 在解析阶段拒绝（rc=2），不再有 bounded-view 图输出口径。
8. **path 口径**：路径结果的 `mode` 取封闭集合 `structural`（图拓扑推导）/
   `data`（netlist 数据流推导）/ `none`（判定无路径）/ `unknown`（依赖缺失），
   `source` 标明 `graph` / `netlist` / `netlist-fallback` / `none` / `unavailable`。
9. **hint ≠ conclusion（口径披露，非结论隔离）**：`verify-map` 按 coverpoint 名命中时
   `has_coverage` / `verify_level` 仍保留旧语义（兼容既有消费者），但输出
   `coverage_mode=name-heuristic`、`coverage_hint` 列出命中名，并用
   `coverage_conclusion_source=name-heuristic` 明示该结论**来自名称启发式而非证据**；
   `eco` 的 `Change.module_guessed` 标记文件名猜测。消费者必须读这三个字段，
   不要把名称启发式当覆盖证明。
10. **ELK 视图（已移除）**：可视化层于 2026-12-13 整体删除，`elk` 命令与
    `--view controlflow/modules` 不复存在；原 `dataflow-reuse` 边语义说明作废。
11. **真实语料证据**：仓库内测试使用合成 RTL fixture；README 中的规模数字
   依赖外部 OpenTitan 路径，证据等级为 runtime，不能当 real-corpus 回归结果。
12. **确定性边界**：`--json` 输出按 key 排序、拒绝集合类无序容器；缓存 key 只看
   文件字节内容（含 include 头文件），`touch` 不改变命中，缓存日志只走 stderr。
   已验证范围是仓库内合成 fixture + 本机 slang；跨 Python/slang 版本与真实语料
   的确定性未验证，见 `docs/CLAIMS.md`。
13. **宣称台账**：README 中每个规模/覆盖数字的证据等级与复现命令登记在
   `docs/CLAIMS.md`；`unverified` 条目不得作为结论引用。

14. **缓存 mtime 字段**：`CacheEntry.mtime` 与 DB `mtime` 列只是写入时记录的人工排查元数据，
    命中判定只看内容 hash（`source_key`）；改回 mtime 判定会破坏 C6 确定性。
15. **`--json` 覆盖**：`ast` / `tools` / `cache` 在 C8 后也输出 envelope（`elk` 已移除）；
    命令面门禁会阻止 `print(f.read())` 一类的裸 stdout JSON 旁路重新出现。
16. **命令入口**：项目没有 pip 安装入口，`navisv` 命令由仓库自带 `bin/navisv` 提供；
    需 `source .navisv_env`（或手动把 `bin/` 加入 PATH），否则请用 `./bin/navisv`
    或 `python3 cli.py`。缺 `networkx` 时 wrapper 会打印当前解释器路径与安装命令。
17. **首次安装**：`docs/GETTING_STARTED.md` 是从零到第一条真实命令的实跑流程；
    使用 `--prefix DIR` 时 `.navisv_env` 指向安装目录里的二进制，而非源码编译目录。
18. **跨模块同名信号（真实语料发现，已修复）**：`ast_analyzer._extract_expr_path()` 曾按
    后缀取第一个同名节点，导致 `top.u_b.q` 的时钟串成 `top.u_a.clk` 且漏报 `top.u_a.q`。
    现按实例作用域优先，并对 generate 下标（`g_core` vs `g_core[0]`）做归一化消歧；
    仍无法唯一确定时返回 unknown，不再静默猜一个。回归见 `tests/test_real_corpus_regression.py`。
19. **`clock-stats` + `--filelist`（已修复）**：入口改为统一 driver 构造，
    JSON 走 envelope、异常走失败报告；不再裸 traceback / 空 stdout（P1-1）。
    原 `cdc` 入口已随 C 树移除。
20. **缓存命中口径（已修复）**：命中时恢复 `design_graph.pkl` 并跳过 `_add_edges`，日志如实声明；
    缓存 key 升 `navisv-cache-v3:` 并纳入 filelist 文本及其源文件字节，不同设计不再串缓存
    （P2-1 与 R4.4 新发现）。代码语义变更后仍需人工 bump 版本前缀，否则可能复用旧图。
21. **`check` 的边界（已修复声明）**：固定使用 `--lint-only`，不检查 package/module 闭合性；
    envelope 现在通过 `scope.check_mode='lint-only'` / `scope.elaborated=false` 明示（P2-2）。
22. **location 路径基准（已修复）**：AST 条件与 netlist fan-in/out 的源码位置统一转绝对路径，
    同一设计从不同 cwd 查询得到相同 location（P2-3）。
23. **`--json` 与 `--format` 的优先级（A1.2 已修复）**：顶层 `--json` 是输出契约开关。
    V/C 裁剪后 `--format` 只保留 `text|json`（`dot/mermaid/all` 随可视化层移除）；
    `_write_output()` 在 `--json` 且无 `-o` 时显式拒绝。`eco` 已接入统一 envelope / rc / `-o` / `--dry-run`（A1.1）。
24. **无 slang 环境的测试行为（A1.4 已修复）**：`test_navisv.py`、`test_single_unit.py` 整模块跳过，
    （原 `test_elk_viewer.py` 已随可视化层移除）；无 slang 时的具体跳过数见最新 pytest 汇总。
    其余文件的 `DesignDriver` 引用在 mock 或纯逻辑分支，未加守卫以免误伤纯逻辑测试。
25. **slang-netlist 输出的跨进程非确定性（外部工具，A2 期间确认）**：同一 RTL 连续两次生成的
    `netlist.json` 字节不同；gpgpum 同一 filelist 用**原代码**两次构建得到 38015 / 38020 条边、
    不同 canonical hash；合成设计中两条并行边的 `location` 会互换。因此「同一真实语料跨进程图指纹
    逐位相同」不是可验收口径；`scripts/check_graph_fingerprint.py` 校验的是**固定合成图上的序列化规则**，
    不承诺外部工具产物的逐位稳定。A2 的语义等价由定向测试 + 门禁 + 真实语料 envelope 检查保证。
26. **A2 热路径索引（已修复）**：`_add_edges` 以 `out_edges_by_id` 取代传播阶段全表扫描，
    `_enrich_edges_with_conditions` 以 `by_dst` 取代按信号全表扫描，路径追踪只读入边，
    `DesignGraph` 惰性复用单个 `PathTracer`，缓存命中且图已恢复时跳过 AST/Netlist JSON 重解析。
    索引均保持原插入顺序；分析器版本变化仍需人工 bump 缓存 key 前缀。
27. **A3 运行时分层（已修复）**：`format_cli_json` / `report_failure` / `build_design_driver` /
    `_resolve_design_input` 等公共服务下沉到 `navisv/runtime.py`，`cli.py` 只再导出；
    `graph` 层不得再 `from cli import` 或从包门面取 `DesignDriver`，由机械门禁拦截。
28. **A3 建图模板与边类型口径（已修复）**：21 份 CLI 建图模板和 clock-stats/eco 的
    graph handler 统一走 `runtime.design_session()`（临时目录生命周期集中管理）；
    已注册但无 handler 的命令显式 rc=1。`ast_analyzer` / `temporal_analyzer` /
    `clock_stats` 的时钟/复位边类型改用 contracts 常量，静态探针防回退。
29. **A4 安全拆分与未做的大拆分（设计决策）**：A4 只做了三处可逐字节验证的归属调整——
    Markdown 报告纯函数化、后缀索引与 scope 打分共享、基础 DOT 渲染迁入 `graphviz_exporter`
    （该 exporter 已随 V 树移除，历史拆分记录保留）；四入口的排序/歧义/四态契约均原样保留。
    `DesignGraph` / `ASTAnalyzer` / `cli.main()` 的整体 mixin 拆分暂缓：
    `self.__signal_conditions` 的 name mangling 依赖所属类名，移入 mixin 会失效；
    要拆必须先改公开访问器并兼容 pickle 缓存对象。`DesignGraph` 还被 pickle 缓存，
    新增惰性字段（如 `_node_suffix_index`）必须 `getattr` 兜底旧缓存。
30. **共享后缀索引的口径边界（A4.2）**：`SuffixIndex` 只建"叶子名 → 路径"索引，
    `suffix_matches` 在候选内按整段后缀过滤，不合并各入口的排序口径；
    generate 下标归一化仍保留两套实现（`path_utils._segment_key` 只去尾部数字下标，
    `ast_analyzer._norm_scope_part` 去掉任意 `[` 之后内容），`score_by_scope` 以 `norm_fn`
    参数接收调用方口径，不在底层统一。
31. **最长组合链的搜索上限（T1）**：`timing` 的 `comb_chains` 从寄存器/输入端口出发，
    只穿过非时序节点并排除 clock/reset 边；为避免真实设计中的组合环导致枚举爆炸，
    单链默认最多展开 16 跳（`summary.comb_chain_max_hops`）。因此该指标是**有上限的最长链**，
    不是无条件全局最长；更深链需要显式放宽上限并重新评估耗时。
32. **大小写不敏感回退的歧义口径（C1）**：精确大小写命中永远优先；大小写不敏感只在
    敏感匹配全部失败后按 精确 → 通配 → 前缀 → 叶子名 顺序回退。若回退命中多个候选，
    `canonicalize_signal` 仍报 `ambiguous`，`resolve_path_alias` 保持原输入不静默选边。
    SystemVerilog 本身大小写敏感，`top.Data` 与 `top.data` 是两个真实信号，不会被合并。
33. **interface/modport 建模边界（M1）**：`extract_interface_model` 只识别 slang AST 中
    `ifaceInstance` 可解析到实例路径的 `InterfacePort`；未解析的绑定记入
    `unresolved_bindings`，不猜测连接。建模只给 netlist 已产生的节点/边加标记
    （`via='interface'` / `cross_module=True`），**不新增图节点或图边**；因此接口数组、
    嵌套 interface 端口、跨编译单元的隐式连接仍不参与建模。`is_cross_module()` 的
    历史口径（路径首段不同）未变，接口视图的跨模块判定走 `DesignGraph.is_interface_cross_module()`。

## 4. 变更规则

新增「不支持项」必须同时改：`UNSUPPORTED_OPS`（`cli.py`）、本文件、
`docs/command_surface_baseline.json`、契约测试；只改文档不算生效。

## 5. 分层与完成判定（C8）

- 命令层级是封闭集合 `core / view / exp / dev / out`，注册表
  `docs/command_tiers.json` 是唯一真相源；`capabilities --json` 输出
  `command_tiers` / `tier_definitions`，命令面门禁会校验覆盖完整性。
- `out` 层当前为空：任何具有对外副作用的命令新增前必须有独立审查存档与完成记录。
- 「完成」由 `scripts/check_completion.py` 机械判定：全量测试记录、门禁结果、
  语义契约影响说明、CLAIMS 台账、独立审查原文存档、真实语料 `unverified` 标注、
  发布状态，缺一即 rc=1。详见 `docs/COMPLETION_CHECKLIST.md`。

