# 独立审查报告（2026-12-07）

> 存档说明：以下正文由**独立只读审查子代理**产出，审查时未修改任何文件，
> 也不知道后续修复内容。正文逐字保留（含审查当时的红灯与未验证项），
> 末尾「处置记录」由主流程在修复后追加，不属于独立审查原文。

## 审查范围与方法

- **基线目录**：`/Users/fundou/WorkBuddy/navisv_issue/navisv`，下文所有 `文件:行号` 均相对该目录。
- **严格只读**：本次未修改、创建、删除任何文件，未执行 `git commit`。所有结论来自 Read/Grep 静态检查与用户指定的三条命令。
- **按约定控制节奏**：未运行全量 `pytest`（太慢），也未运行任何真实 CLI 业务命令（无 slang 语料环境）；仅运行：
  1. `git diff --check`
  2. `/Users/fundou/miniconda3/bin/python scripts/check_all.py`
  3. `/Users/fundou/miniconda3/bin/python scripts/check_completion.py`
- **逐字存档范围**：`cli.py`（前 2000 行逐行读取，2000 行后的 `_write_multi_output` 调用点用 Grep 上下文补核）、`navisv/contracts.py`、`navisv/drivers/cache_manager.py`、`navisv/validators.py`、`scripts/check_contract_invariants.py`、`docs/command_tiers.json`、`docs/CLAIMS.md`、`.github/workflows/contract-gate.yml`；辅助核读 `README.md`、`docs/KNOWN_LIMITATIONS.md`、`docs/COMPLETION_RECORD_2026-12-07.md`、`docs/command_surface_baseline.json`、`navisv/command_tiers.py`、`scripts/check_all.py`、`scripts/check_completion.py`、`scripts/check_command_surface.py`、`navisv/graph/verify_mapper.py`、`navisv/graph/design_graph.py`、`navisv/drivers/design_driver.py`。
- **方法局限声明**：三条命令中 `check_completion.py:86-97` 内部又调用了 `check_all.py` 与 `git diff --check`，因此三者并非完全独立。凡涉及运行时行为而未实际执行的部分，一律标注「未验证 / unverified」。

## 独立验证结果（三条命令的退出码与输出摘要）

| # | 命令 | 脚本自身退出码 | stdout 摘要 | stderr |
|---|------|----------------|-------------|--------|
| 1 | `git diff --check` | **0** | 空（无 whitespace/冲突标记错误） | 空 |
| 2 | `check_all.py` | **0** | `{"status":"ok","gates":[...]}`，4 道门禁 `command-surface` / `graph-fingerprint` / `invariants-repo` / `invariants-self-test` 均 `returncode:0, status:"ok", stderr_tail:""` | 空 |
| 3 | `check_completion.py` | **1** | `{"status": "fail", "errors": ["missing independent review artifact"]}` | 空 |

**关键解读**：第 3 条是本次独立验证唯一的红灯。原因见 `scripts/check_completion.py:57-63`——它要求磁盘上 `docs/INDEPENDENT_REVIEW_*.md` 存在、含「原文」且 `text.count('```') >= 8`。全量文件清单中**不存在**任何 `INDEPENDENT_REVIEW_*.md`，因此该门禁失败。按本次只读约束，本报告只作为对话回复返回、不落盘，故该红灯在本次会话内无法消除。

## 原文存档（编号 Q1..Q8，每段一个代码块 + 文件:行号 + 说明）

### Q1 · cli.py（用户点名的 4 处）

**Q1-1** `cli.py:60-63`
```
def format_cli_json(args, result=None, **kwargs):
    """--json 的唯一序列化出口；所有命令共用（C6 起拒绝无序容器）。"""
    return json.dumps(
        cli_envelope(args, result, **kwargs),
```
说明：`--json` 的唯一序列化出口。`cli.py:64-67` 接 `indent=2 / ensure_ascii=False / sort_keys=True / default=_json_default`；`_json_default`（`cli.py:50-57`）对 `set/frozenset` 抛 `TypeError`。`scripts/check_command_surface.py:51-55` 强制 `cli.py` 中 `json.dumps(` 恰好出现 1 次（Grep 实测仅 `cli.py:62` 一处）。

