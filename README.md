# Has AI made you dumber?

A Claude Code skill that looks back over your own Claude Code history and gives you an honest answer, in two parts:

- **A private report** on what you've built, what's stuck, where Claude slips and what's moved, with every number labelled with its scope.
- **A Claude-off test** built from your own work (about 45 minutes): spot five planted errors, explain three words you use, and write a brief. This answers the "dumber?" question; the history alone can't.

You can also make a **share card**. It shows only the numbers you pick, and none of your messages.

Your history is counted on your computer. Claude reads a small sample only after you say yes, and that sample goes to Anthropic like anything else in a Claude Code session. The skill sends nothing to Digital Vision, so we never see it unless you share it.

## Install

You need [Claude Code](https://docs.claude.com/en/docs/claude-code/setup) (in the terminal, the desktop app's Code tab or your IDE).

**The easy way.** Paste this into Claude Code:

> Install the has-ai-made-you-dumber skill from github.com/allthewaylive/has-ai-made-you-dumber, then run it on my history.

**Using plugin commands.** In Claude Code, type:

```
/plugin marketplace add allthewaylive/has-ai-made-you-dumber
/plugin install has-ai-made-you-dumber@has-ai-made-you-dumber
```

Then ask: "Has AI made me dumber?"

### For Claude, if you were asked to install this

Run `claude plugin marketplace add allthewaylive/has-ai-made-you-dumber` and then `claude plugin install has-ai-made-you-dumber@has-ai-made-you-dumber`. If the `claude` command isn't available, clone this repo and copy `skills/has-ai-made-you-dumber` into `~/.claude/skills/`. Then read the installed SKILL.md (a plugin install puts it under `~/.claude/plugins/cache/has-ai-made-you-dumber/`; a copy is at `~/.claude/skills/has-ai-made-you-dumber/SKILL.md`) and follow it from step 1. Don't wait for a restart.

## What happens

1. `scripts/count.py` reads `~/.claude/projects/` on your computer and writes totals to `~/has-ai-made-you-dumber/totals.json`. Those are numbers only, with no message text. It removes duplicated transcripts, automatic summaries, messages the app or another session wrote, and helper-agent files. It counts reply-button picks apart from messages you typed. All counts are pinned to the time they were taken. If you say so, it also counts commits under your git email.
2. Claude asks before reading anything. If you say yes, it reads about 50 short messages and checks the messages around any it uses. The report lists every message it read.
3. `scripts/render.py` writes `report.html`, and refuses to while any finding breaks the rules below.
4. If you want the test, Claude writes the answer key first, then the test paper. You sit it with Claude closed, then say "score my test".

## The rules the report follows

- Every finding is labelled as yours or Claude's. A correction you made to Claude counts for you.
- No message is used without checking the messages around it. App buttons and pasted text don't count as your behaviour.
- No guesses about how you felt.
- Every number says which computer, which dates, and when it was counted.
- No score from the history. The answer comes from your test.

## Limits

- It only sees this computer, and Claude Code only keeps recent transcripts by default (30 days unless you've changed `cleanupPeriodDays`).
- "Asked Claude to check" and "corrected Claude" are pattern matches, so they're approximate. Claude checks a sample before relying on them.
- Commits in your repos were mostly made by Claude at your direction, so the report never counts them as code you wrote.

## Check the scripts

```bash
python3 skills/has-ai-made-you-dumber/scripts/count.py selftest
python3 skills/has-ai-made-you-dumber/scripts/render.py selftest
```

Python 3.8 or later, standard library only, with no network calls.

## Licence

MIT for the code. The sticker artwork and Tweak the mascot are © Digital Vision. The embedded fonts are under the SIL Open Font License 1.1. See [LICENSE](LICENSE).

Not made, endorsed or sponsored by Anthropic. Claude and Claude Code are trade marks of Anthropic PBC.

Has AI made you dumber? A Digital Vision exercise. [wearedigitalvision.com](https://wearedigitalvision.com)
