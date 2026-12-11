#!/usr/bin/env python3
"""Turn totals.json + findings.json into the private report, the share card and the test paper. Standard library only.

  render.py report --totals T --findings F --out DIR
  render.py card   --totals T [--findings F] --pick KEY,KEY --out DIR     (render.py card --totals T --list shows the keys)
  render.py test   --spec S --key K --out DIR
  render.py selftest

`report` refuses (exit 1) and lists every finding that breaks the built-in rules, so they get fixed rather than shipped.
"""
import argparse, base64, datetime, html, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, '..', 'report')
LINK = 'https://wearedigitalvision.com/has-ai-made-you-dumber'
LINK_TEXT = 'wearedigitalvision.com/has-ai-made-you-dumber'
FEELINGS = re.compile(r"\b(feel|feels|felt|feeling\w*|frustrat\w*|confus\w*|anxious|anxiety|worr(y|ied|ies)|overwhelm\w*|struggl\w*|lazy|stupid|dumb\w*|afraid|scared|stress\w*|insecur\w*|annoyed|impatient|happy|excited|nervous|panic\w*|embarrass\w*|lost confidence)\b", re.I)
GRADE = re.compile(r"\b(correctly|incorrectly|careless\w*|sloppy|clever|smart|impressive|on sight|without being asked)\b", re.I)
ABSOLUTE = re.compile(r"\b(never|always|every time|nothing leaves)\b", re.I)
SECTIONS = ('built', 'stuck', 'slips', 'moved')
e = html.escape


def sticker(name):
    with open(os.path.join(TPL, 'stickers', name + '.webp'), 'rb') as f:
        return 'data:image/webp;base64,' + base64.b64encode(f.read()).decode()


def tweak(pose, cls=''):
    """Tweak, the series mascot: two frames stacked; CSS flips between them."""
    one = lambda k, c: f'<svg class="{c}" viewBox="0 0 72 88" aria-hidden="true" focusable="false"><use href="#t-{pose}{k}"/></svg>'
    return f'<span class="tw {cls}" data-pose="{pose}" aria-hidden="true">{one("", "a")}{one("-b", "b")}</span>'


# The wheel's slices. It always lands on the true result: the test's verdict, or "Your test decides".
WHEEL = ['Not dumber', 'Genius loading…', 'Rusty in places', 'Ask Pete', 'Your test decides', 'Some rust', 'Sharper than ever?', 'Too soon to tell']


def verdict(test):
    """(slice, headline, detail). Only a scored Claude-off test can say anything; the history can't."""
    if test.get('status') != 'scored':
        return ('Your test decides', 'Your test decides.',
                "Your history shows how you work <i>with</i> Claude, not what you can do without it. So the wheel can't say yet. Your 45-minute Claude-off test can.")
    er, wr = test.get('errors_spotted', 0), test.get('words_right', 0)
    pts = er + wr
    detail = f'With Claude off you spotted {er} of 5 planted errors and explained {wr:g} of 3 words.'
    if pts >= 6: return ('Not dumber', 'Not dumber.', detail)
    if pts >= 4: return ('Rusty in places', 'Not dumber. Rusty in places.', detail + ' The rusty bits are named below.')
    return ('Some rust', 'Some rust, and now you know exactly where.', detail + ' Each gap is named below, with the plain answer.')


def story(t, f=None):
    """Numbers that compare something, for the tiles and the card. key -> (big, label)."""
    k = {}
    g = (t.get('git') or {}).get('by_month', {})
    first = min((m for m, v in g.items() if v['with_claude_coauthor_line']), default=None)
    if first:
        before = sum(v['commits'] for m, v in g.items() if m < first); since = sum(v['commits'] for m, v in g.items() if m >= first)
        k['commits'] = (f'{before:,} → {since:,}', f'commits in my repos before Claude co-wrote one, and since ({datetime.date(int(first[:4]), int(first[5:]), 1):%b %Y})')
    m = t['messages']; tot = m['typed'] + m['button_replies']
    if m['button_replies'] and tot:
        k['buttons'] = (f'1 in {round(tot / m["button_replies"])}', 'of my replies were a click on a button Claude offered')
    if m.get('median_words_typed'):
        k['words'] = (f'{m["median_words_typed"]} words', 'in a typical message I type to Claude')
    test = (f or {}).get('test', {})
    if test.get('status') == 'scored':
        k['verdict'] = (verdict(test)[1].split('.')[0] + '.', 'my Claude-off test result')
        k['errors_spotted'] = (f"{test.get('errors_spotted', 0)}/5", 'planted errors I spotted, Claude off')
        k['words_right'] = (f"{test.get('words_right', 0):g}/3", 'technical words I explained, Claude off')
    return k


