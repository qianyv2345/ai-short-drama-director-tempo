"""Check studio wrappers in a paste-only prompt and optionally its quoted dialogue."""
import argparse
import json
from pathlib import Path
import re
import sys


QUOTES = re.compile(
    r'「([^」]*)」|『([^』]*)』|“([^”]*)”|"([^"]*)"|'
    r"‘((?:[^’]|(?<=[A-Za-z])’(?=[A-Za-z]))*)’|"
    r"(?<![A-Za-z0-9])'((?:[^'\n]|(?<=[A-Za-z])'(?=[A-Za-z]))*)'(?![A-Za-z0-9])"
)
WRAPPER = re.compile(
    r'^[ \t]*(?:```|~~~|\#{2,6}\s*\d+-S\d+|'
    r'(?:\#\s*)?\d+-S\d+[A-Z]*(?=\s*([｜|]|$))|'
    r'(?:\*\*)?提示词编号[：:]|来源[：:]\s*\d+-\d+[A-Z]*\s*[/／]|'
    r'【(?:场景|人物|镜头时间轴|音效|连续性限制)】|'
    r'\*\*\d+(?:\.\d+)?\s*[-–—]\s*\d+(?:\.\d+)?\s*秒\s*[｜|]|'
    r'\d+(?:\.\d+)?\s*[-–—]\s*\d+(?:\.\d+)?\s*秒\s*[｜|]\s*\d+-\d+|'
    r'整段视频默认无文字无字幕；剧本明确要求的剧情内文字除外。|'
    r'(?:绝对主体与物理动势|环境场与情绪光影|摄影机调度|时间轴与状态演变|美学介质与底层渲染)[：:])',
    re.MULTILINE,
)
STUDIO_FIELD = re.compile(r'^[ \t]*(画面|运镜|光影|台词|音效)[：:]', re.MULTILINE)
VISUAL = re.compile(
    r'(?:写着|写有|印着|印有|刻着|刻有|标着|标有|字样(?:为|是)?|屏显|'
    r'(?:屏幕|屏上|牌上|纸上|标签|门牌|招牌|标牌|字幕|显示屏|按钮|字条)(?:上)?(?:清晰)?(?:显示|亮出|可见|为|是)?|'
    r'\b(?:sign|card|label|badge|screen|display|placard|poster|button|note|caption)\s+'
    r'(?:reads?|says?|shows?|displays?)|\b(?:labeled|labelled|printed|inscribed))'
    r'\s*(?:[：:,，]\s*)?$', re.IGNORECASE,
)
SPEECH = re.compile(
    r'(?:说(?:道|出)?|问(?:道)?|回答(?:道)?|答道|喊(?:道|出)?|念(?:道|出)?|'
    r'耳语|低语|旁白|对白|画外音|朗读|读出|'
    r'\b(?:says?|said|asks?|asked|replies|replied|whispers?|whispered|'
    r'shouts?|shouted|narrates?|dialogue|voice[- ]over))\s*(?:[：:,，]\s*)?$', re.IGNORECASE,
)
NEGATION = re.compile(
    r'(?:没有|并未|并非|不要|不(?:肯|能|会|许|曾|再)?|没|未|避免|禁止|'
    r"\b(?:not|never|without|avoid|doesn['’]t|don['’]t|didn['’]t))"
    r'\s*(?:大声|低声|再|直接|audibly\s*)?$', re.IGNORECASE,
)
READING_ALOUD = re.compile(
    r'(?:念出|读出|朗读|大声读)(?:了)?(?:上面|屏幕上|门牌上|纸上|标签上)?(?:的)?'
    r'(?:文字|字样|标签|门牌|纸条)\s*[：:,，]?\s*$|'
    r'\breads?\s+(?:the\s+)?(?:sign|card|label|note)\s+aloud\s*[:,]?\s*$', re.IGNORECASE,
)
POST_SPEECH = re.compile(
    r'^\s*[,，]?\s*(?:[他她](?:说(?:道)?|问(?:道)?|答道|喊(?:道)?|低声说)'
    r'|(?:he|she|they)\s+(?:says?|said|asks?|asked|whispers?|replies|replied))\s*(?:[。，,.！？!?]|$)',
    re.IGNORECASE,
)


def read_contract(contract):
    if not isinstance(contract, dict):
        raise ValueError('expected a dialogue contract object')
    rows = contract.get('utterances')
    if not isinstance(contract.get('dialogue_free'), bool) or not isinstance(rows, list):
        raise ValueError('expected a dialogue contract')
    if contract['dialogue_free'] != (not rows):
        raise ValueError('dialogue flag disagrees with source')
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('text'), str) or not row['text'].strip():
            raise ValueError('empty or invalid source dialogue')
        for key in ('role', 'kind'):
            if key in row and not isinstance(row[key], str):
                raise ValueError('invalid source dialogue ' + key)
    return rows


