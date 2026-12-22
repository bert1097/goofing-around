# goofing-around: notes for Claude Code

Personal side projects (see `README.md`). Nothing here is Brett AI work.

## Sessions
- Use one Claude Code session per project or task, and archive it at a stopping point.
- Session titles follow `<Status> · <topic> · <PRs>`, where the status is Working, Needs you, Review, Done or Failed and the PRs are the numbers of the PRs the session made. If you retitle your session, keep that format; a cleanup session keeps the status part up to date.
- Before you finish, push your branch and open a PR, so nothing is lost when the session is archived.
- Once the checks pass, merge your own PR yourself and delete its branch. If the repo has no automatic checks, run its tests if it has any, then merge. Don't keep watching the PR after that. Leave PRs from other sessions alone.

## Graduating a project
Projects start here as a folder. When one grows up, it moves to its own repo with `tools/graduate.py`.

Suggest graduating (once, at a stopping point) when a project has two or more of these:
- its own live URL or deploy script
- its own tests or build step
- its own secrets, settings or Cloudflare project
- something Brett wants to show or share on its own
- work that keeps coming back across sessions (roughly 15+ commits)

How:
1. `python3 tools/graduate.py <folder>` is a dry run. It builds the new repo in a temp folder and lists anything still pointing at `<folder>/`.
2. Only after Brett says yes: `python3 tools/graduate.py <folder> --go`. New repos are private unless he asks for `--public`.
3. It opens a PR here that swaps the folder for a pointer in README.md. Brett merges it.
4. Open a session on the new repo and check deploy and tests from the root.

Every graduated page gets the "Powered by Brett AI" footer (`tools/bai-footer.html`: divider, badge, contact line; follows the page's light/dark look). Use `--no-footer` only if Brett says so.

If a project turns into Brett AI work, it does not get its own repo this way. Ask Brett where it goes.
