# AI 短剧导演 · 快慢节奏版

按一场戏要让观众看清的内容选择导演技能。两版均可从指定集数或场次的剧本制作分镜和视频提示词。

| 适合的场面 | 技能 | 在 Codex 中调用 |
| --- | --- | --- |
| 追问、抢答、证据揭晓。可让说话人的尾句盖过听者反应，普通镜头至少 1.5 秒。 | [快节奏导演](skills/ai-short-drama-director-fast/SKILL.md) | `$ai-short-drama-director-fast` |
| 人物迟疑、试探或关系转变。给说话前的停顿、听者的动作和说完后的反应留时间。 | [慢节奏导演](skills/ai-short-drama-director-slow/SKILL.md) | `$ai-short-drama-director-slow` |

两版共用[高级导演 trial.2](https://github.com/qianyv2345/ai-advanced-short-drama-director-skill/commit/ad2f3d8b4e4f7abf069ecb6c520a3896eb1d2b02)的导演规则和审核工具。写工作室制作稿时，按指定范围核对原声、说话人和声音类型。只要模型输入框正文时，单独核对正文中的引文。审稿可保留固定机位和静止表演，有具体问题才局部改稿。快版在此基础上另查镜长和对白时间窗。[制作稿审核](skills/ai-short-drama-director-slow/references/studio-audit.md) · [改稿复核](skills/ai-short-drama-director-slow/references/editorial-review.md)

## 生成前自动查资产

快慢版在写分镜、首帧或视频提示词前，都会先查**当前项目的资产目录、清单和本轮附件**。无需指定清单格式。人物、造型、场景和道具分别匹配，已有描述优先，缺项才取剧本。比如人物卡写藏青短外套，剧本写红外套，画面用藏青色。若同场的铜哨没有资产，就沿用剧本里的铜哨。台词、动作顺序和换装时机仍按剧本。

也可以从仓库根目录单独查看候选文件。下例中的路径和名称换成自己的项目即可。

```text
python -B -X utf8 skills/ai-short-drama-director-slow/scripts/find_assets.py "项目根目录" 林乔 小乔 旧车站 铜哨
```

脚本只读本地文件，按文件名和常见文本清单查找。图片内容、非文本表格和本轮附件由技能另行查看。匹配只用于撰写提示词，不会上传或绑定平台素材。详见[两版共用的资产核对流程](skills/ai-short-drama-director-slow/references/asset-check.md)。

## 动作、表演与生成复盘

两版都在写镜头前按需做[画面排练](skills/ai-short-drama-director-slow/references/visual-rehearsal.md)。参考图里有什么、演员此刻能做什么、观众何时才看见，分别判断。保留现有五行、单行、六字段和纯输入框格式。

- 快版从看清结果的时刻往回排动作。难镜已有排练估时或实测值时，可用 [`--action`](skills/ai-short-drama-director-fast/references/action-budget.md) 核对动作是否挤出可见时间窗。
- 慢版把[留白](skills/ai-short-drama-director-slow/references/performance-beats.md)放在人物真正开始等待的时刻，保留有意义的不动和未决的选择。
- 有争议的接点可分开核对[物件状态与画面可见数量](skills/ai-short-drama-director-slow/references/pair-check.md)。遇到生成偏差，按[对应稿和片内时间](skills/ai-short-drama-director-slow/references/editorial-review.md#按生成片段找第一次偏差)找第一次偏差，保留拍对的部分。

在仓库根目录运行 `python -B -m unittest discover -s tests` 可检查资产查找、动作时间窗和接点核对器。已安装 PowerShell 7 时还会测试场景和道具的 @ 标记能否与出镜人物区分。测试使用原创样例，实际画面和声音需另行复核。

## 安装

下载或克隆本仓库。将 `skills/` 下的两个技能文件夹并列复制到 Codex 用户技能目录（Windows 默认是 `%USERPROFILE%\.codex\skills\`）。如果已自定义 `CODEX_HOME`，请放到该目录下的 `skills\`。已有同名技能且有本地修改时，请先备份。

快版会读取相邻慢版的导演规则和提示词审核脚本，因此使用快版需要安装两个文件夹。只用慢版时，复制 `ai-short-drama-director-slow` 即可。

## 来源与许可

快慢版最初来自[原仓库的快慢版提交](https://github.com/qianyv2345/ai-short-drama-director/commit/e4a2b4600c88f29f5f0d1435a26916c7687f4665)。通用 V4 可从[原仓库](https://github.com/qianyv2345/ai-short-drama-director)获取。本仓库沿用 [MIT 许可](LICENSE)。