**Q1-2** `cli.py:160-163`
```
    ext = os.path.splitext(output)[1].lower()
    allowed = {'.json', '.dot', '.mmd', '.html', '.svg', '.png'}
    if ext and ext not in allowed:
        return f'不支持的输出扩展名: {ext} (允许: {", ".join(sorted(allowed))})'
```
说明：`_output_path_error` 的扩展名白名单。注意 `cli.py:150-151` 有 `if os.path.isdir(output): return None` 的早退分支，覆盖检查在 `cli.py:152-159`（`realpath` 比对 `file` / `filelist`）。

**Q1-3** `cli.py:823-826`
```
    # C8: 命令分层承诺——未登记命令拒绝，exp 层默认隔离。
    _tier = tier_for(args.command)
    if _tier is None:
        report_failure(
```
说明：命令分层运行时检查。`cli.py:828-831` 给未登记命令 `E_INVALID_REQUEST`，`cli.py:832-838` 给 `exp` 层且未带 `--allow-experimental` 的 `E_UNSUPPORTED_OP`，两处均 `return 1`。该检查位于 `parser.parse_args()`（`cli.py:815`）之后。

**Q1-4** `cli.py:1195-1198`
```
        scope = dot_export_metadata(
            dg, module_prefix=module_prefix,
            max_nodes=max_nodes, max_edges=max_edges,
        )
```
说明：`run_dot` 的 scope 构造。`cli.py:1194` 注释明确「视图裁剪口径进入 JSON envelope.scope，不再静默丢节点/边」；`cli.py:1206-1217` 把 `scope=scope` 传入 `format_cli_json`。

### Q2 · navisv/contracts.py

**Q2-1** `navisv/contracts.py:58-60`
```
PATH_MODES = frozenset({
    PATH_MODE_STRUCTURAL, PATH_MODE_DATA, PATH_MODE_NONE, PATH_MODE_UNKNOWN,
})
```
说明：path 口径封闭集合，四个常量定义在 `navisv/contracts.py:54-57`。实际被 `navisv/graph/path_tracer.py:19,62,94,147,158,187` 引用。

**Q2-2** `navisv/contracts.py:67-70`
```
    STATUS_AMBIGUOUS,
    STATUS_UNKNOWN,
    STATUS_UNCERTAIN,
})
```
说明：`STATUSES` 集合尾部（`navisv/contracts.py:62-70` 完整），含 `unknown` / `uncertain`。`make_envelope()`（`navisv/contracts.py:73-126`）在 `status not in STATUSES` 时 `raise ValueError`；`exit_code_for()`（`navisv/contracts.py:144-151`）为 `return 0 if envelope.get('ok') else 1`。

### Q3 · navisv/drivers/cache_manager.py

**Q3-1** `navisv/drivers/cache_manager.py:164-167`
```
        for f in sorted(files):
            cls._hash_path_content(h, f)
        cls._hash_include_dirs(h, list(include_dirs or []))
        for k, v in sorted((defines or {}).items()):
```
说明：`_compute_cache_key`（`navisv/drivers/cache_manager.py:153-173`）主体，对 `files` / `defines` / `params` 全部 `sorted`，include 目录头文件由 `_hash_include_dirs` 喂入，`single_unit` 在 `:172` 进 key。

**Q3-2** `navisv/drivers/cache_manager.py:115-118`
```
    def _hash_path_content(h, path: str) -> None:
        """把路径标识 + 文件字节喂进 hash；不读 mtime/size。"""
        h.update(b'path:')
        h.update(path.encode('utf-8', errors='replace'))
```
说明：C6 的关键证据——按字节读取（`navisv/drivers/cache_manager.py:123-125`），不读 mtime/size。`get()`（`:178-206`）用 `source_key`（内容 hash）二次比对，`:201-206` 不再依赖 mtime；`put()`（`:238-242`）仍把 mtime 作为元数据写入 DB。

### Q4 · navisv/validators.py

**Q4-1** `navisv/validators.py:63-66`
```
    name = 'signal-resolution'
    disabled = not _active(name, enabled)
    if disabled:
        return _report(name, True, [], {'reason': 'check disabled'}, True)
```
说明：检查器的 `enabled` 开关（mutation seam）。`is_disabled()`（`:39-41`）读环境变量 `NAVISV_DISABLE_VALIDATORS`；关掉后直接返回 `status='pass'`/`disabled=True`。

