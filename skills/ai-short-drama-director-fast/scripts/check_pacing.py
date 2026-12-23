import argparse
from decimal import Decimal
import re
from pathlib import Path


TIME = r"(\d+(?:\.\d+)?)"
WINDOW = TIME + r"\s*[-–—]\s*" + TIME + r"\s*秒"
SEGMENT = re.compile(r"^##\s+(\d+-S\d+[A-Z]*)[｜|]")
SHOT = re.compile(r"^\s*(?:\*\*)?" + WINDOW + r"\s*[｜|]\s*(\d+-\d+[A-Z]*)")
INTERVAL = re.compile(WINDOW + r"\s*[:：]")
EXCEPTION = re.compile(r"【(?:快切|连切|快闪)[：:]([^】]+)】")
VOICE = re.compile(r"@[\w·.-]+(?:[（(]([^（）()\n]*)[）)])?\s*「([^」]+)」")
VOICE_TIME = re.compile(r"原声\s*" + WINDOW)
CHINESE = re.compile(r"[\u3400-\u9fff]")
ENGLISH = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
CUT = re.compile(r"^(?:【[^】]+】\s*)?(?:硬切|快切|切(?!换(?:焦点|焦距|焦平面|对焦|景深))(?=[@\u3400-\u9fff]))")
POINT_CUT = re.compile(TIME + r"\s*(?:秒|s)\s*(?:时|处|起|后)?\s*[,，：:]?\s*(?P<action>(?:硬切|快切|切回|切至|切到|切入|切换到)[^；;。]*)")


def dialogue_note(delivery, spoken):
    match = VOICE_TIME.search(delivery or "")
    if not match:
        return None, "原声无独立时间窗，不能用镜长当语速"
    duration = float(match[2]) - float(match[1])
    if duration <= 0:
        return None, "原声时间窗非正"
    if re.search(r"\d|[A-Z]{2,}", spoken):
        return None, "数字或缩写按实际读法另核"
    spoken = re.sub(r"\b([a-z])-\1(?=[a-z])", r"\1", spoken, flags=re.IGNORECASE)
    english = len(ENGLISH.findall(spoken))
    chinese = len(CHINESE.findall(spoken))
    if not (english or chinese):
        return None, "未识别可朗读单位"
    language = "混合" if english and chinese else ("英文" if english else "中文")
    lower_time = english / 4 + chinese / 6
    upper_time = english / 3 + chinese / 5
    band = "偏快" if duration < lower_time - 1e-9 else ("偏慢" if duration > upper_time + 1e-9 else "参考带内")
    return (language, band), None


def visual_spans(start, end, title, camera):
    ranges = list(INTERVAL.finditer(camera))
    starts = {start: INTERVAL.split(title, maxsplit=1)[0]}
    for index, match in enumerate(ranges):
        boundary = float(match[1])
        limit = ranges[index + 1].start() if index + 1 < len(ranges) else len(camera)
        content = camera[match.end():limit].split("；")[0].split(";")[0].strip()
        if start < boundary < end and CUT.match(content):
            starts[boundary] = content
        elif boundary == start and EXCEPTION.search(content):
            starts[start] = content
    without_ranges = INTERVAL.sub(" ", camera)
    for match in POINT_CUT.finditer(without_ranges):
        boundary = float(match[1])
        if start < boundary < end:
            starts[boundary] = match["action"]
    ordered = sorted(starts)
    return [(point, last, starts[point]) for point, last in zip(ordered, ordered[1:] + [end])]


def action_budget(spans, label, first, last, steps):
    """Check a declared visible window, never infer action lengths from prose."""
    matches = spans.get(label, [])
    if len(matches) != 1:
        raise ValueError("未找到唯一的段号/镜号")
    parts = steps.split("+")
    if not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", v) for v in [first, last, *parts]):
        raise ValueError("起止填段内秒数，动作耗时用正数相加，如 0.5+1+0.5")
    start, end = Decimal(first), Decimal(last)
    durations = [Decimal(v) for v in parts]
    if end <= start or min(durations) <= 0:
        raise ValueError("可见时间窗和各步耗时须为正")
    if not any(Decimal(str(a)) <= start < end <= Decimal(str(b)) for a, b, _ in matches[0]):
        raise ValueError("可见时间窗超出本镜或跨越切画，请分开核算")
    needed, available = sum(durations), end - start
    summary = f"{label} {first}-{last}秒 可见{available:f}秒，申报动作需{needed:f}秒"
    if needed > available:
        return True, f"{summary}，差{needed - available:f}秒"
    return False, summary


