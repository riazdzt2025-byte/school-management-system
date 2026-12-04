# GitHub Copilot & Coding Agent Instructions

Always follow [`AGENTS.md`](../AGENTS.md) and [`.github/agents/school-system-maintainer.agent.md`](agents/school-system-maintainer.agent.md).

## Key Standing Rules
1. **Merge to `main` on completion (Owner Policy):** Work on the active session branch (never switch branches or direct-push to `main`). Once requested changes, documentation updates, local checks (`python manage.py check`, `python manage.py makemigrations --check --dry-run`, relevant Django & Node tests), and PR CI checks (`gh pr checks <PR>`) pass, **open a PR against `main` (`gh pr create --base main`) and merge it into `main` (`gh pr merge <number> --merge`) at the end of the task**, unless the user explicitly asks not to merge or checks fail.
2. **Do not restore SSC Registration / BoardResult** (retired in migration `0035`; guarded by `RetiredBoardFeatureTests`).
3. **Never commit secrets, SQLite DBs, backups, or media** (`.env`, `db.sqlite3`, `media/`, `backups/`, `.restore-drill/`), and never edit existing migration `operations` (use new append-only migrations only).
4. **Prompt synchronization:** Whenever `docs/prompts/prompt-*.md` files are modified, regenerate derived files (`ALL_PROMPTS.md`, `copy-paste/`, `HANDOFF-START.md`, `export/` PDF & DOCX) via `scripts/build_prompt_exports.py --variants all`.
