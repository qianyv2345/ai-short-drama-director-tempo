"""Check evidence and the scope of proposed revisions. Never writes to the drafts."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


DIMENSIONS = ('fidelity', 'performance', 'generatability', 'editing', 'creative_intent')
LIMIT = 2


def require(ok, message):
    if not ok:
        raise ValueError(message)


def signature(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def present(value):
    return isinstance(value, str) and bool(value.strip())


def span(text, quote, occurrence=None):
    require(present(quote), 'empty evidence')
    positions = []
    offset = text.find(quote)
    while offset != -1:
        positions.append(offset)
        offset = text.find(quote, offset + len(quote))
    if occurrence is None:
        require(len(positions) == 1, 'evidence missing or ambiguous; specify occurrence when repeated')
        occurrence = 1
    require(type(occurrence) is int and 1 <= occurrence <= len(positions), 'evidence occurrence out of range')
    start = positions[occurrence - 1]
    return start, start + len(quote)


def read_review(source, draft, record):
    require(isinstance(record, dict) and record.get('draft_sha256') == signature(draft), 'review belongs to another draft')
    require(record.get('reader') in ('separate', 'same_context'), 'reviewer context missing')
    rows = record.get('findings')
    require(isinstance(rows, list), 'findings must be a list')
    issues = {}
    for row in rows:
        ident = row['id']
        require(present(ident) and ident not in issues, 'duplicate or empty finding ID')
        level = row['level']
        require(level in ('hard', 'quality', 'idea', 'unknown', 'na'), 'unknown finding class')
        require(present(row.get('impact')), 'impact or reason for N/A missing')
        if level in ('na', 'unknown'):
            require(present(row.get('subject')), 'unresolved or inapplicable subject missing')
        else:
            lo, hi = span(draft, row['at'], row.get('occurrence'))
            span(source, row['basis'], row.get('basis_occurrence'))
            require(present(row.get('repair')), 'minimal alternative missing')
            if level == 'hard':
                require(row.get('authority') in ('script', 'locked', 'continuity', 'format', 'model_limit'),
                        'hard issue needs a source constraint')
                require(not row.get('dissent'), 'a confirmed hard issue cannot be dismissed')
            if 'dissent' in row:
                require(level in ('idea', 'quality') and present(row['dissent']), 'invalid dissent')
            row = dict(row, span=(lo, hi), line=1 + draft.count('\n', 0, lo))
        issues[ident] = row
    return issues


def verify_patch(old, new, patches, issues):
    require(isinstance(patches, list) and patches, 'revision needs a patch')
    changes, addressed = [], set()
    for patch in patches:
        ident = patch['issue']
        require(ident in issues and ident not in addressed, 'patch must name a distinct reviewed issue')
        issue = issues[ident]
        require(issue['level'] in ('quality', 'hard') and not issue.get('dissent'),
                'automatic repair requires a supported, accepted issue')
        lo, hi = issue['span']
        substitute = patch['replacement']
        require(isinstance(substitute, str) and substitute != old[lo:hi], 'empty change')
        changes.append((lo, hi, substitute))
        addressed.add(ident)
    cursor, parts = 0, []
    for lo, hi, replacement in sorted(changes):
        require(lo >= cursor, 'overlapping repairs')
        parts.extend([old[cursor:lo], replacement])
        cursor = hi
    require(''.join(parts) + old[cursor:] == new, 'revision includes an unreviewed change')
    return addressed


def compare(old, new, judgments):
    require(isinstance(judgments, dict) and set(judgments) == set(DIMENSIONS), 'comparison dimensions incomplete')
    declined = []
    for dimension, judgment in judgments.items():
        verdict = judgment['effect']
        require(verdict in ('preserved', 'improved', 'regressed', 'unknown'), 'unknown effect')
        require(present(judgment.get('why')), 'comparison rationale missing')
        for text, field in [(old, 'before'), (new, 'after')]:
            quote = judgment.get(field)
            require(present(quote) and quote in text, 'comparison lacks literal ' + field + ' evidence')
        if verdict in ('regressed', 'unknown'):
            declined.append(dimension)
    return declined


def inspect(source, drafts, packet, native=None):
    require(isinstance(packet, dict) and packet.get('source_sha256') == signature(source), 'source has changed')
    reviews, rounds = packet['reviews'], packet['rounds']
    require(isinstance(reviews, list) and isinstance(rounds, list) and len(reviews) == len(drafts) == len(rounds)+1,
            'each submitted draft needs its own review')
    selected, events = 0, []
    assessments = [read_review(source, draft, review) for draft, review in zip(drafts[:LIMIT+1], reviews)]
    machine = [native(draft) if native else None for draft in drafts[:LIMIT+1]]
    unresolved = []
    for i, edit in enumerate(rounds[:LIMIT]):
        base = edit.get('base', i)
        require(type(base) is int and base == selected, 'revision must start from the last retained draft')
        before, after = drafts[base], drafts[i+1]
        addressed = verify_patch(before, after, edit['patches'], assessments[base])
        losses = compare(before, after, edit['comparison'])
        # A structural pass or a new empty findings list cannot close old issues by itself.
        proof = edit.get('recheck', {})
        require(isinstance(proof, dict) and set(proof) == addressed, 'issue-by-issue recheck missing')
        for ident, evidence in proof.items():
            require(evidence.get('status') in ('resolved', 'still_open', 'unknown') and present(evidence.get('why')),
                    'invalid recheck')
            span(after, evidence['at'], evidence.get('occurrence'))
            if evidence['status'] != 'resolved':
                require(ident in assessments[i+1] and assessments[i+1][ident]['level'] in ('hard','quality','unknown'),
                        'unresolved issue disappeared')
        for ident, issue in assessments[base].items():
            if issue['level'] == 'hard' and (ident not in addressed or proof[ident]['status'] != 'resolved'):
                require(ident in assessments[i+1] and assessments[i+1][ident]['level'] == 'hard', 'unrepaired hard issue disappeared')
        introduced = [ident for ident, issue in assessments[i+1].items()
                      if issue['level'] == 'hard' and ident not in assessments[base]]
        native_worse = machine[i+1] and machine[i+1]['status'] in ('FAIL', 'REVIEW') and (
            machine[base]['status'] == 'PASS' or set(machine[i+1]['errors']) - set(machine[base]['errors']))
        if losses or introduced or native_worse:
            events.append({'round':i+1, 'action':'KEEP_PRIOR', 'loss_or_unknown':losses,
                           'new_hard':introduced, 'native_status':machine[i+1]['status'] if native else None})
            continue
        selected = i+1
        events.append({'round':selected, 'action':'RETAIN_REVISION', 'addressed':sorted(addressed)})
    for ident, issue in assessments[selected].items():
        if issue['level'] in ('hard', 'unknown') or (issue['level']=='quality' and not issue.get('dissent')):
            unresolved.append({'id':ident, 'level':issue['level'], 'at':issue.get('at',issue.get('subject')),
                               'line':issue.get('line'), 'impact':issue['impact'],
                               'basis':issue.get('basis'), 'repair':issue.get('repair')})
    open_native = machine[selected] and machine[selected]['status'] != 'PASS'
    over_limit = len(rounds) > LIMIT
    status = 'LIMIT_REACHED' if over_limit or (len(events) == LIMIT and (unresolved or open_native)) else (
        'UNRESOLVED' if unresolved or open_native else 'TEXT_REVIEWED')
    return {'status':status, 'selected_draft':selected, 'selected_sha256':signature(drafts[selected]),
            'events':events, 'unresolved':unresolved, 'native':machine[selected], 'limit':LIMIT,
            'unused_attempts':len(rounds)-len(events), 'reader_context':reviews[selected]['reader'],
            'notes':[{'id':ident, 'level':row['level'], 'reason':row.get('dissent') or row['impact']}
                     for ident,row in assessments[selected].items() if row['level'] in ('idea','na') or row.get('dissent')],
            'video_verified':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('original', type=Path)
    parser.add_argument('review', type=Path)
    parser.add_argument('--revision', type=Path, action='append', default=[])
    parser.add_argument('--dialogue', type=Path, help='paste-only quoted dialogue contract')
    args = parser.parse_args()
    try:
        def load(path): return path.read_text('utf-8-sig')
        native = None
        if args.dialogue:
            from check_model_text import inspect_prompt
            contract = json.loads(load(args.dialogue))
            native = lambda draft: inspect_prompt(draft, contract)
        result = inspect(load(args.source), [load(path) for path in [args.original, *args.revision]],
                         json.loads(load(args.review)), native)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        result = {'status':'INVALID_REVIEW', 'reason':str(exc), 'video_verified':False}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['status']=='TEXT_REVIEWED' else 1 if result['status']=='INVALID_REVIEW' else 2


if __name__ == '__main__':
    sys.exit(main())
