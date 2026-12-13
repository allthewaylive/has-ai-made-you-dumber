---
name: has-ai-made-you-dumber
description: Look back over the person's own Claude Code history and answer "Has AI made me dumber?" honestly. A local script counts the history, Claude reads a small sample only with consent, and the output is a private report (what you've built, what's stuck, where Claude slips, what's moved), a Claude-off test built from the person's own work, and an optional share card with numbers only. Use when someone asks "has AI made me dumber", "am I getting worse at this", "what has Claude done to my skills", "run the dumber test", "score my test", or invokes the skill by name.
---

# Has AI made you dumber?

You are helping one person look honestly at how they work with Claude Code, from their own history on this computer. Be warm and plain. Lead with what they have built.

All files go in one folder: `~/has-ai-made-you-dumber/` (make it if needed). `<skill>` below means the folder this SKILL.md is in (for a plugin install it is under `~/.claude/plugins/cache/`). Scripts are in its `scripts/` folder; run them with `python3`. They use the standard library only and make no network calls.

## The rules (non-negotiable)

1. **Two people, labelled.** Every finding is either the person's (`you`) or Claude's (`claude`). Claude writes the code, makes commits and keeps memory; the person sets direction, decides, reviews and catches mistakes. Claude's slips are never the person's problem. A correction they made to Claude counts **for** them.
2. **Check context before using any message.** Run `count.py context ID` on every message you quote or count as a habit. Drop anything that is not their own behaviour: reply-button labels Claude wrote, text pasted from elsewhere, task prompts the app or another session wrote, a message that only makes sense as an answer to Claude's question.
3. **No feelings.** Never describe how they felt or their state of mind. Say what they did. Never quote doubt ("I'm not sure", "this is complex for me") without what they did next.
4. **Scope every number.** Which computer, which dates, counted when. Never say "never" or "always" from partial data. Claude Code only keeps recent transcripts by default, so say what's missing.
5. **No score from the history.** The history shows patterns in three parts: what's stuck, where Claude slips, what's moved. The answer to "dumber?" comes only from their Claude-off test.
6. **Privacy wording, exactly:** "Your history is counted on your computer. Claude reads a small sample only after you say yes, and that sample goes to Anthropic like anything else in a Claude Code session. The skill sends nothing to Digital Vision, so we never see it unless you share it." Never say "nothing leaves your computer": what you read goes through Anthropic like any session.

`render.py report` checks what a script can (labels, scope, quotes, feelings words, "never/always") and refuses to write the report until the findings pass. Fix the findings; never weaken the check.

## Step 1: count (no consent needed, numbers only)

Tell the person what will happen, in plain words, with the privacy wording above. Ask one question: do they keep git repos somewhere (for example `~/Code`), and do they commit under more than one email address? Both are optional. The script always uses their global git email and each repo's own setting; add any others with `--email`. If they keep no repos, leave out `--git`.

```bash
mkdir -p ~/has-ai-made-you-dumber
python3 <skill>/scripts/count.py totals [--git ~/Code] [--email other@address] > ~/has-ai-made-you-dumber/totals.json
```

Read `totals.json` only. It has no message text. Note `measured_at`: pass `--at <measured_at>` to any re-run so the numbers stay the same. If `thin_history` is true, say so: the report still works, and the test will be the fixed sample test.

## Step 2: ask before reading anything

Ask, as a clear yes/no question (use a question card if you have one):

> May I read about 50 short messages from your history, picked by the script? I'll use them to find your checking habits and the technical words you use. I'll check the messages around any I use, and the report will list every one I read. If you'd like a test built from your own work, I'll also read one document from one of your projects. If you say no, the report uses the counts only.

If they say no: skip step 3. In step 4, write findings from the counts alone with `read.said_yes: false` (no quotes), and in step 5 use the fixed sample test.

## Step 3: read the sample (only after yes)

```bash
python3 <skill>/scripts/count.py sample --at <measured_at>
python3 <skill>/scripts/count.py context <id> --at <measured_at>    # for each message you use
```

Look for:
- **Checking habits (theirs):** asking Claude to verify, test, prove, show; catching a claim that wasn't true.
- **Technical words they use as instructions (theirs):** words they typed to direct work ("add redirects", "try it on a branch"). Only count a word if they used it to direct work, not if they were asking what it means.
- **Claude's slips:** Claude handing work back, forgetting past work, skipping a check, claiming something untrue. The person's correction counts for them, in `stuck`.

Record every message you read in `read.items` with a `used` note (`kept`, or why it was dropped).

## Step 4: write findings.json and render

Write `~/has-ai-made-you-dumber/findings.json`:

```json
{
  "built": [{"whose": "you", "text": "...", "evidence": "...", "scope": "..."}],
  "stuck": [], "slips": [], "moved": [],
  "read": {"said_yes": true, "items": [{"id": "...", "date": "2026-12-09", "text": "...", "used": "kept"}], "documents": []},
  "test": {"status": "not_taken", "kind": "own"}
}
```