def fill(tpl, **kw):
    s = open(os.path.join(TPL, tpl)).read()
    s = re.sub(r'\{\{S_(\w+)\}\}', lambda m: sticker(m.group(1)), s)
    s = re.sub(r'\{\{FONT_(\w+)\}\}', lambda m: 'data:font/woff2;base64,' + base64.b64encode(open(os.path.join(TPL, 'fonts', m.group(1) + '.woff2'), 'rb').read()).decode(), s)
    s = s.replace('{{TWEAK_DEFS}}', open(os.path.join(TPL, 'tweak.svg')).read().split('\n', 1)[1])
    s = re.sub(r'\{\{T_(\w+)\}\}', lambda m: tweak(m.group(1)), s)
    for k, v in kw.items(): s = s.replace('{{%s}}' % k, v)
    left = re.findall(r'\{\{\w+\}\}', s)
    assert not left, f'unfilled slots in {tpl}: {left}'
    return s


def day(iso):
    d = datetime.date.fromisoformat(iso[:10]); return f'{d.day} {d:%b %Y}'  # %-d breaks on Windows


def scope_line(t):
    s = t['scope']
    m = t['measured_at']; at = f"{day(m)}, {m[11:16]} UTC"
    span = f"from {day(s['first_message'])} to {day(s['last_message'])}" if s.get('first_message') else 'no messages found'
    return f"This computer only · Claude Code history {span} · counted at {at}"


def lint(f, t):
    """Every built-in rule a script can check. Returns a list of plain-English problems."""
    bad = []
    if not f.get('built'): bad.append('built: lead with what they have built; this section is empty')
    for sec in SECTIONS:
        for i, x in enumerate(f.get(sec, [])):
            w = f'{sec}[{i}]'
            if x.get('whose') not in ('you', 'claude'): bad.append(f"{w}: whose must be 'you' or 'claude'")
            if sec == 'slips' and x.get('whose') != 'claude': bad.append(f"{w}: 'Where Claude slips' holds Claude's mistakes only; a correction the person made belongs in 'stuck' as theirs")
            for k in ('text', 'evidence', 'scope'):
                if not str(x.get(k, '')).strip(): bad.append(f'{w}: needs {k}')
            if x.get('quote') and not (x.get('context_checked') is True and str(x.get('then', '')).strip()):
                bad.append(f'{w}: a quote needs context_checked: true and then (what they did next)')
            for k in ('text', 'evidence', 'scope', 'then'):
                v = str(x.get(k, ''))
                if FEELINGS.search(v): bad.append(f'{w}.{k}: describes a feeling or state of mind ("{FEELINGS.search(v).group(0)}"); say what they did instead')
                if GRADE.search(v): bad.append(f'{w}.{k}: "{GRADE.search(v).group(0)}" grades the person or claims more than the evidence; describe what they did')
                if ABSOLUTE.search(v): bad.append(f'{w}.{k}: "{ABSOLUTE.search(v).group(0)}" claims more than partial data can show')
    if any(x.get('quote') for s in SECTIONS for x in f.get(s, [])) and not f.get('read', {}).get('said_yes'):
        bad.append('quotes need the sample, and read.said_yes is not true')
    test = f.get('test', {})
    if test.get('status') == 'scored':
        if test.get('confirmed_not_looked') is not True: bad.append('test: scored only after the person confirms they did not open the answer key')
        for k in ('summary',):
            v = str(test.get(k, ''))
            if FEELINGS.search(v): bad.append(f'test.{k}: describes a feeling ("{FEELINGS.search(v).group(0)}")')
    if test.get('kind') == 'fallback' and t.get('thin_history') is False and not test.get('fallback_reason'):
        bad.append('test: fallback used on a full history; give fallback_reason')
    return bad


def findings_html(items, how='quoted exactly as typed'):
    if not items: return '<p class="small">Nothing to show here from this history.</p>'
    out = []
    for x in items:
        who = 'You' if x['whose'] == 'you' else 'Claude'
        q = f' <q>{e(x["quote"])}</q> <span class="small">({how})</span> Then: {e(x["then"])}' if x.get('quote') else ''
        out.append(f'<li><span class="who {x["whose"]}">{who}</span>{e(x["text"])}{q}'
                   f'<span class="ev">How we know: {e(x["evidence"])}</span><span class="sc">Scope: {e(x["scope"])}</span></li>')
    return '<ul class="f">' + ''.join(out) + '</ul>'


