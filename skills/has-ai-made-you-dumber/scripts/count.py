#!/usr/bin/env python3
"""Count your own Claude Code history, on your computer. No network, standard library only.

  count.py totals  [--at ISO] [--git DIR ...] [--root DIR]  -> totals as JSON (numbers only, no message text)
  count.py sample  [--n 50] [--at ISO] [--root DIR]         -> a small sample of short messages (only after the person says yes)
  count.py context ID [--root DIR]                          -> the messages either side of one sampled message
  count.py selftest                                         -> builds a fake history and checks the counting

Counts are pinned to --at (default: now). Messages after it are ignored, so a re-run with the same --at gives the same numbers.
"""
import argparse, collections, datetime, glob, json, os, random, re, statistics, subprocess, sys, tempfile

ROOT = os.path.expanduser('~/.claude/projects')
# Text the app or another session wrote into the person's turn: never their own words.
APP_PREFIXES = ('[Request interrupted', 'Background (from the session', 'Another Claude session sent', 'The app was quit',
                'Commit the working tree', 'This session is being continued', 'Your response above was', 'Caveat: The messages below',
                'The coordinator sent', '[Image', 'Base directory for this skill')
TAG_BLOCK = re.compile(r'<(system-reminder|pasted_content|command-[a-z]+|local-command-[a-z]+|bash-[a-z]+|ide_[a-z_]+|task-notification|user-prompt-submit-hook)\b[^>]*>.*?</\1>', re.S)
CHECK = re.compile(r"\b(verif(y|ied)|double[- ]check|check (it|that|this|the)|test(ed)? it|is (that|this|it) (true|right|correct)|are you sure|did you (actually|really)|really\?|prove|proof|source for|screenshot)\b", re.I)
CORRECT = re.compile(r"^(no[,.! ]|nope\b|wrong\b|that'?s (not|wrong)|you (didn'?t|forgot|missed|broke)|it'?s (still )?(not|broken)|still (not|broken|wrong)|why (are|did) you|stop\b)", re.I)
THIN = 150  # fewer typed messages than this: the test uses the fixed fallback, and the report says so


def med(xs):
    m = statistics.median(xs); return int(m) if m == int(m) else m


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def text_of(content):
    if isinstance(content, list):
        if any(isinstance(x, dict) and x.get('type') == 'tool_result' for x in content):
            return None  # a tool's output, or an answer picked in a question card
        content = '\n'.join(x.get('text', '') for x in content if isinstance(x, dict) and x.get('type') == 'text')
    return content if isinstance(content, str) else None


def is_app_turn(d):
    o, t = d.get('origin'), d.get('turnOrigin')
    if isinstance(o, dict) and o.get('kind') != 'human': return True
    if t is not None and t != 'human': return True
    return d.get('promptSource') == 'system' or d.get('isCompactSummary') or d.get('isMeta') or d.get('isSidechain')


def read(root, at):
    """Yield every message the person typed, in file order, plus bookkeeping counts. Button replies are flagged, not dropped."""
    stats = collections.Counter(); seen = set(); out = []
    files = sorted(glob.glob(os.path.join(root, '**', '*.jsonl'), recursive=True))
    for f in files:
        if 'subagents' in f.split(os.sep):
            stats['subagent_files_skipped'] += 1; continue
        stats['transcripts'] += 1; labels = set()
        for n, line in enumerate(open(f, errors='ignore'), 1):
            try: d = json.loads(line)
            except ValueError: continue
            if d.get('type') == 'assistant':
                for c in (d.get('message') or {}).get('content') or []:
                    if isinstance(c, dict) and c.get('type') == 'tool_use' and c.get('name', '').endswith('wrap_up'):
                        labels = {a.get('label') for a in (c.get('input') or {}).get('actions') or [] if isinstance(a, dict) and a.get('label')}
                continue
            if d.get('type') != 'user' or 'toolUseResult' in d: continue
            c = text_of((d.get('message') or {}).get('content'))
            if c is None: continue
            t = d.get('timestamp', '')
            if not t or t > at: continue
            if d.get('isCompactSummary') or 'This session is being continued' in c[:200]:
                stats['auto_summaries_removed'] += 1; continue
            if is_app_turn(d):
                stats['app_messages_removed'] += 1; continue
            c = TAG_BLOCK.sub('', c).strip()
            if not c or c.startswith('<') or c.startswith(APP_PREFIXES):
                stats['app_messages_removed'] += 1; continue
            key = (t[:16], c)
            if key in seen:
                stats['duplicates_removed'] += 1; continue  # one session saved as two transcripts
            seen.add(key)
            out.append({'id': f'{os.path.basename(f)[:-6]}:{n}', 't': t, 'm': c, 'cwd': d.get('cwd', ''), 'session': d.get('sessionId', f),
                        'button': c in labels})
            labels = set()
    return out, stats


