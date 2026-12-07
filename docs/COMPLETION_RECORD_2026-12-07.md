# C0–C8 契约修复完成记录（2026-12-07）

本文件是 `docs/COMPLETION_CHECKLIST.md` 第 6 节要求的「完成」证据，
由 `scripts/check_completion.py` 机械校验。状态只写已核实的事实。

## 语义契约影响说明

- **envelope（C0）**：`--json` 输出一次性切换为
  `schema_version/ok/op/result/errors/status/scope/params`；旧消费者需从
  `result` 取业务数据。文本输出与 Python API 默认行为不变。
- **rc（C1）**：`ok=true → 0`、`ok=false → 1`，封闭例外清单为空。
  `navisv check` 编译失败由 rc=0 改为 rc=1（可观察的破坏性变化）。
- **状态/口径（C2/C5）**：新增 `unknown`、降级/截断/抽样/视图/路径口径字段；
  `hint`（名称启发式、文件名猜测、ELK 视图复用）与结论字段做了**口径披露**：结论字段保留兼容语义，另加 `coverage_mode` / `coverage_hint` / `coverage_conclusion_source` 明示来源，避免把启发式当证据。
- **错误码（C0/C3/C8）**：封闭集合 7 个；不支持项 `E_UNSUPPORTED_OP`、
  未登记命令与非法输出路径 `E_INVALID_REQUEST`、实验命令隔离 `E_UNSUPPORTED_OP`。
- **缓存语义（C6）**：key 从 mtime/size 改为文件字节内容 + include 头文件内容，
  属于语义变更（旧缓存条目自然失效）；缓存日志由 stdout 移到 stderr。
- **分层（C8）**：新增 `--allow-experimental`；`exp` 命令默认拒绝，
  未登记命令拒绝。当前无 `exp` / `out` 层命令，因此现有 30 条命令行为不变。

## 测试结果

- 全量 `python3 -m pytest -q`：**811 passed**（2026-12-07，本机
  `/Users/fundou/miniconda3/bin/python`，含 C7 的 12 个反事实测试与 C8 的 14 个分层/完成/独立审查整改测试）。
- `git diff --check`：干净。
- 阶段计数演进：F4 712 → C0 723 → C1 732 → C2 743 → C3 750 → C4 759 →
  C5 771 → C6 785 → C7 797 → C8 811。

## 门禁结果

- `python scripts/check_all.py`：rc=0（命令面棘轮、图指纹基线、不变量 repo、
  不变量 self-test 四道全绿）。
- `NAVISV_DISABLE_VALIDATORS=<check> python scripts/check_contract_invariants.py --mode self-test`：
  `signal-resolution` / `graph-health` / `f4-cleanup` 三个检查器逐一验证均 rc=1
  （关掉检查逻辑后自检变红）。
- `python scripts/check_completion.py`：rc=0（独立审查存档落盘后复验）。
- CI：`.github/workflows/contract-gate.yml`，`gates` job 无需 slang；
  `full-tests` job 仅在 slang/netlist 二进制可用时执行，否则显式 warning。
- **CI 首轮如实记录**：run `47729739417` 的机械门禁（含 mutation 必须变红、完成契约）
  全部通过，但「契约单测」失败 1 项：`--json tools` 在**无 slang** 的 runner 上按 C1
  失败语义返回 `ok=false / rc=1`，而 `test_contract_c8.py` 硬断言 rc=0（本机装有
  slang 因此本地全绿）。已把该测试改为断言「stdout 是合法 envelope 且 rc 与 ok 一致」，
  并用 `NAVISV_SLANG_BIN=/nonexistent/slang`、
  `NAVISV_NETLIST_BIN=/nonexistent/slang-netlist` 本地模拟复验：C7+C8 **26 passed**，
  全量仍 811 passed。`full-tests` job 仍按设计跳过并标 `unverified`。

## 证据台账

- `docs/CLAIMS.md` 登记 21 条规模/覆盖/能力宣称，每行含证据等级、复现命令、状态。
- 已修正与实测矛盾的历史数字：759→771→最终计数、4 种视图→3 种、10 个选项→9 个、
  e2e 示例 6 负载/5 跳→3 负载/7 跳；补齐缺失的 `examples/e2e_rtl_to_coverage.sv`。
- OpenTitan 40 文件 / 2290 节点 / 112 寄存器等数字标 `runtime` 且
  `unverified as real-corpus`，不作为结论。

## 真实语料

- **real-corpus: unverified**。Ibex / OpenTitan 语料不在发布物中，本机路径
  `~/my_dv_proj/opentitan/hw/` 不具可移植性；`capabilities real-corpus-ibex`
  显式返回 `E_UNSUPPORTED_OP`。
- **跨 Python / slang 版本确定性: unverified**。C6 的 byte-identical 验证范围是
  本机 Python 3.11(miniconda) + 本机 slang + 仓库合成 fixture。
- 7 条 GitHub issue 仍为本地草稿，未创建真实 issue。

## 独立审查

- `docs/INDEPENDENT_REVIEW_2026-12-07.md`：独立只读审查产物，含逐字原文摘录
  （原文存档）、发现编号与未验证项。审查结论中的遗留项已如实转入本记录。