def months_html(t):
    g = (t.get('git') or {}).get('by_month', {})
    rows = sorted(set(t['by_month']) | set(k for k in g if k >= min(t['by_month'] or ['9999'])))
    if not rows: return ''
    top = max([t['by_month'].get(k, {}).get('typed', 0) for k in rows] + [1])
    head = '<tr><th>Month</th><th>Messages you typed</th><th>Median words</th><th>Reply-button picks</th><th>Asked Claude to check*</th><th>Corrected Claude*</th>' + ('<th>Commits</th>' if g else '') + '</tr>'
    body = ''
    for k in rows:
        m = t['by_month'].get(k, {}); n = m.get('typed', 0)
        body += (f'<tr><td>{datetime.date(int(k[:4]), int(k[5:]), 1).strftime("%b %Y")}</td><td class="n">{n}<span class="meter" style="width:{round(90*n/top)}px" aria-hidden="true"></span></td>'
                 f'<td class="n">{m.get("median_words_typed", "–") if m else "–"}</td><td class="n">{m.get("button_replies", "–")}</td>'
                 f'<td class="n">{m.get("asked_claude_to_check", "–")}</td><td class="n">{m.get("corrected_claude", "–")}</td>'
                 + (f'<td class="n">{g.get(k, {}).get("commits", 0)}</td>' if g else '') + '</tr>')
    return (f'<div class="scroll" tabindex="0" role="region" aria-label="Month by month"><table><caption class="small" style="text-align:left;padding:8px 10px">Month by month. {e(scope_line(t))}</caption>{head}{body}</table></div>'
            '<p class="small">* Pattern matches, so approximate. Reply-button picks are answers you chose from buttons Claude offered: the decision was yours, the words were Claude\'s, so they are left out of word counts.</p>')


def tiles(t):
    out = [(t['projects']['folders_worked_in'], f"projects in the {span_days(t)} days this history covers")] + [story(t)[k] for k in ('commits', 'buttons') if k in story(t)]
    you = lambda l: l.replace('my ', 'your ').replace('I ', 'you ')
    return ''.join(f'<div class="tile"><b>{e(str(v))}</b><span>{e(you(l))}</span></div>' for v, l in out)


def span_days(t):
    s = t['scope']
    return (datetime.date.fromisoformat(s['last_message'][:10]) - datetime.date.fromisoformat(s['first_message'][:10])).days + 1 if s.get('first_message') else 0


def wheel_svg(target):
    """An SVG wheel, slices drawn from WHEEL; JS spins it so `target` ends under the pointer."""
    import math
    n, r, out = len(WHEEL), 150, []
    fills = ['#F2A839', '#F0E9D6', '#E84A2C', '#fff', '#7CB89A', '#F0E9D6', '#F2A839', '#fff']
    inks = ['#181410'] * 8
    for i, label in enumerate(WHEEL):
        a0, a1 = 2 * math.pi * i / n - math.pi / 2, 2 * math.pi * (i + 1) / n - math.pi / 2
        p = f'M0 0L{r * math.cos(a0):.1f} {r * math.sin(a0):.1f}A{r} {r} 0 0 1 {r * math.cos(a1):.1f} {r * math.sin(a1):.1f}Z'
        mid = 360 * (i + .5) / n
        out.append(f'<path d="{p}" fill="{fills[i]}" stroke="#181410" stroke-width="3"/>'
                   f'<text transform="rotate({mid - 90:.1f}) translate(84 0)" text-anchor="middle" dominant-baseline="middle" fill="{inks[i]}">{e(label)}</text>')
    return (f'<svg class="wheel" viewBox="-160 -160 320 320" data-target="{WHEEL.index(target)}" data-n="{n}" aria-hidden="true">'
            f'<circle r="156" fill="#181410"/><g class="spin">{"".join(out)}<circle r="22" fill="#181410"/><circle r="9" fill="#E84A2C"/></g></svg>')


def answer_html(t, test):
    target, head, detail = verdict(test)
    jobs = ''.join(f'<li><b>{e(j["job"])}:</b> {e(j["result"])}</li>' for j in test.get('jobs', []))
    if test.get('status') == 'scored':
        after = (f'<p>{e(test.get("summary", ""))}</p><ul>{jobs}</ul>'
                 + ('<p class="small">This was the fixed sample test.</p>' if test.get('kind') == 'fallback' else ''))
    else:
        why = ''
        if test.get('kind') == 'fallback':
            why = ' Your history here was too thin to build a test from your own work, so it is the fixed sample test.' if t.get('thin_history') else f' It is the fixed sample test: {e(test.get("fallback_reason", ""))}.'
        after = (f'<p class="cta"><a href="test-paper.html">Open your test paper</a> <span class="small">Close Claude, take 45 minutes, then come back and say "score my test". The wheel will spin for real.{why}</span></p>'
                 if test.get('status') == 'ready' else '<p>Ask Claude to "set up my test" when you have 45 minutes.</p>')
    return {'WHEEL': wheel_svg(target), 'V_HEAD': e(head), 'V_DETAIL': detail if test.get('status') != 'scored' else e(detail), 'V_AFTER': after}