def git_totals(dirs, at, extra=()):
    emails = set(extra) | set(filter(None, subprocess.run(['git', 'config', '--global', '--get-all', 'user.email'], capture_output=True, text=True).stdout.split()))
    if not emails and not dirs: return {'note': 'no git user.email set, so commits were not counted'}
    months = collections.Counter(); trailer = collections.Counter(); seen = set(); repos = 0
    for base in dirs:
        for g in glob.glob(os.path.join(os.path.expanduser(base), '*', '.git')) + glob.glob(os.path.join(os.path.expanduser(base), '.git')):
            repos += 1
            mine = {x.lower() for x in emails} | {subprocess.run(['git', '-C', os.path.dirname(g), 'config', '--get', 'user.email'], capture_output=True, text=True).stdout.strip().lower()} - {''}
            out = subprocess.run(['git', '-C', os.path.dirname(g), 'log', '--all', f'--until={at}', '--date=format:%Y-%m',
                                  '--format=%H%x1f%ad%x1f%ae%x1f%(trailers:key=Co-Authored-By,valueonly,separator=;)%x1e'],
                                 capture_output=True, text=True).stdout
            for rec in out.replace('\n', '').split('\x1e'):
                p = rec.split('\x1f')
                if len(p) < 4 or p[2].lower() not in mine or p[0] in seen: continue
                seen.add(p[0])  # the same commit in two clones counts once
                months[p[1]] += 1; trailer[p[1]] += 'anthropic' in p[3].lower()
    return {'repos_scanned': repos, 'folders': dirs, 'commits_total': sum(months.values()),
            'by_month': {k: {'commits': months[k], 'with_claude_coauthor_line': trailer[k]} for k in sorted(months)},
            'note': 'commits under your git email (global, per-repo and any you added); a commit without a Claude co-author line is not proof you wrote it'}


def project(cwd):
    """A worktree counts as its repo; the app's temporary session folders are not projects."""
    if not cwd or 'scratch-workspaces' in cwd or 'side-session-notes' in cwd: return None
    return re.split(r'[\\/]\.claude[\\/]worktrees[\\/]', cwd)[0]


def totals(root, at, git_dirs, emails=()):
    msgs, stats = read(root, at)
    typed = [m for m in msgs if not m['button']]
    months = collections.defaultdict(list)
    for m in msgs: months[m['t'][:7]].append(m)
    by_month = {}
    for k in sorted(months):
        ty = [m for m in months[k] if not m['button']]
        by_month[k] = {'typed': len(ty), 'button_replies': len(months[k]) - len(ty),
                       'median_words_typed': med([len(m['m'].split()) for m in ty]) if ty else None,
                       'asked_claude_to_check': sum(bool(CHECK.search(m['m'])) for m in ty),
                       'corrected_claude': sum(bool(CORRECT.search(m['m'])) for m in ty)}
    r = {'measured_at': at,
         'scope': {'computer': 'this computer only', 'history_folder': root,
                   'first_message': min(m['t'] for m in msgs)[:10] if msgs else None, 'last_message': max(m['t'] for m in msgs)[:10] if msgs else None,
                   'note': 'Claude Code keeps transcripts for a limited time (30 days unless cleanupPeriodDays is changed), so older months may be missing.'},
         'cleaning': dict(stats),
         'messages': {'typed': len(typed), 'button_replies': len(msgs) - len(typed),
                      'median_words_typed': med([len(m['m'].split()) for m in typed]) if typed else None,
                      'asked_claude_to_check': sum(bool(CHECK.search(m['m'])) for m in typed),
                      'corrected_claude': sum(bool(CORRECT.search(m['m'])) for m in typed),
                      'pattern_note': 'asked_claude_to_check and corrected_claude are pattern matches, approximate; Claude checks a sample before using them'},
         'by_month': by_month,
         'projects': {'folders_worked_in': len({project(m['cwd']) for m in msgs} - {None}), 'sessions': len({m['session'] for m in msgs})},
         'thin_history': len(typed) < THIN}
    if git_dirs: r['git'] = git_totals(git_dirs, at, emails)
    return r


