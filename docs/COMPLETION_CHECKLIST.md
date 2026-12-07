# navisv 完成契约（C8 / P20）

「完成」不是「代码写完」，而是下列条件**全部可机械验证**。
`python scripts/check_completion.py` 是本清单的可执行版本，任一缺失返回 rc=1。

## 1. 代码与测试

- [ ] 全量 `pytest -q` 通过，且结果写入完成记录（含测试数与日期）
- [ ] `git diff --check` 干净（或明确记录例外）
- [ ] `python scripts/check_all.py` rc=0（命令面棘轮、图指纹、不变量 repo/self-test）
- [ ] 新增行为有对应测试；状态/形状变化同步 README 与 `KNOWN_LIMITATIONS.md`

## 2. 语义契约影响说明

- [ ] 完成记录中写明本次改动对 envelope / rc / status / 错误码 / 口径字段的影响
- [ ] 若有破坏性变化，写明迁移方式（旧字段 → 新字段）
- [ ] `docs/command_surface_baseline.json` 与 `docs/command_tiers.json` 无未登记漂移

## 3. 证据台账

- [ ] `docs/CLAIMS.md` 每行都有证据等级、复现命令、状态
- [ ] 不能复现的规模/覆盖宣称明确标 `unverified` 或 `contradicted`
- [ ] 真实语料（Ibex/OpenTitan）如未执行，写明 `real-corpus: unverified`，
      **不得**用合成 fixture 结果冒充

## 4. 独立审查

- [ ] P0/P1 或语义/cache 改动必须有独立只读审查产物存档
      （`docs/INDEPENDENT_REVIEW_*.md`）
- [ ] 审查产物含逐字原文摘录（原文存档）与发现编号
- [ ] 审查结论中的未验证项如实转入完成记录

## 5. 分层与副作用

- [ ] 每条命令在 `docs/command_tiers.json` 中有且仅有一个层级
- [ ] `out` 层（对外副作用）新增前必须有独立审查 + 本记录
- [ ] 需要写文件的命令受 `-o` 校验与 `--dry-run` 约束

## 6. 发布判定

- [ ] 完成记录写明「本地完成 / 已提交 / 已推送」的实际状态，不含推测
- [ ] 若未 commit/push，明确写「未 commit / 未 push」，不得暗示已发布

> **2026-12-07 执行结果**：本节两项已满足。C0–C8 已提交并推送
> （`3449e18` / `8789a93` / `b690362`，`origin/main` = `b690362`），
> 详见 `docs/COMPLETION_RECORD_2026-12-07.md`「发布状态」。上方 checkbox 作为
> 模板保留，实际状态一律以完成记录为准，不在此处推断。
