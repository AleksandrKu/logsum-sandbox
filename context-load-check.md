# Context load check

Two rule files were loaded into context this session.

## 1. `/Users/Oleksandr_Kunup/Documents/ai/logsum-sandbox/CLAUDE.md` (project)

**Project context**
- A tiny CLI that summarises synthetic `events.csv` logs.

**Conventions**
- Source code in `src/`, tests in `tests/`, data in `data/`.

**Utilities to prefer**
- Python 3.11 standard library, Ruff, Pytest.

**Escalation gates**
- Ask before adding dependencies.
- Use synthetic data only.
- Never overwrite `spec.md` after sign-off without asking.

## 2. `/Users/Oleksandr_Kunup/.claude/CLAUDE.md` (user's global)

**Working style**
- Verify before claiming done: run the test or command and show the output.
- Placeholders (TODO stubs, `test.skip`/`.only`, unimplemented branches) are blockers. Implement them, or say what is left undone.
- Keep authoring and reviewing as separate passes.
- Check official docs (context7) before writing against an unfamiliar SDK or API.

**Delegation**
- Do the work directly by default.
- Use a subagent only for wide read-only searches (`Explore`) or tasks big enough to crowd out the main thread.

**Questions**
- When a choice is the user's to make, ask with AskUserQuestion (2-4 concrete options). Don't put the question in prose at the end of a message.