def sample(root, at, n, seed=11):
    """About n short typed messages: half that look like checking or correcting Claude, the rest spread over the months."""
    typed = [m for m in read(root, at)[0] if not m['button'] and 3 <= len(m['m'].split()) <= 40]
    rnd = random.Random(seed)
    flagged = [m for m in typed if CHECK.search(m['m']) or CORRECT.search(m['m'])]
    pick = rnd.sample(flagged, min(len(flagged), n // 2))
    rest = [m for m in typed if m not in pick]
    pick += rnd.sample(rest, min(len(rest), n - len(pick)))
    return [{'id': m['id'], 'date': m['t'][:10], 'text': m['m']} for m in sorted(pick, key=lambda m: m['t'])]


def context(root, ident, width=2):
    stem, n = ident.rsplit(':', 1); n = int(n); rows = []
    paths = [p for p in glob.glob(os.path.join(root, '**', '*.jsonl'), recursive=True) if os.path.basename(p) == stem + '.jsonl']
    if not paths: raise SystemExit('message not found')
    path = paths[0]
    for i, line in enumerate(open(path, errors='ignore'), 1):
        try: d = json.loads(line)
        except ValueError: continue
        if d.get('type') not in ('user', 'assistant') or 'toolUseResult' in d: continue
        c = text_of((d.get('message') or {}).get('content'))
        if not c or not TAG_BLOCK.sub('', c).strip(): continue
        c = TAG_BLOCK.sub('', c).strip()
        who = 'claude' if d['type'] == 'assistant' else 'app' if is_app_turn(d) or c.startswith(APP_PREFIXES) or c.startswith('<') or 'This session is being continued' in c[:200] else 'you'
        rows.append((i, who, c[:400]))
    at = next((k for k, r in enumerate(rows) if r[0] == n), None)
    if at is None: raise SystemExit('message not found')
    return [{'who': w, 'text': t, 'this_one': i == n} for i, w, t in rows[max(0, at - width): at + width + 1]]


def selftest():
    d = tempfile.mkdtemp(); p = os.path.join(d, 'proj'); os.makedirs(os.path.join(p, 'subagents'))
    def u(t, text, **kw): return {'type': 'user', 'timestamp': t, 'cwd': '/w', 'sessionId': 's1', 'message': {'content': text}, **kw}
    wrap = {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'mcp__ccd_turn__wrap_up', 'input': {'actions': [{'label': 'Yes, ship it'}]}}]}}
    rows = [u('2026-11-01T10:00:00Z', 'please check the redirect is live, did you really test it?'),
            u('2026-11-01T10:01:00Z', [{'type': 'text', 'text': '<system-reminder>x</system-reminder>'}, {'type': 'text', 'text': 'no, that is wrong'}]),
            wrap, u('2026-11-01T10:02:00Z', 'Yes, ship it'),
            u('2026-11-01T10:03:00Z', 'Background (from the session that started this one): do X'),
            u('2026-11-01T10:04:00Z', 'This session is being continued from a previous conversation', isCompactSummary=True),
            u('2026-11-01T10:05:00Z', [{'type': 'tool_result', 'content': 'ok'}]),
            u('2026-11-01T10:06:00Z', 'peer note', origin={'kind': 'peer'}),
            u('2026-12-01T09:00:00Z', 'add a sitemap'),
            u('2027-01-01T09:00:00Z', 'after the pin')]
    with open(os.path.join(p, 'a.jsonl'), 'w') as f: f.write('\n'.join(json.dumps(r) for r in rows))
    with open(os.path.join(p, 'b.jsonl'), 'w') as f: f.write(json.dumps(rows[0]))  # same session saved twice
    with open(os.path.join(p, 'subagents', 'c.jsonl'), 'w') as f: f.write(json.dumps(u('2026-11-02T00:00:00Z', 'subagent prompt')))
    r = totals(d, '2026-12-31T00:00:00Z', [])
    m = r['messages']
    assert (m['typed'], m['button_replies']) == (3, 1), m
    assert (m['asked_claude_to_check'], m['corrected_claude']) == (1, 1), m
    assert r['cleaning'] == {'transcripts': 2, 'subagent_files_skipped': 1, 'duplicates_removed': 1, 'auto_summaries_removed': 1, 'app_messages_removed': 2}, r['cleaning']
    assert r['by_month']['2026-12']['typed'] == 1 and r['thin_history']
    assert 'after the pin' not in json.dumps(r) and 'redirect' not in json.dumps(r)  # totals carry no message text
    s = sample(d, '2026-12-31T00:00:00Z', 10)
    assert {x['text'] for x in s} == {'please check the redirect is live, did you really test it?', 'no, that is wrong', 'add a sitemap'}, s
    assert project('/a/repo/.claude/worktrees/x') == '/a/repo' and project('/x/scratch-workspaces/y') is None
    ctx = context(d, s[0]['id'])
    assert any(x['this_one'] for x in ctx)
    print('selftest OK')


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('cmd', choices=['totals', 'sample', 'context', 'selftest'])
    a.add_argument('id', nargs='?')
    a.add_argument('--root', default=ROOT)
    a.add_argument('--at', default=None, help='pin counts to this UTC time, e.g. 2026-12-11T18:00:00Z')
    a.add_argument('--git', nargs='*', default=[], help='folders holding your git repos, e.g. ~/Code')
    a.add_argument('--email', nargs='*', default=[], help='other addresses you commit under (your global git email is always used)')
    a.add_argument('--n', type=int, default=50)
    x = a.parse_args(); at = x.at or now_iso()
    if at > now_iso(): sys.exit('--at is in the future, so later messages and commits would still change the counts. Leave it out to pin to now.')
    if x.cmd == 'selftest': selftest(); sys.exit()
    if not os.path.isdir(x.root): sys.exit(f'No Claude Code history found at {x.root}')
    res = {'totals': lambda: totals(x.root, at, x.git, x.email), 'sample': lambda: {'measured_at': at, 'messages': sample(x.root, at, x.n)},
           'context': lambda: context(x.root, x.id)}[x.cmd]()
    json.dump(res, sys.stdout, indent=1, ensure_ascii=False); print()