def read_html(f):
    r = f.get('read', {})
    if not r.get('said_yes'):
        return '<p>You chose not to let Claude read a sample, so everything here comes from counts made on your computer.</p>'
    items = ''.join(f'<li>{e(x.get("date", ""))}: “{e(x["text"])}” <span class="small">({e(x.get("used", "read"))})</span></li>' for x in r.get('items', []))
    docs = ''.join(f'<li>{e(d)}</li>' for d in r.get('documents', []))
    return (f'<details><summary>Exactly what Claude read: {len(r.get("items", []))} messages</summary><p class="small">{"Typos fixed at your request; words and order as you typed them" if r.get("typos_fixed") else "Quoted exactly as typed"}. This list is only for you: cut it before you share this report.</p><ul>{items}</ul></details>'
            + (f'<details><summary>Documents Claude read to build your test: {len(r.get("documents", []))}</summary><ul>{docs}</ul></details>' if docs else ''))


def cleaning_html(t):
    c = t['cleaning']
    return ('<p class="small">Counted by a script on your computer, before Claude saw anything. '
            f"It read {c.get('transcripts', 0)} transcripts, skipped {c.get('subagent_files_skipped', 0)} helper-agent files, and removed "
            f"{c.get('duplicates_removed', 0)} duplicated messages (one session saved twice), {c.get('auto_summaries_removed', 0)} automatic summaries and "
            f"{c.get('app_messages_removed', 0)} messages written by the app or another session. {e(t['scope'].get('note', ''))}</p>")


def report(t, f, out):
    bad = lint(f, t)
    if bad:
        print('Report not written. Fix these first:\n- ' + '\n- '.join(bad), file=sys.stderr); return 1
    how = 'typos fixed at your request' if f.get('read', {}).get('typos_fixed') else 'quoted exactly as typed'
    page = fill('template.html', TITLE='Has AI made you dumber? Your report', SCOPE=e(scope_line(t)),
                **answer_html(t, f.get('test', {})), BUILT_TILES=tiles(t), BUILT=findings_html(f['built']),
                STUCK=findings_html(f.get('stuck', []), how), SLIPS=findings_html(f.get('slips', []), how), MOVED=findings_html(f.get('moved', [])),
                MONTHS=months_html(t), READ=read_html(f), CLEANING=cleaning_html(t), LINK=LINK, LINK_TEXT=LINK_TEXT)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'report.html'), 'w').write(page)
    print(os.path.join(out, 'report.html')); return 0


def card_keys(t, f):
    return story(t, f)


def card(t, f, pick, out):
    keys = card_keys(t, f)
    unknown = [p for p in pick if p not in keys]
    if unknown or not 1 <= len(pick) <= 3 or not keys: sys.exit(f'Pick 1 to 3 of: {", ".join(keys)}' + (f' (unknown: {unknown})' if unknown else ''))
    nums = ''.join(f'<div class="num"><b>{e(str(keys[p][0]))}</b><span>{e(keys[p][1])}</span></div>' for p in pick)
    alt = 'Has AI made you dumber? ' + ', '.join(f'{keys[p][0]} {keys[p][1]}' for p in pick) + '. A Digital Vision exercise.'
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'card.html'), 'w').write(fill('card.html', NUMS=nums, ALT=e(alt), LINK_TEXT=LINK_TEXT))
    print(os.path.join(out, 'card.html'))