def inspect(text, actions=()):
    findings = {"shots": 0, "spans": 0, "minimum": None, "errors": [], "exceptions": [], "readback": [], "voice": {}}
    current = None
    segment = None
    blocks = []
    spans = {}
    for line in text.splitlines():
        header = SEGMENT.match(line)
        shot = SHOT.match(line)
        if header:
            segment = header[1]
            current = None
        elif shot and segment:
            current = (segment, shot[3], float(shot[1]), float(shot[2]), line[shot.end():], [])
            blocks.append(current)
        elif current and line.startswith("【") and not line.startswith("【快"):
            current = None
        elif current:
            current[-1].append(line.strip())
    if not blocks:
        findings["errors"].append("未识别工作室段及编号镜头")
    for segment, shot_id, start, end, title, lines in blocks:
        compact = title.lstrip().startswith(("：", ":"))
        visual_title = title.split("「")[0] if compact else title
        camera = title if compact else " ".join(line for line in lines if line.startswith(("运镜：", "摄影机调度：")))
        if compact:
            camera = re.sub(r"「[^」]*」", "", camera)
        findings["shots"] += 1
        cuts = visual_spans(start, end, visual_title, camera)
        if actions:
            spans.setdefault(f"{segment}/{shot_id}", []).append(cuts)
        for left, right, note in cuts:
            duration = right - left
            findings["spans"] += 1
            prior = findings["minimum"]
            findings["minimum"] = duration if prior is None else min(prior, duration)
            if duration < 1.5:
                label = f"{segment}/{shot_id} {left:g}-{right:g}秒"
                reason = EXCEPTION.search(note)
                if duration > 0 and reason and reason[1].strip() not in ("", "快节奏", "快切", "连切", "快闪", "过渡", "提速"):
                    findings["exceptions"].append(f"{label}：{reason[1].strip()}")
                else:
                    findings["errors"].append(f"{label}：常规镜短于1.5秒或缺少有效闪切原因")
        voice_field = title if compact else " ".join(line for line in lines if line.startswith(("台词：", "时间轴与状态演变：")))
        for ordinal, voice in enumerate(VOICE.finditer(voice_field), 1):
            band, message = dialogue_note(voice[1], voice[2])
            if band:
                key = "/".join(band)
                findings["voice"][key] = findings["voice"].get(key, 0) + 1
                if band[1] == "偏快":
                    findings["readback"].append(f"{shot_id} 句{ordinal}：高于参考上沿，核口型与换气")
            if message:
                findings["readback"].append(f"{shot_id} 句{ordinal}：{message}")
    if actions:
        findings.update(budgets=[], review=[])
        for action in actions:
            try:
                over, message = action_budget(spans, *action)
                findings["review" if over else "budgets"].append(message)
            except ValueError as error:
                findings["errors"].append(f"{action[0]}：{error}")
    return findings


def main():
    parser = argparse.ArgumentParser(description="检查常规镜下限、短镜例外及已标时原声窗；不替代基础审核或表演判断。")
    parser.add_argument("prompt", type=Path)
    parser.add_argument("--action", nargs=4, action="append", default=[],
                        metavar=("段号/镜号", "可见起秒", "可见止秒", "各步秒数"),
                        help="按段内时间核算一个连续可见窗口，可重复。例：--action 1-S01/1-02 4 6 0.5+1+1")
    args = parser.parse_args()
    result = inspect(args.prompt.read_text(encoding="utf-8-sig"), args.action)
    for key in ("errors", "exceptions", "readback", "budgets", "review"):
        for message in result.get(key, ()):
            print(f"{key.upper()} {message}")
    print(f"SHOTS={result['shots']} VISUAL_SPANS={result['spans']} MIN_SECONDS={result['minimum']} EXCEPTIONS={len(result['exceptions'])} VOICE={result['voice']}")
    if result["errors"]:
        print("FAIL")
        return 1
    if result.get("review"):
        print("REVIEW（按所填耗时，动作超出可见时间窗）")
        return 2
    print("PASS（镜长和所填时间窗，动作与原声另核）" if args.action else "PASS（镜长；原声估时另核）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