- 审查发现的 F4 检查器过宽匹配（`PathTracer.self._signal_conditions` 误报）已在 C7 修正。
  - 独立审查在审查当时判定「不建议合入」，列出 P1 三项（F1 存档缺失、F2 `run_ast --json` 裸打印 AST JSON、
    F3 `run_elk`/`run_tools`/`run_cache` 缺 `--json` 分支）与 P2 七项。全部已按
    `docs/INDEPENDENT_REVIEW_2026-12-07.md` 末尾「处置记录」逐条修复并补机械回归：
    `run_ast` 收进 envelope、四条命令补 JSON 出口、前置/异常 rc 统一走 `exit_code_for`、
    `coverage_conclusion_source` 明示启发式来源、ELK 目录 `-o` 拒绝且 dry-run 不再报成功、
    `--format all` 裸图文本改走 stderr、命令面门禁新增裸 stdout JSON 旁路检测。
    复验：`check_completion.py` rc=0，全量 811 passed。审查标「未验证」的项中，
    806→811 全量 pytest、mutation 运行时变红、exp 运行时拒绝、-o/dry-run 动态注入
    已有对应测试可复现；真实语料与跨工具链确定性仍保持 `unverified`。

## 发布状态

- **已提交并已推送（2026-12-07）**：C0–C8 全部改动已推送到 `origin/main`。
  主体交付为 3 个 commit，范围 `2b2ab4c..b690362`：
  - `3449e18` feat(contract)：契约化实现（envelope / 四态 / 确定性 / 分层 / 只读安全）
  - `8789a93` docs(contract)：评审、修复计划、证据台账与完成存档
  - `b690362` test+ci(contract)：机械门禁、CI 与 811 项回归测试
- 远程 `refs/heads/main` 与本地 HEAD 一致；最终 HEAD 与完整提交列表以
  `git ls-remote origin refs/heads/main` / `git log 2b2ab4c..origin/main` 为准。
  首次 push 已触发 `contract-gate` workflow（run `47729739417`）。
- 主体推送之后的 commit 仅用于**发布状态同步**与 **CI 环境无关性修复**，不改变
  C0–C8 的功能与测试数量；此处不逐条复写 hash，避免状态文档随每次 push 再次失真。
- 历史快照：本记录最初撰写时为「未 commit / 未 push」，当时已推送的仅为
  F0–F4（`950535f..7ccac01`）与 README 同步 `2b2ab4c`；该状态已被本次推送取代，
  计划各阶段记录中残留的「未 commit / 未 push」同理均为当时的执行快照。
- 仍与发布状态无关地保持开放：真实语料与跨工具链确定性维持 `unverified`；
  7 条 GitHub issue 仍为本地草稿，未创建真实 issue。

> **后续补记（2026-12-07，首次使用流程确认）**：新增 `bin/navisv` 命令入口、
> `requirements.txt`、`docs/GETTING_STARTED.md`（实跑验证的从零流程）与
> `tests/test_first_use.py`（7 项机械回归），并修正 `install_dependencies.sh` 的
> `--prefix` 环境变量指向。全量测试由 **811 → 818 passed**；上文 811 为 C0–C8
> 交付当时的验收快照，保留不改。

> **后续补记（2026-12-07，真实语料复测）**：以第三方 `ai4chipc/gpgpum`（commit
> `ca3817b`）作为检查材料，生成 config package 后 40 个编译单元被 slang 完整
> elaborate 通过。`navisv` 15 条命令中 12 条返回合法 envelope，但发现 6 项问题：
> P1-1 `cdc`/`clock-stats` 在 filelist 下裸 traceback；P1-2 `ast` 缓存命中后丢失
> AST 文件路径；P1-3 跨模块同名信号误归属（最小复现中 `top.u_b.q` 的时钟被报成
> `top.u_a.clk` 且漏报 `top.u_a.q`）；P2-1 缓存命中仍重建图且日志口径不符；
> P2-2 `check` 只用 lint-only 且未声明；P2-3 location 路径基准不稳定。
> 证据、复现命令与修复建议见 `docs/REAL_CORPUS_GPGPUM_2026-12-07.md`；
> 可重复检查入口为 `scripts/check_real_corpus.py`。**本轮只记录，未修复、未提交、未推送。**

> **后续补记（2026-12-07，plantree 修复轮）**：上述 6 项问题已按 `plantree.md`
> R1–R6 逐项修复：P1-3 作用域/归一化消歧、P1-1 统一 driver 与 envelope、
> P1-2 ast 缓存路径与 `-o`、P2-1 缓存图恢复与日志口径、P2-2 check lint-only 声明、
> P2-3 location 绝对路径；R4 期间另发现并修复 filelist 模式缓存串设计（不同设计
> 共享 key）。新增 14 项回归测试，全量 **818 → 832 passed**；`check_all.py` /
> `check_completion.py` rc=0；`scripts/check_real_corpus.py --repo ../gpgpum --all
> --expect-fixed` rc=0（已知问题 0、新增违规 0）。本轮同样**未 commit / 未 push**。
