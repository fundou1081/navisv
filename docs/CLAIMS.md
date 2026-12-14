# navisv 宣称台账（C6 / P16）

本文件登记 README 与项目文档里**所有带数字的规模、覆盖与能力宣称**。
任何「支持多少」「覆盖多少」「跑过多少」都必须能指向一个可执行的复现命令；
不能复现的必须明确写 `unverified`，不得用合成 fixture 结果冒充真实语料。

## 证据等级

| 等级 | 含义 | 可否写入对外结论 |
|------|------|------------------|
| `fixture` | 仓库内合成 RTL/单测可复现 | 只能说明「fixture 上成立」 |
| `snapshot` | 有入库的基线文件/指纹可机械校验 | 可说明「与基线一致」 |
| `runtime` | 本机一次性运行观察，依赖本机路径/语料/工具版本 | 需附运行日期与环境，不得推广 |
| `real-corpus` | 发布物内可获取的第三方真实设计 + 可重复执行 | 可作规模/覆盖结论 |
| `unverified` | 无复现命令或已与当前实现矛盾 | 不得作为结论 |

新增宣称必须同时加一行到这里；修改数字必须同步本文件的复现命令与状态。

## 台账

| ID | 宣称（出处） | 证据等级 | 复现命令 | 状态 |
|----|--------------|----------|----------|------|
| C-01 | 全量测试 **507 passed**（README:7 badge、README 测试状态章节） | `fixture` | `python3 -m pytest -q` | ✅ verified 2026-12-14（V/C 裁剪 468 + P2-2 9 + T1 9 + C1 11 + M1 10，miniconda Python 3.11） |
| C-02 | 测试状态表分模块数量合计 507（README 测试状态章节） | `fixture` | `python3 -m pytest -q --collect-only`（末行汇总）；按表逐行核对 | ✅ verified 2026-12-14（新增 C1 行 11 项 + M1 行 10 项，28 行合计 507） |
| C-03 | 项目结构注释「507 个测试」（README 项目结构章节） | `fixture` | 同 C-01 | ✅ verified 2026-12-14 |
| C-04 | ~~「9 大能力模块，覆盖 RTL 设计分析完整链路」~~ | `unverified` | 无：「能力模块」无机器可读定义，也无计数器 | ⚠️ 已作废：README 改为能力域描述 + 功能表；机器可读边界以 `navisv capabilities` 为准 |
| C-05 | 命令面共 **26** 条命令（`capabilities --json`，基线文件；V/C 裁剪后从 30 下调） | `snapshot` | `python cli.py --json capabilities`（读 `result.commands` 长度）；`python scripts/check_command_surface.py` | ✅ verified 2026-12-13 |
| C-06 | 「27 个含 `--filelist` 的子命令」（FIX_PLAN:240） | `unverified` | `python - <<'PY' ... PY`（需先定义统计口径） | ⚠️ 历史快照，未与 C5 后的命令面重新核对 |
| C-07 | OpenTitan UART：40 个依赖文件 / 2290 节点 / 112 寄存器 / 15 跳 / 6 个负载 / 5 跳（README:619,675–680,701–703） | `runtime` | `python examples/opentitan_example.md` 中示例（需本机 `~/my_dv_proj/opentitan/hw/`） | ⚠️ unverified as real-corpus：语料不在发布物中，`capabilities real-corpus-ibex` 显式返回 `E_UNSUPPORTED_OP`；README 已改为「示例历史数据」 |
| C-08 | `e2e_rtl_to_coverage.sv` 示例：3 个负载 / 7 跳（README:701–703） | `fixture` | `python examples/e2e_rtl_to_coverage.py` | ✅ verified 2026-12-07：C6 补齐了此前缺失的 `.sv` fixture；旧值 6/5 已按实测修正 |
| C-09 | ~~「3 种视图对比」/「9 个选项详解」~~ | `snapshot` | 无——ELK 可视化层已于 2026-12-13 整体移除，README 对应章节已删除 | ⚠️ 作废（V 树） |
| C-10 | ~~`dot` 默认上限 200 节点 / 500 边~~ | `snapshot` | 无——`dot` 命令与 `run_dot` 已于 2026-12-13 移除 | ⚠️ 作废（V 树） |
| C-11 | 歧义信号 stderr 最多 10 个候选（README:1123） | `fixture` | `python -m pytest tests/test_signal_resolution.py -q` | ✅ verified |
| C-12 | `sva-align` 抽样：前 10 输入端口 / 前 10 寄存器（KNOWN_LIMITATIONS:46） | `fixture` | `python -m pytest tests/test_contract_c2.py -q` | ✅ verified |
| C-13 | `fanin-cone` work budget 10000（KNOWN_LIMITATIONS:41） | `fixture` | `python -m pytest tests/test_contract_c2.py -q` | ✅ verified |
| C-14 | 规范化图指纹基线 `sha256=c919867…`（`docs/graph_fingerprint_baseline.json`） | `snapshot` | `python scripts/check_graph_fingerprint.py` | ✅ verified 2026-12-07（合成参考图，非真实语料；V/C 裁剪后仍 rc=0） |
| C-15 | 缓存 key 基于**文件内容**（README 项目结构「编译输入 hash 缓存」、KNOWN_LIMITATIONS:15） | `snapshot` | `python -m pytest tests/test_contract_c6.py -q`（C6 内容 hash 测试） | ✅ verified 2026-12-07：C6 起不再使用 mtime/size |
| C-16 | 「24 个高风险信号」「5 个高风险信号完全没有覆盖」（README:58,64） | `unverified` | 无；属于示例会话输出 | ⚠️ 示意输出，不作为规模宣称 |
| C-17 | 7 条 GitHub issue 草稿（README:1234） | `snapshot` | `ls docs/GITHUB_ISSUE_DRAFTS_2026-12-06.md` 并数条目 | ✅ verified（仅为本地草稿，**未创建真实 GitHub issue**） |
| C-18 | 26 条命令全部登记层级：`core` 22 / `view` 1 / `dev` 3（C8，README / command_tiers.json） | `snapshot` | `python scripts/check_command_surface.py`；`python cli.py --json capabilities` | ✅ verified 2026-12-14（D1 按命令面基线复核） |
| C-19 | 4 道机械门禁全绿（C7） | `snapshot` | `python scripts/check_all.py` | ✅ verified 2026-12-07（rc=0） |
| C-20 | 关闭任一检查逻辑后自检必须变红（C7 mutation） | `snapshot` | `NAVISV_DISABLE_VALIDATORS=graph-health python scripts/check_contract_invariants.py --mode self-test` | ✅ verified 2026-12-07（三个检查器逐一验证，rc=1） |
| C-21 | 存在独立只读审查原文存档与完成记录（C8） | `snapshot` | `python scripts/check_completion.py`；`docs/INDEPENDENT_REVIEW_2026-12-07.md` | ✅ verified 2026-12-07 |
| C-22 | `ast` / `tools` / `cache` 的 `--json` 输出为 envelope（C8 审查整改 F2/F3；`elk` 已移除） | `fixture` | `python -m pytest tests/test_contract_c8.py -q`；`python scripts/check_command_surface.py` | ✅ verified 2026-12-13（V/C 裁剪后仍成立） |
| C-23 | gpgpum 真实设计（40 个编译单元）可被 slang 完整 elaborate，且命令输出为合法 envelope | `runtime` | `python scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed`（需在外部 clone gpgpum） | ✅ verified 2026-12-13：命令全部合法 envelope、已知问题 0、新增违规 0（`cdc` 已移除）；同轮发现的 6 项问题已修复，见 `docs/REAL_CORPUS_GPGPUM_2026-12-07.md`。语料不在发布物内，不得升级为 `real-corpus` 结论 |
| C-24 | 缓存命中后免于图构建（README 项目结构「编译输入 hash 缓存」隐含） | `runtime` | `python -m pytest -q tests/test_cache_filelist_key.py`；`python scripts/check_real_corpus.py --repo ../gpgpum`（P2-1 探针） | ✅ verified 2026-12-07：命中时恢复 `design_graph.pkl` 并如实声明跳过图构建；gpgpum `clock-stats` 命中免重建（原 `cdc` 已移除） |
| C-25 | filelist 模式不同设计不会共享缓存条目 | `fixture` | `python -m pytest -q tests/test_cache_filelist_key.py` | ✅ verified 2026-12-07：修复前实测小设计命中 gpgpum 的 284 条寄存器；现在 key 纳入 filelist 文本 + 其中源文件字节，A/B 两个 filelist 的 key 分离 |
| C-26 | `--json` 下 stdout 恒为单一 envelope（含 `eco` 失败路径；`--format` 收敛为 text/json） | `fixture` | `python -m pytest -q tests/test_output_contract.py tests/test_eco_contract.py tests/test_no_false_success.py` | ✅ verified 2026-12-13：V/C 裁剪后 `--format` 只留 text/json，eco 成功/失败 + result=None 假成功回归仍绿 |
| C-27 | A2 热路径索引保持语义等价：中间节点传播、条件归属、入边时钟推断、PathTracer 复用、缓存命中免解析 | `fixture` | `python -m pytest -q tests/test_a2_hotpath.py`；`python scripts/check_graph_fingerprint.py`；`python scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed` | ✅ verified 2026-12-09：6 项目标测试全绿，固定合成图指纹 rc=0，gpgpum 7 条命令合法 envelope、已知问题 0、新增违规 0。跨进程逐位指纹相同**不作为**本条依据（slang-netlist 输出本身非确定，见 KNOWN_LIMITATIONS 第 25 条） |
| C-28 | A3 分层：graph 层无 `cli` 反向依赖；21 份建图模板收敛到 `runtime.design_session`；四处时钟推断复用 contracts 边类型常量 | `fixture` | `python -m pytest -q tests/test_a3_runtime.py`；`python scripts/check_command_surface.py`；`python scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed` | ✅ verified 2026-12-09：6 项目标测试 + 机械门禁 rc=0；gpgpum 7 条命令 envelope 合法、新增违规 0；A1/A2 的 envelope 与性能契约未回退 |
| C-29 | A4 安全拆分保持语义等价：路径解析四入口 × healthy/degraded、Markdown 报告两种形态均逐字节不变（DOT 测试随 V 树删除） | `fixture` | `python -m pytest -q tests/test_a4_path_index.py tests/test_a4_report_split.py`；`python scripts/check_all.py`；`python scripts/check_real_corpus.py --repo ../gpgpum --all --expect-fixed` | ✅ verified 2026-12-13：V/C 裁剪后 10 项目标测试全绿；报告标题去 CDC 字样后 sha256 已重锁；gpgpum 已知违规 0 |
| C-30 | A4 整体大拆分暂缓（设计决策，非缺陷）：mixin 拆分会因 `self.__signal_conditions` 的 name mangling 前缀变化失效，需先改公开访问器并兼容 pickle 缓存 | `snapshot` | `docs/ARCHITECTURE_REVIEW_2026-12-07.md` 阶段 4；`plantree.md` A4.1 | ✅ decided 2026-12-09：只做纯函数最小安全步；无外部需求驱动时不承担全量回归风险 |
| C-31 | `-o` 真正写文件仅 `ast` / `eco`；其他命令传 `-o` 只做前置路径校验，不落盘 | `fixture` | `python -m pytest -q tests/test_ast_cache.py tests/test_eco_contract.py`；`navisv timing design.sv -o /tmp/timing.json` 观察不落盘 | ✅ verified 2026-12-14（D1 与代码复核；文档原「所有命令可导出」为过时宣称） |

## 未覆盖的外部证据

- Ibex / OpenTitan 真实语料复测：仍缺，标记 `unverified`；不得用 `tests/fixtures/*` 的合成结果替代。
- gpgpum 已做真实语料复测（`runtime` 证据，非 `real-corpus`）：编译通过；发现的跨模块同名信号误归属、CDC 命令崩溃等 6 项问题已全部修复并回归，见 `docs/REAL_CORPUS_GPGPUM_2026-12-07.md`。
- 跨 Python 版本 / 跨 slang 版本的确定性：当前只在 Python 3.13 + 本机 slang 验证，标记 `runtime`。

## 变更规则

改 README 数字 → 同 PR 改本表对应行（证据等级、复现命令、状态）。
`unverified` / `contradicted` 的宣称不得出现在 README 的结论性语句里，只能作为历史示例并显式标注。