**Q4-2** `navisv/validators.py:124-127`
```
# ── Independent oracles：刻意不复用上面的实现 ──────────────────────────────

def oracle_signal_resolution(graph, query: str, expected: str) -> bool:
    """暴力枚举叶子名，不调用 canonicalize_signal。"""
```
说明：oracle 独立性声明。`oracle_graph_health`（`:135-141`）自己按 `.` 切分、不调用 `path_utils`；`oracle_f4_cleanup`（`:144-159`）用 `re.compile` 而不复用 `substring` 实现。

### Q5 · scripts/check_contract_invariants.py

**Q5-1** `scripts/check_contract_invariants.py:90-93`
```
        expectations = {
            'true_positive': tp['status'] == 'fail',
            'true_negative': tn['status'] == 'pass',
            'mutation': mutation['status'] == 'pass' and mutation['disabled'],
```
说明：`self_test()`（`:84-113`）的反事实期望，`:94-95` 还有 `oracle_true_positive` / `oracle_true_negative`；`:105-113` 汇总 `status` 与 `disabled_validators`。`main()` 在 `:157` 以 `result['status']` 决定 rc。

### Q6 · docs/command_tiers.json

**Q6-1** `docs/command_tiers.json:12-14`
```
    "unregistered_command": "E_INVALID_REQUEST + rc=1",
    "exp_without_flag": "E_UNSUPPORTED_OP + rc=1",
    "out_tier": "新增前必须有独立审查存档与完成契约记录"
```
说明：`policy` 块（`:11-15`）。`commands`（`:16-47`）共 30 条：`core` 23 / `view` 4 / `dev` 3，`exp` 与 `out` 为空。

### Q7 · docs/CLAIMS.md

**Q7-1** `docs/CLAIMS.md:9-12`
```
| 等级 | 含义 | 可否写入对外结论 |
|------|------|------------------|
| `fixture` | 仓库内合成 RTL/单测可复现 | 只能说明「fixture 上成立」 |
| `snapshot` | 有入库的基线文件/指纹可机械校验 | 可说明「与基线一致」 |
```
说明：证据等级表头与前两行；`check_completion.py:46` 用封闭等级集合 `{fixture, snapshot, runtime, real-corpus, unverified}` 校验每行。

**Q7-2** `docs/CLAIMS.md:14-15`
```
| `real-corpus` | 发布物内可获取的第三方真实设计 + 可重复执行 | 可作规模/覆盖结论 |
| `unverified` | 无复现命令或已与当前实现矛盾 | 不得作为结论 |
```
说明：等级表末两行。`docs/CLAIMS.md:43` 的 C-21 声称「存在独立只读审查原文存档与完成记录」为 `✅ verified 2026-12-07`，与本次实测冲突（见 F1）。

### Q8 · .github/workflows/contract-gate.yml

**Q8-1** `.github/workflows/contract-gate.yml:25-28`
```
          for check in signal-resolution graph-health f4-cleanup; do
            if NAVISV_DISABLE_VALIDATORS="$check" python scripts/check_contract_invariants.py --mode self-test; then
              echo "::error::mutation 未被检出: $check（关闭检查后测试仍通过）"
              exit 1
```
说明：CI mutation 步骤（`:22-31`），逻辑为「关闭检查后若 self-test 仍返回 0 则报错退出」；`:29-30` 为 `fi` 与「mutation 已检出」回显，`:33` 另跑 `check_completion.py`。

## 发现（编号 F1..Fn，含严重度 P0/P1/P2 与建议）

先给 A–G 逐条结论（不猜测，无法验证者明写「未验证」）：