def test_paper(spec, key_path, out):
    if not os.path.isfile(key_path): sys.exit('Write the answer key first: the test paper is only made once the key exists.')
    key = open(key_path).read()
    planted = re.findall(r'^\s*[1-5]\.\s+\S', key.split('## Planted errors', 1)[-1].split('\n## ', 1)[0], re.M) if '## Planted errors' in key else []
    if len(planted) != 5: sys.exit('The answer key needs a "## Planted errors" section with five numbered items.')
    missing = [w for w in spec['words'] if w.lower() not in key.lower()]
    if len(spec['words']) != 3 or missing: sys.exit(f'The test needs exactly three words, each covered in the key (missing: {missing}).')
    doc = f'<h3>{e(spec["doc_title"])}</h3>' + ''.join(
        (f'<h4>{e(s["heading"])}</h4>' if s.get('heading') else '') + ''.join(f'<p>{e(p)}</p>' for p in s['paragraphs']) for s in spec['sections'])
    words = ''.join(f'<p><b>{e(w)}</b></p><div class="lines"></div><div class="lines"></div><div class="lines"></div>' for w in spec['words'])
    kind = ('Built from your own work.' if spec['kind'] == 'own' else
            'The fixed sample test, used when there is not enough of your own work in your history to build one from.')
    page = fill('test-paper.html', KIND=e(kind), KEY=e(os.path.basename(key_path)), DOC_INTRO=e(spec['doc_intro']), DOC=doc,
                WORDS_INTRO=e(spec['words_intro']), WORDS=words, BRIEF=e(spec['brief']))
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'test-paper.html'), 'w').write(page)
    print(os.path.join(out, 'test-paper.html'))


def selftest():
    t = {'measured_at': '2026-12-11T20:00:00Z', 'scope': {'first_message': '2026-12-01', 'last_message': '2026-12-11', 'note': ''},
         'cleaning': {'transcripts': 2}, 'messages': {'typed': 3, 'button_replies': 1, 'median_words_typed': 4},
         'by_month': {'2026-12': {'typed': 3, 'button_replies': 1, 'median_words_typed': 4, 'asked_claude_to_check': 1, 'corrected_claude': 1}},
         'projects': {'folders_worked_in': 1, 'sessions': 1}, 'thin_history': True}
    good = {'built': [{'whose': 'you', 'text': 'Directed a site move.', 'evidence': 'counts', 'scope': 'this computer, Dec 2026'}],
            'slips': [{'whose': 'claude', 'text': 'Asked you to do steps it could do itself.', 'evidence': 'sample', 'scope': 'Dec 2026',
                       'quote': "why are you asking me", 'context_checked': True, 'then': 'Claude did the step.'}],
            'read': {'said_yes': True, 'items': [{'date': '2026-12-02', 'text': 'why are you asking me', 'used': 'kept'}]},
            'test': {'status': 'ready', 'kind': 'fallback'}}
    assert lint(good, t) == [], lint(good, t)
    bad = {'built': [], 'slips': [{'whose': 'you', 'text': 'You felt confused and never checked.', 'evidence': 'x', 'scope': '', 'quote': 'hmm'}],
           'test': {'status': 'scored'}}
    problems = '\n'.join(lint(bad, t))
    assert any('grades' in p for p in lint({'built': [{'whose': 'you', 'text': 'You use words correctly.', 'evidence': 'x', 'scope': 'y'}]}, t))
    for want in ('built:', "Claude's mistakes only", 'needs scope', 'context_checked', 'feeling', '"never"', 'answer key', 'said_yes'):
        assert want in problems, (want, problems)
    d = tempfile.mkdtemp()
    assert report(t, good, d) == 0
    page = open(os.path.join(d, 'report.html')).read()
    assert 'quoted exactly as typed' in page
    assert page.index("What you've built") < page.index('Spin the wheel') < page.index('Where Claude slips') and 'nothing leaves' not in page.lower()
    assert 'data:image/webp;base64,' in page
    card(t, good, ['buttons', 'words'], d)
    c = open(os.path.join(d, 'card.html')).read()
    assert 'why are you asking' not in c and '1 in 4' in c and '4 words' in c
    assert verdict({'status': 'scored', 'errors_spotted': 5, 'words_right': 2})[0] == 'Not dumber' and verdict({})[0] == 'Your test decides'
    assert all(verdict({'status': 'scored', 'errors_spotted': a, 'words_right': b})[0] in WHEEL for a in range(6) for b in (0, 1.5, 3))
    print('selftest OK')


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('cmd', choices=['report', 'card', 'test', 'selftest'])
    a.add_argument('--totals'); a.add_argument('--findings'); a.add_argument('--out', default='.')
    a.add_argument('--pick', default=''); a.add_argument('--list', action='store_true')
    a.add_argument('--spec'); a.add_argument('--key')
    x = a.parse_args()
    load = lambda p: json.load(open(p)) if p else {}
    if x.cmd == 'selftest': selftest()
    elif x.cmd == 'report': sys.exit(report(load(x.totals), load(x.findings), x.out))
    elif x.cmd == 'card' and x.list: [print(f'{k}: {v[0]} {v[1]}') for k, v in card_keys(load(x.totals), load(x.findings)).items()]
    elif x.cmd == 'card': card(load(x.totals), load(x.findings), [p for p in x.pick.split(',') if p], x.out)
    elif x.cmd == 'test': test_paper(load(x.spec), x.key, x.out)