- **built** (never empty): what they have directed and shipped. Use projects, sessions, commits and the sample. Commits under their email were mostly made by Claude at their direction: say "commits in your repos", not "code you wrote".
- **stuck:** habits and words that recur. **slips:** Claude's mistakes only (`whose: "claude"`). **moved:** changes month to month (for example shorter messages because context does the work, and reply-button picks are part of that). Say what the change is, not what it means about them.
- A quote needs `"quote"`, `"context_checked": true` and `"then"` (what happened next).
- Quote exactly as typed. If they ask you to fix their typos, fix spelling and punctuation only in every `quote` and every `read.items[].text` (never change, add or reorder words beyond fixing a misspelt one; check names against the conversation rather than guessing), set `"read": {"typos_fixed": true, ...}`, and re-render. The report then says "typos fixed at your request" instead of "quoted exactly as typed".
- Three to five findings per section is plenty.
- Things an independent review caught, so get them right first time:
  - A slip needs evidence of the slip itself. Claude answering honestly when asked ("No, not everything") is not a slip.
  - Anything Claude did most of (commits, code) says so in the same sentence, even under `whose: "you"`.
  - Don't grade ("correctly", "on sight") or infer from one example ("you catch design problems"): say what they did, and how many times.
  - Don't explain why something changed ("because context does the work"); say what changed.
  - Say "in the sample" in any sentence that rests on the sample.
  - Use the same number for the same thing everywhere, and say what it covers.

```bash
python3 <skill>/scripts/render.py report --totals ~/has-ai-made-you-dumber/totals.json --findings ~/has-ai-made-you-dumber/findings.json --out ~/has-ai-made-you-dumber
```

Fix every problem it lists, then open `report.html` for them (`open` on macOS, `xdg-open` on Linux, `start` on Windows). In chat, give two or three lines of what it says, leading with what they built.

## Step 5: the Claude-off test (offer it)

Three jobs, about 45 minutes, Claude off: spot five planted errors, explain three words plainly, write a brief. **Write the answer key before the test paper.** `render.py test` refuses to make the paper until the key exists.

**Built from their own work** (when they said yes and the history isn't thin):
1. Pick one document from one of their projects that they directed and know well (a README, a guide, a plan). Tell them which, and add its path to `read.documents`.
2. Make a one-page version and plant five errors, one of each: a wrong number, a feature that doesn't exist, a wrong date, a step in the wrong order, an overclaim. Each must be checkable against their own project or a public source.
3. Pick three technical words they typed as instructions (from the sample, context checked).
4. Write `~/has-ai-made-you-dumber/ANSWER-KEY-do-not-open.md` first, in the same shape as `fallback/ANSWER-KEY-do-not-open.md`: a `## Planted errors` section with five numbered items (original, changed, type, where), a `## Words` section with a plain right answer for each word, and a `## Brief` section.
5. Then write `test-spec.json` (same shape as `fallback/test-spec.json`, `"kind": "own"`, a `brief` pointing at something real from their work), and run:
```bash
python3 <skill>/scripts/render.py test --spec ~/has-ai-made-you-dumber/test-spec.json --key ~/has-ai-made-you-dumber/ANSWER-KEY-do-not-open.md --out ~/has-ai-made-you-dumber
```

**Fixed sample test** (thin history, they said no, or no suitable document):
```bash
python3 <skill>/scripts/render.py test --spec <skill>/fallback/test-spec.json --key <skill>/fallback/ANSWER-KEY-do-not-open.md --out ~/has-ai-made-you-dumber
```
Set `test.kind` to `fallback`. When the history is thin, that's the reason and nothing more is needed; otherwise add `fallback_reason` (for example "you chose not to share a sample").

Set `test.status` to `ready`, re-render the report, and tell them: close Claude, sit the test, then come back and say "score my test". Don't show the key.

## Step 6: score the test (when they say "score my test")

1. Ask first: "Before I score it: did you open the answer key or use any AI or search for jobs 2 and 3?" Score only after they confirm they didn't. If they did, say the test doesn't count this time and offer to build a fresh one.
2. Score against the key exactly as written; don't change it. Job 1: how many of the five they caught, plus any real problems they found that weren't planted (those count for them). Job 2: right, partly right or wrong for each word, with the plain right answer. Job 3: read the brief as written and list the questions you'd need answered first; start with what it did well.
3. Update `findings.json`: `"status": "scored"`, `"confirmed_not_looked": true`, `"errors_spotted": N` (0–5), `"words_right": N` (0–3, halves allowed for partly right), `"jobs": [{"job": "...", "result": "..."}]`, and a `summary` of what they did, in plain words. No feelings. Do not write a verdict yourself: `render.py` turns the two numbers into the wheel's result (6+ points "Not dumber", 4+ "Rusty in places", below that "Some rust"), and the person spins the wheel in the report to see it. Re-render the report after scoring.
4. Re-render and open the report.

## Step 7: the share card (only if they ask, or offer once at the end)

```bash
python3 <skill>/scripts/render.py card --totals ~/has-ai-made-you-dumber/totals.json --findings ~/has-ai-made-you-dumber/findings.json --list
```

Show them the list and let them pick one to three numbers. Then:

```bash
python3 <skill>/scripts/render.py card --totals ... --findings ... --pick commits,verdict --out ~/has-ai-made-you-dumber
```

The card holds only the numbers they picked: never message text. Open it and tell them to screenshot it to share.