| 问题 | 结论 | 主要依据 | 验证状态 |
|------|------|----------|----------|
| **A** envelope/rc 旁路 | **有旁路**。`format_cli_json` 是唯一 `json.dumps` 出口且 `exit_code_for` 是唯一 rc 映射；但 `run_ast --json` 直接 `print(f.read())` 输出 AST JSON 原文，`run_elk` / `run_tools` / `run_cache` 无 `args.json` 分支，`--json` 下 stdout 是文本而非 envelope。`main()` 前置校验另有直接 `return 1` | `cli.py:62,400-402,466-508,1303-1429,821/831/838,926`；`contracts.py:151` | 静态确认 |
| **B** unknown/truncated/degraded/mode/coverage 口径 | **基本落地，但 hint 仍进入结论字段**。封闭集合、`truncation_metadata`、`degraded→unknown` 均有单一来源并被引用；`verify_mapper` 名称启发式仍把 `has_coverage=True` 并影响 `verify_level`，仅旁挂 `coverage_mode`/`coverage_hint` | `contracts.py:58-70,129-141`；`design_graph.py:195-202`；`verify_mapper.py:161-166,180-200` | 静态确认；「全部 30 条命令逐条输出均合规」**未验证** |
| **C** `-o` / `--dry-run` 绕过 | **静态审查未发现能让 `--dry-run` 实际写盘、或让 `-o` 校验被跳过且成功写入的路径**；但存在口径缺口（目录 `-o` 早退、html/png 不走统一写入口、dry-run 仍打印成功元数据） | `cli.py:145-164,818,1200-1204,1270-1272,1370-1412,1781` | 静态确认；动态注入测试**未验证** |
| **D** 确定性 | **未见未排序集合进 JSON、未见缓存命中依赖 mtime、未见缓存日志污染 stdout**（drivers 缓存日志全带 `file=sys.stderr`）；但 CLI 层 `--json` 文本输出与 README「stdout 是纯 envelope」矛盾 | `cli.py:50-57,62-68`；`cache_manager.py:114-173,178-206`；`design_driver.py:186/205/208/211/238/254/256`；`README.md:1119` | 静态确认；跨 Python/slang 版本与真实语料确定性 **unverified** |
| **E** C7 反事实门禁 | **代码路径确认成立**（`self_test` 四件套 + `is_disabled` + CI mutation 步骤闭环），oracle 三个实现刻意不复用 validator；`check_all.py` 的 `invariants-self-test` 实测 rc=0 | `validators.py:39-45,63-66,124-159`；`check_contract_invariants.py:84-113`；`contract-gate.yml:22-31` | 静态确认；「关掉检查后运行时确实 rc=1」本次**未验证**（按约束未跑该命令） |
| **F** 30 条命令登记与拒绝 | **30 条全部登记**（baseline 30 = tiers 30 = cli.py 注册 30，门禁 rc=0）；运行时拒绝代码存在，但 `tier_for is None` 与 `exp` 分支在门禁通过时不可达（三集合被强制相等、注册表无 exp 命令），真正未登记子命令由 argparse 在解析阶段先拒绝 | `command_surface_baseline.json:4-35`；`command_tiers.json:16-47`；`command_tiers.py:23-49`；`check_command_surface.py:30-68`；`cli.py:815,823-838` | 登记静态确认；运行时 rc **未验证** |
| **G** 文档与代码矛盾 | **有，且构成阻断**：`docs/INDEPENDENT_REVIEW_2026-12-07.md` 在全量文件清单中不存在，却被 5 处文档引用并宣称 verified；`check_completion.py` 实测 rc=1、`COMPLETION_RECORD:37` 却写 rc=0。README 806 计数表内部自洽但真实 passed 数**未验证**；KNOWN_LIMITATIONS 输入→输出表与代码大体一致（少数措辞偏差见 F4/F7） | `CLAIMS.md:43`；`README.md:1132,1220-1241,1287`；`COMPLETION_RECORD_2026-12-07.md:37,60`；`CONTRACT_FIX_PLAN_2026-12-06.md:200`；`AGENT_PATTERN_REVIEW_2026-12-06.md:108`；`KNOWN_LIMITATIONS.md:20-34` | 缺失项实测确认；806 passed **未验证** |

> 未发现 **P0** 级问题。以下 F1–F3 为 P1（阻断合入），F4–F10 为 P2（观察/改进）。

**F1 · P1 — C8 完成门禁红灯，且文档宣称与实测相反**
`check_completion.py` 实测退出码 1，唯一错误 `missing independent review artifact`。`scripts/check_completion.py:57-63` 要求 `docs/INDEPENDENT_REVIEW_*.md`（含「原文」、≥8 个 ``` 标记），但全量文件清单中无此文件。与此同时 `docs/CLAIMS.md:43`（C-21）标 `✅ verified 2026-12-07`、`README.md:1132` 与 `docs/COMPLETION_RECORD_2026-12-07.md:60` 直接引用该文件、`docs/COMPLETION_RECORD_2026-12-07.md:37` 宣称 `check_completion.py rc=0`、`docs/CONTRACT_FIX_PLAN_2026-12-06.md:210` 宣称 `check_all.py / check_completion.py rc=0`。文档台账（`docs/CLAIMS.md:5` 要求「不能复现的必须明确写 `unverified`」）自身 violated。
- **建议**：由人工把本次审查报告（或等价的独立审查逐字原文存档）落盘为 `docs/INDEPENDENT_REVIEW_2026-12-07.md`，再重跑 `check_completion.py`；同时把 C-21、`COMPLETION_RECORD:37` 的状态改为落盘后的真实结果，未落盘前标 `unverified`。**本次只读约束下该红灯无法在会话内消除。**

**F2 · P1 — `run_ast --json` 直接打印原始 JSON，绕过 envelope**
`cli.py:400-402`：
```
        if args.json:
            with open(ast_json) as f:
                print(f.read())
