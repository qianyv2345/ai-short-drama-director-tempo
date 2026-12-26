# 工作室制作稿交付审核

写入或另存工作室格式视频 Prompt 文件后，**必须**调用技能目录中的审核脚本重新读取并核验：

```powershell
pwsh -NoProfile -File <技能目录>\scripts\audit_video_prompt.ps1 -PromptPath <Prompt文件> -MaxSegmentSeconds <15或30> -AspectRatio <9:16或16:9>
```

Windows 未安装 PowerShell 7 时可用 `powershell.exe` 运行同一脚本。退出码 0 与 PASS warnings=N 仅表示所选硬检查无失败。WARN 先核原句、镜框及具体上下文，再决定是否处理。登记依据、异议与修改范围见[审稿与最小修改](editorial-review.md)。

本包与快版示例中的 `python` 指可运行的 Python 3。Windows 若只找到商店占位程序，改用本机已有的解释器，例如确认存在后用 `& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" -X utf8 -B` 接脚本和参数。脚本未运行时不要标为已通过。

对白和时间码核完，复读有风险的[画面](visual-rehearsal.md)。从实际能看清的时刻到切走，是否够做完动作并读到结果？秘密是否提前出现在参考图、段首或首帧？需要互相确认时是否真的拍到了回应？慢版再查等待是否发生在触发之后，快版再查抢反应有没有抢走证据。把发现写回原有字段，不增加交付表格。

常用按需参数：
- 稿中用 @ 标记了场景或道具时，把[生成前核实](asset-check.md)的非人物素材名传给 `-NonCastAsset "试灯间,蓝灯,简禾的木盘"`。这样 `@简禾的木盘` 不会算作简禾出镜。不要把人物列入此参数。人物和道具标签完全同名时需先区分。该参数只影响入画与人脸判断，实体来源仍按剧本、`-ExpectedEntity` 和 `-AllowedExtraEntity` 核对。
- 明确要求审站位、递接、藏物揭晓或有争议的接点时，可把实际镜句按[接点核对卡](pair-check.md)交给本包的 `scripts/check_pairs.py`。常规分镜不要外加核对表。核对器查的是标注与原句能否对应，不能证明两个人在实片里没有跳位。
- 有源剧本时，从当前指定集、场或镜头独立提取台词清单，传 `-ExpectedDialoguePath <清单.json>`，核对原文、说话人和声音类型。可另传 UTF-8 剧本文本 `-SourcePath`（必要时 `-Episode`）作实体依据。只审局部时，清单仅列指定范围的原声内容。
- 清单格式为 `{"dialogue_free":false,"utterances":[{"role":"阿宁","kind":"对白","text":"你还没走？"}]}`；角色名／称谓无 @，kind 取对白、OS、旁白、画外音。无台词时用 `{"dialogue_free":true,"utterances":[]}`。同一原声可连续盖住反应镜头；同段可一次写全并标原声范围，后镜只标续声；跨独立生成段按原文边界分配不重叠片段。切到听者不改说话人、原声类型或嘴型归属。写法见 `seedance_rules.md`。
- 可加 `-VisibleCastPath` 指向独立整理的逐镜入画清单，例如 `{"shots":[{"id":"1-01","visible":["值班员"],"reaction_only":["值班员"]}]}`。覆盖本次全部镜号；纯画外说话者不列 visible。脚本核对名单、标记与明确的代读指令；未提供清单时不能证明无遗漏，仍须逐镜人工比对剧本。文本审核通过不是已试听或已生成。
- 只有旧稿回查或无法取得明确范围的台词清单时，才使用 `-SourcePath` 的引号内文字对照，局部回查可加 `-PartialScope`。此方式仅核对文字，局部结果不能确认台词齐全或归属正确。
- 无源剧本时用 `-ExpectedEntity <实体名数组>` 传本轮已确认实体；用户明确补充的新实体传 `-AllowedExtraEntity`；需把新增实体直接判失败时加 `-StrictEntityAudit`。
- 确认删除某镜时追加 `-ExpectedAbsentShotId <镜头编号>`；审旧版历史文件且无新版编号或标题标记时追加 `-AllowLegacyMetadata`。
- 审核未 `PASS`（存在 `FAIL`）或时间粒度／整数段时长不合规时，**不得把该文件描述为最终版**。

脚本检查制作稿的原声字段及独立段边界。对白原句和道具上的剧情文字按各自归属保留；实际可见状态与全局灯光术语提示都需结合镜头判断。每段已约定的编号、时长、风格前缀和独立起态仍分别复核。