def visible_indices(contract, quotes):
    """Annotations identify occurrences, not a blanket exemption for this string."""
    marks = contract.get('visible_quotes', [])
    if not isinstance(marks, list):
        raise ValueError('visible_quotes must be an array')
    result = set()
    for mark in marks:
        index = mark.get('index') if isinstance(mark, dict) else None
        if type(index) is not int or not 1 <= index <= len(quotes) or index in result:
            raise ValueError('invalid or duplicate visible quote index')
        if mark.get('text') != quote_text(quotes[index - 1]):
            raise ValueError('visible quote annotation does not match this occurrence')
        result.add(index)
    return result


def quote_text(match):
    return next(value for value in match.groups() if value is not None)


def explicit_speaker(prefix, roles):
    # Compare unambiguous labels and simple attribution clauses. Leave pronouns and free prose open.
    label = re.fullmatch(r'@?([^：:（）()\n]+?)(?:[（(](对白|OS|旁白|画外音)[）)])?\s*[：:]\s*', prefix)
    if label and label[1].strip() in roles:
        return label[1].strip(), label[2]
    for role in roles:
        if role.casefold() in {'he','she','they','it','他','她','他们','她们'}:
            continue
        if re.fullmatch(r'@?' + re.escape(role) +
                        r'(?:\s*(?:说(?:道)?|问(?:道)?|答道|喊道)|\s+(?:says|said|asks|asked|replies|replied))'
                        r'\s*[,，:：]?\s*', prefix):
            return role, None
    return None, None


def inspect_prompt(payload, contract=None):
    errors, review = [], []
    quotes = list(QUOTES.finditer(payload))
    outside = QUOTES.sub(lambda m: re.sub(r'[^\n]', ' ', m[0]), payload)
    if not payload.strip():
        errors.append('empty prompt')
    if WRAPPER.search(outside) or len(set(STUDIO_FIELD.findall(outside))) >= 2:
        errors.append('studio wrapper in paste-only payload')

    scope = 'studio wrappers only; dialogue not checked'
    if contract is not None:
        rows = read_contract(contract)
        marked = visible_indices(contract, quotes)
        wanted = [row['text'] for row in rows]
        roles = {row['role'] for row in rows if row.get('role')}
        observed = []
        previous_end = 0
        for index, quote in enumerate(quotes, start=1):
            value = quote_text(quote)
            # The previous quote and sentence boundaries cannot lend context to this occurrence.
            before = payload[previous_end:quote.start()]
            prefix = re.split(r'[。！？!?；;\n]', before)[-1].strip()
            previous_end = quote.end()
            speaker, kind = explicit_speaker(prefix, roles)
            reading = READING_ALOUD.search(prefix)
            speech = reading or SPEECH.search(prefix)
            visible = VISUAL.search(prefix) and not reading
            negated = speech and NEGATION.search(prefix[:speech.start()])
            attributed = POST_SPEECH.match(payload[quote.end():])
            spoken = bool(speaker or attributed or (speech and not visible and not negated))
            if index in marked and spoken:
                errors.append(f'quote {index}: spoken cue conflicts with visible quote annotation')
                continue
            if index in marked or visible:
                continue
            if negated or not value.strip():
                review.append(f'quote {index}: verify how this quotation is used')
                continue
            if value in wanted:
                observed.append((value, speaker, kind, index))
            elif spoken:
                errors.append(f'quote {index}: explicitly spoken text absent from source dialogue')
            else:
                review.append(f'quote {index}: identify as speech, visible text or other quotation')
        if [item[0] for item in observed] != wanted:
            errors.append('quoted source dialogue missing, repeated, or out of order')
        else:
            for row, (_, speaker, kind, index) in zip(rows, observed):
                if speaker and row.get('role') and speaker != row['role']:
                    errors.append(f'quote {index}: explicit speaker label disagrees with source')
                if kind and row.get('kind') and kind != row['kind']:
                    errors.append(f'quote {index}: explicit voice kind disagrees with source')
        if re.search('[「」『』“”"]', outside):
            review.append('unpaired quotation mark: inspect the original text')
        scope = ('studio wrappers and supplied quoted dialogue order/count; only recognized explicit '
                 'speaker/type labels compared; free prose, unquoted speech and performance require reading')
    return {'status': 'FAIL' if errors else 'REVIEW' if review else 'PASS',
            'errors': errors, 'review': review, 'scope': scope}


def validate(payload, contract=None):
    """Legacy API returning only hard errors. inspect_prompt also exposes REVIEW."""
    return inspect_prompt(payload, contract)['errors']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prompt', type=Path)
    parser.add_argument('--dialogue', type=Path)
    args = parser.parse_args()
    try:
        contract = None
        if args.dialogue:
            contract = json.loads(args.dialogue.read_text('utf-8-sig'))
            if contract is None:
                raise ValueError('expected a dialogue contract object')
        result = inspect_prompt(args.prompt.read_text('utf-8-sig'), contract)
    except (OSError, ValueError) as error:
        result = {'status': 'FAIL', 'errors': [str(error)], 'review': [], 'scope': 'input error'}
    print(json.dumps(result, ensure_ascii=False))
    return int(result['status'] == 'FAIL')


if __name__ == '__main__':
    sys.exit(main())