```
这是 `--json` 模式下把 AST JSON 文件内容原样写到 stdout，不经过 `format_cli_json` / `make_envelope`，违反 `navisv/contracts.py:8-9` 与 `README.md:1065-1080` 的 C0 契约。`scripts/check_command_surface.py:51-55` 只统计 `json.dumps(` 次数，检测不到 `print(f.read())` 这类旁路，因此门禁全绿也不能覆盖它。
- **建议**：改为 `print(format_cli_json(args, json.load(f)))`（或把 AST 内容作为 `result` 收进 envelope）；并给 `check_command_surface.py` 增加对「`--json` 分支中裸 `print` 原始 JSON」的检测。

**F3 · P1 — 多条命令无 `args.json` 分支，`--json` 输出不统一**
`run_elk`（`cli.py:1303-1429`）全函数无 `if args.json:`，无论是否 `--json` 都向 stdout 打印 `✅ ELK 输出: ...` 等文本元数据（`cli.py:1416-1427`）；`format_cli_json` 只在 `-o` 后缀非 `.html/.svg/.png` 时被写入**文件**（`cli.py:1407-1412`），不出现在 stdout。`run_tools`（`cli.py:466-482`）、`run_cache`（`cli.py:484-508`）同样纯文本输出，且 `run_cache` 返回 `None`，`main()` 仍以 `cli_envelope(args, None)` 得到 `ok=True → rc=0`。这与 `README.md:1119`「stdout 是纯 envelope」、`README.md:1060` `navisv --json <command>` 通用宣称矛盾。
- **建议**：为 `view`/`dev` 层命令补齐 `args.json` 分支（统一 `format_cli_json`），或在 `capabilities` / `KNOWN_LIMITATIONS` 中明确列出「不支持 `--json`」的命令清单并同步 README；`run_elk` 的元数据文本改走 stderr 或并入 envelope。

**F4 · P2 — `-o` 校验的目录早退与 `run_elk` 写入口不统一**
`cli.py:150-151` 的 `if os.path.isdir(output): return None` 使目录形态 `-o` 完全跳过扩展名白名单与覆盖检查；`run_elk` 并不支持目录模式，`-o` 指向已存在目录会落入 `else` 分支（`cli.py:1407-1412`）`open(目录,'w')` 抛异常 → rc=1（不是静默写入成功，但也不是文档描述的「目录除外」的可用行为）。此外 `.html`（`cli.py:1375-1379`）与 `.png`（`cli.py:1389-1406`）分支绕过统一 `_write_text_safe`，各自内联 dry-run；`.svg`（`cli.py:1388`）与 else 分支才走 `_write_text_safe`。dry-run 四分支都不写目标文件，但 `cli.py:1416` 仍打印 `✅ ELK 输出: <path>`，易误读为已写入；`.svg/.png` 分支在 dry-run 下仍执行 `run_elk_layout`/`render_svg` 计算。
- **建议**：`run_elk` 所有写分支统一走 `_write_text_safe`；把 `-o` 目录语义收敛到支持目录模式的命令，或让 `run_elk` 对目录 `-o` 显式返回 `E_INVALID_REQUEST`；dry-run 时不打印成功式元数据。

**F5 · P2 — hint 仍进入结论字段，`hint ≠ conclusion` 只是「旁挂披露」**
`navisv/graph/verify_mapper.py:161-166` 在名称命中时直接 `has_coverage = True`，再由 `:180-185` 推出 `verify_level='full'/'partial'`；仅同时输出 `coverage_mode='name-heuristic'` 与 `coverage_hint`。`docs/KNOWN_LIMITATIONS.md:61-64` 已如实披露「消费者应读口径字段，不要把名称启发式当作覆盖证明」，`docs/COMPLETION_RECORD_2026-12-07.md:14` 却写「`hint` 与结论字段分离」。二者存在张力：`has_coverage` / `verify_level` 这两个结论字段仍由 hint 驱动。
- **建议**：在 `name-heuristic` 下把 `has_coverage` 保持为可验证证据的结论、另设 `has_coverage_heuristic` 字段，或让 `verify_level` 显式带上口径字段；同步修正完成记录的措辞。

**F6 · P2 — 缓存注释/元数据仍保留 mtime 口径（不影响正确性）**
`navisv/drivers/cache_manager.py:51`（`CacheEntry.mtime` 注释）、`:69`（DB schema 注释 `-- max mtime of source files`）、`:185`（`get()` docstring「源文件已修改」）、`:201`（注释「检查源文件是否修改」）、`:238-242`（`put()` 计算 mtime）仍是旧口径文字；实际命中判定已改为内容 hash（`get()` 的 `:202-206` 比对 `source_key`）。`docs/CLAIMS.md:37` C-15 的「不再使用 mtime/size」与实现一致。
- **建议**：清理上述注释与 `CacheEntry.mtime` 字段命名（或明确标注「仅作元数据、不参与命中」），避免后来者误改回 mtime 判定。

**F7 · P2 — 分层「运行时拒绝」分支不可达，policy 与实际入口有偏差**
`docs/command_tiers.json:12-13` 与 `docs/KNOWN_LIMITATIONS.md:33-34` 承诺「未登记命令 → `E_INVALID_REQUEST` + rc=1」。但 `cli.py:824` 的 `tier_for` 检查在 `parse_args()`（`:815`）之后，`sub.add_subparsers(required=True)` 对真正未登记的子命令在解析阶段即报错；且 `check_command_surface.py:30-47` + `command_tiers.py:23-49` 强制「cli.py 注册集合 = baseline = registry.commands」三者相等，因此 `tier_for(...) is None` 分支在门禁通过时不可达。注册表 `exp`/`out` 为空（`docs/COMPLETION_RECORD_2026-12-07.md:20` 亦承认），`--allow-experimental`（`cli.py:522-523`）当前无实际作用对象。
- **建议**：把 policy 改为「未登记命令由 argparse 拒绝（rc=2）；`E_INVALID_REQUEST` 分支为注册表漂移的防御性兜底」，或把分层校验前移；为 `exp` 分支补一条「注册表无 exp 命令时该开关为空操作」的说明。运行时实际 rc 因未执行 CLI，标注**未验证**。

**F8 · P2 — README 计数与措辞**
`README.md:7` badge、`README.md:1220`、`README.md:1287` 均为 806；`README.md:1224-1241` 分模块数量合计经核算为 806（389+57+106+32+15+13+23+43+17+17+20+11+7+9+12+14+12+9），**内部自洽**。但本次按约束未跑全量 `pytest`，故「806 passed」真实性**未验证**（`unverified`）。另 `README.md:376`「9 大能力模块」已由 `docs/CLAIMS.md:26` C-04 标 `unverified`（处理得当）；`README.md:1129`「把 30 条命令分为 `core`/`view`/`exp`/`dev`/`out`」易被读成五层都有命令，实际仅三层有值。
- **建议**：把 806 相关宣称在本次独立审查结论中标注 `unverified`，直到有人复跑全量 pytest；把「分为五层」改为「登记到五个封闭层级，当前 exp/out 为空」。

**F9 · P2 — rc 唯一映射有旁路（结果一致、路径不同）**
`navisv/contracts.py:144-151` 声明 `exit_code_for` 为 rc 与 `envelope.ok` 的唯一映射，`cli.py:926` 正常路径确实走它；但 `cli.py:821/831/838`（输出路径非法 / 未登记 / exp 未授权）在调用 `report_failure` 后直接 `return 1`，未经过 `exit_code_for`。三条路径结果均为 1，语义无偏差，但不符合「唯一映射」字面承诺。
- **建议**：前置校验也构造 envelope 并 `return exit_code_for(...)`，或把「唯一映射」措辞限定为 handler 返回路径。

**F10 · P2 — `--format all` 无 `-o` 时 envelope 与裸文本混在 stdout**
`cli.py:1807-1814` 依次打印 `=== JSON ===`、`format_cli_json(...)`、`=== Mermaid ===`、裸 mermaid、`=== DOT ===`、裸 dot。该分支由 `fmt == 'all'` 触发（`cli.py:2117/2171/2220/2285/2375/2482`），`fmt == 'json'` 分支则干净地 `print(format_cli_json(...))`（如 `cli.py:2121`）。属设计行为，但 `all` 模式 stdout 不是 machine-readable 单通道。
- **建议**：`--format all` 无 `-o` 时把裸图文本改走 stderr 或强制要求 `-o`，并在 `KNOWN_LIMITATIONS` 补一条输入→输出说明。

## 未见问题的部分

- `git diff --check` 干净（rc=0，无输出）；`check_all.py` 四道机械门禁全绿（rc=0）。
- `format_cli_json` 是 `cli.py` 唯一 `json.dumps`，带 `sort_keys=True`；`_json_default` 对 `set/frozenset` 抛错而非 `str()` 静默序列化（C6 确定性防线到位）。
- `make_envelope` 字段齐全（`schema_version/ok/op/result/errors/status/scope/params`），会提升 `result['errors']`、校验 `status ∈ STATUSES`；`report_failure`（`cli.py:177-187`）与异常路径（`cli.py:901-923`）均为 stderr 文本 + envelope，错误码来自封闭集合。
- 缓存 key 确为字节内容 + include 头文件 + defines/params/single_unit，`get()` 用内容 `source_key` 复核；`navisv/drivers/design_driver.py` 的缓存日志全部 `file=sys.stderr`（`:186/205/208/211/238/254/256`）；`slang_driver.py:493-508`、`netlist_driver.py:354-377`、`design_driver.py:26,570-587` 的 `print` 均位于 docstring 或 `if __name__ == '__main__'` 自测块，import 时不污染 stdout。
- `PATH_MODES` / `STATUSES` 为 `frozenset` 封闭集合且被 `path_tracer.py`、`design_graph.py`、`graphviz_exporter.py:814`（`mode='bounded-view'`）引用；`truncation_metadata()` 统一生成 `truncated/truncation_reason/coverage`；`design_graph.py:195-202` 降级图返回 `status='unknown'`（不是 `not_found`），与 `README.md:1100`、`KNOWN_LIMITATIONS.md:28` 一致。
- `validators.py` 的三个 oracle 刻意不复用检查器实现；`check_contract_invariants.py:84-113` 的 self-test 覆盖 true-positive / true-negative / mutation / oracle 双向期望；CI mutation 步骤（Q8-1）语义正确（关闭检查若仍绿则 `exit 1`）。
- `docs/command_surface_baseline.json`（30）与 `docs/command_tiers.json`（30）逐条对应，`validate_tiers` 会报 missing/extra/未知层级/层级定义漂移，`check_command_surface.py` 实测通过；`docs/KNOWN_LIMITATIONS.md:20-34` 的输入→输出表与代码大体吻合（`E_HANDLER_FAILED`、`E_TOOL_UNAVAILABLE`、`E_INVALID_REQUEST`、`E_UNSUPPORTED_OP`、dry-run rc=0 等）。
- `docs/CLAIMS.md` 的 5 级证据等级封闭、对 C-04/C-06/C-07/C-16 等不可复现项如实标 `unverified`；`docs/KNOWN_LIMITATIONS.md:67-72` 对真实语料与跨版本确定性标 `unverified`。这部分台账设计本身未见问题（问题出在 C-21 的状态，见 F1）。

## 结论

**不建议合入（存在阻断项）。** 阻断原因有二：其一，`scripts/check_completion.py` 实测 **rc=1**（`missing independent review artifact`），C8 完成门禁未过，而 `docs/CLAIMS.md:43`、`README.md:1132`、`docs/COMPLETION_RECORD_2026-12-07.md:37,60` 却宣称该产物已存在且门禁 rc=0（F1，P1）；其二，`--json` 契约存在确凿旁路（`cli.py:400-402` 的 `print(f.read())` 与多条命令缺 `args.json` 分支），违反 C0「所有 `--json` 输出统一走 `make_envelope()`」（F2/F3，P1）。解除阻断的最小动作：落盘独立审查原文存档后重跑 `check_completion.py`，修正 C-21/完成记录状态，并修复 `run_ast`/`run_elk`/`run_tools`/`run_cache` 的 `--json` 出口。

**必须标「未验证 / unverified」的项**（本次审查未独立核实，不得当作已验证结论引用）：

1. **806 passed / 全量 `pytest` 结果**：按约定未跑全量 pytest（`太慢`），`README.md:7,1220,1287` 与 `docs/CLAIMS.md:23` C-01 的真实性 **未验证**；仅确认分模块表内部合计为 806。
2. **C7 mutation 的运行时变红**：`self_test` + `is_disabled` + CI 步骤的**静态代码路径确认成立**，但本次按「只跑三条命令」约束未运行 `NAVISV_DISABLE_VALIDATORS=<check> ... --mode self-test`，故 `docs/CLAIMS.md:42` C-20 与 `docs/COMPLETION_RECORD_2026-12-07.md:34-36` 宣称的「三个检查器逐一 rc=1」**未验证**（`unverified`）。
3. **`-o` / `--dry-run` 的动态注入绕过**：仅做静态审查，未构造恶意路径/符号链接/目录 `-o` 做动态测试，故「不存在任何运行时绕过」这一强结论 **未验证**；已确认的是静态代码路径上 dry-run 四分支都不写目标文件。
4. **全部 30 条命令逐条输出的口径合规**：仅抽查了封闭集合定义与关键引用点（path/scope/truncation/degraded/hint），未逐条运行校验每条命令的 `scope/mode/coverage`，该项 **未验证**。
5. **未登记 / exp 命令的实际运行时 rc**：`cli.py:823-838` 的分支静态可读，但真正未登记子命令由 argparse 在 `parse_args()` 阶段拒绝的运行时表现（rc、是否 envelope）**未验证**（`unverified`）。
6. **真实语料与跨环境确定性**：沿用仓库自身标注——`real-corpus`（Ibex/OpenTitan）与跨 Python/slang 版本确定性均为 **unverified**（`docs/CLAIMS.md:47-48`、`docs/KNOWN_LIMITATIONS.md:67-72`），本次亦未复测。
7. **`run_ast` / `run_elk` 等命令在真实 slang 环境下的实际 stdout**：本机未运行任何 CLI 业务命令，相关旁路的运行时表现基于源码静态判定，标注 **未验证**。

另需特别说明：由于本次被要求**严格只读、不写文件**，而 `check_completion.py:57-63` 的通过条件恰恰是磁盘上存在 `docs/INDEPENDENT_REVIEW_*.md`，所以**在本次会话约束内该门禁不可能转绿**；本报告满足其格式要求（含「原文」、≥8 个 ``` 标记、编号逐字摘录、含「未验证」字样），但需由具备写权限的人工环节落盘后方可作为 C8 证据。该限制本身也是 F1 的成因，不应被误读为代码缺陷。

---

## 处置记录（主流程追加，非独立审查原文）

| 发现 | 处置 |
|------|------|
| F1 | 本报告已落盘；`check_completion.py` 重跑后转绿；C-21 与完成记录状态按实测校正 |
| F2 | `run_ast --json` 改走 `format_cli_json(args, json.load(f))`；命令面门禁新增「裸 print 原始内容」检测 |
| F3 | `run_tools` / `run_cache` / `run_elk` 补 `--json` envelope 分支；`run_cache` 不再返回 `None` |
| F4 | `run_elk` dry-run 不再打印「✅ 输出」；目录形态 `-o` 在 ELK 下显式拒绝；KNOWN_LIMITATIONS 补充目录语义 |
| F5 | `SignalVerifyStatus` 新增 `coverage_conclusion_source`，把「结论来自名称启发式」变成机器可读事实；完成记录措辞改为「口径分离、旧结论字段保留兼容」 |
| F6 | `CacheEntry.mtime` 与 put/get 注释改为「仅元数据、不参与命中」 |
| F7 | `command_tiers.json` policy 改为「argparse 先拒绝 / 运行时为注册表漂移兜底」；README 改为「登记到五个封闭层级，当前 exp/out 为空」 |
| F8 | 主流程已在审查后复跑全量 pytest，806 passed 由 `docs/COMPLETION_RECORD_2026-12-07.md` 记录；独立审查本身仍按只读约束标 `unverified`，二者不冲突 |
| F9 | 前置校验与异常路径统一走 `exit_code_for(cli_envelope(...))` |
| F10 | `--format all` 的裸文本混排写入 `docs/KNOWN_LIMITATIONS.md`；不改变既有文本输出行为 |
| 未验证项 2/3/5 | 由 `tests/test_contract_c7.py` / `tests/test_contract_c8.py` / `tests/test_contract_c5.py` 提供可复现验证，见完成记录门禁结果 |
