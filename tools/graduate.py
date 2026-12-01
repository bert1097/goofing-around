#!/usr/bin/env python3
"""Graduate a project folder out of goofing-around into its own GitHub repo.

Usage (run from anywhere inside goofing-around):
    python3 tools/graduate.py parts-bin                 # dry run: builds the new repo locally, changes nothing
    python3 tools/graduate.py parts-bin --go            # creates bert1097/parts-bin (private) and opens the cleanup PR
    python3 tools/graduate.py parts-bin --name pb --public --go

What it does:
  1. Splits <folder> out with its full commit history (git subtree split), so the new repo
     starts with every commit that touched the project, rewritten as if the folder were the root.
  2. In the new repo: the project's section of this README becomes README.md, CLAUDE.md is
     copied over, and doc paths like `parts-bin/tests/run.js` become `tests/run.js`.
     A "Graduated from" note records where it came from and the last commit here.
     Every page (*.html outside tests/ and research/) gets the "Powered by Brett AI" footer from
     tools/bai-footer.html, unless it already has one. Skip with --no-footer.
  3. With --go: creates the GitHub repo (private unless --public) and pushes it as main.
  4. With --go: opens a PR here that removes the folder and leaves a pointer in README.md.
     Nothing is deleted until you merge that PR, and git history keeps the old copy either way.

Needs git, python3, and (for --go) the gh CLI signed in to an account that can create repos.
"""
import argparse, datetime, os, re, shutil, subprocess, sys, tempfile, pathlib

OWNER = "bert1097"
TEXT_EXT = {".md", ".txt"}            # files where every `<folder>/` path is rewritten
CODE_EXT = {".py", ".js", ".sh", ".mjs", ".ts"}  # only comment lines are rewritten


def run(cmd, cwd=None, check=True, capture=True):
    r = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture)
    if check and r.returncode != 0:
        sys.exit(f"\n✗ {' '.join(cmd)}\n{(r.stderr or r.stdout or '').strip()}")
    return (r.stdout or "").strip()


def readme_section(readme: str, folder: str):
    """Return (start, end, text) of the top-level '# ' section that mentions `folder/`."""
    heads = [m.start() for m in re.finditer(r"(?m)^# ", readme)] + [len(readme)]
    for a, b in zip(heads, heads[1:]):
        if f"{folder}/" in readme[a:b]:
            body = readme[a:b]
            body = re.sub(r"\n-{3,}\s*$", "\n", body.rstrip() + "\n")  # drop the trailing --- divider
            return a, b, body.rstrip() + "\n"
    return None


def rewrite_paths(root: pathlib.Path, folder: str):
    changed = []
    pat = re.compile(rf"(?<![\w./-]){re.escape(folder)}/")
    for p in root.rglob("*"):
        if ".git" in p.parts or not p.is_file():
            continue
        if p.suffix in TEXT_EXT:
            s = p.read_text(errors="ignore")
            n = pat.sub("", s)
        elif p.suffix in CODE_EXT:
            s = p.read_text(errors="ignore")
            n = "\n".join(pat.sub("", ln) if ln.lstrip().startswith(("#", "//", "*", "/*", "Usage", "usage")) else ln
                          for ln in s.split("\n"))
        else:
            continue
        if n != s:
            p.write_text(n)
            changed.append(str(p.relative_to(root)))
    leftovers = run(["git", "grep", "-n", f"{folder}/"], cwd=root, check=False)
    return changed, leftovers


FOOTER_SKIP = {"tests", "research", "node_modules", ".git"}


def add_footer(root: pathlib.Path, footer: str):
    added = []
    for p in sorted(root.rglob("*.html")):
        if FOOTER_SKIP & set(p.relative_to(root).parts):
            continue
        s = p.read_text(errors="ignore")
        if "bai-footer" in s:
            continue
        i = s.lower().rfind("</body>")
        s = s[:i] + footer + s[i:] if i >= 0 else s.rstrip() + "\n" + footer
        p.write_text(s)
        added.append(str(p.relative_to(root)))
    return added


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--name", help="new repo name (default: the folder name)")
    ap.add_argument("--public", action="store_true", help="make the new repo public (default private)")
    ap.add_argument("--no-footer", action="store_true", help="don't add the Powered by Brett AI footer")
    ap.add_argument("--go", action="store_true", help="actually create the repo and open the PR")
    a = ap.parse_args()

    repo = pathlib.Path(run(["git", "rev-parse", "--show-toplevel"]))
    folder = a.folder.strip("/\\")
    name = a.name or folder
    today = datetime.date.today().isoformat()
    if not (repo / folder).is_dir():
        sys.exit(f"✗ No folder '{folder}' in {repo}")
    if run(["git", "status", "--porcelain"], cwd=repo):
        sys.exit("✗ Uncommitted changes here. Commit or stash them first.")
    if a.go:
        run(["gh", "auth", "status"])
        if subprocess.run(["gh", "api", f"repos/{OWNER}/{name}"], capture_output=True).returncode == 0:
            sys.exit(f"✗ {OWNER}/{name} already exists. Pick another --name.")

    base = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo)
    last = run(["git", "log", "-1", "--format=%h", "--", folder], cwd=repo)
    print(f"→ Splitting {folder}/ with its history (last commit here: {last})")
    split_branch = f"graduate-split/{folder}"
    run(["git", "branch", "-D", split_branch], cwd=repo, check=False)
    run(["git", "subtree", "split", f"--prefix={folder}", "-b", split_branch], cwd=repo)
    n_commits = run(["git", "rev-list", "--count", split_branch], cwd=repo)

    work = pathlib.Path(tempfile.mkdtemp(prefix=f"graduate-{name}-")) / name
    run(["git", "init", "-q", "-b", "main", str(work)])
    run(["git", "pull", "-q", str(repo), split_branch], cwd=work)
    run(["git", "branch", "-D", split_branch], cwd=repo)

    readme_src = (repo / "README.md").read_text()
    sec = readme_section(readme_src, folder)
    title = sec[2].splitlines()[0][2:].strip() if sec else folder
    note = (f"\n> Graduated from [`goofing-around/{folder}`](https://github.com/{OWNER}/goofing-around) "
            f"on {today}. History came along ({n_commits} commits); the last commit there was `{last}`.\n")
    readme_new = (sec[2] if sec else f"# {title}\n")
    first_nl = readme_new.index("\n")
    readme_new = readme_new[:first_nl + 1] + note + readme_new[first_nl + 1:]
    existing = work / "README.md"
    if existing.exists():   # the folder had its own README: keep it, put the moved section after it
        readme_new = existing.read_text().rstrip() + "\n\n---\n\n" + readme_new
    existing.write_text(readme_new)
    if (repo / "CLAUDE.md").exists() and not (work / "CLAUDE.md").exists():
        cl = (repo / "CLAUDE.md").read_text()
        cl = re.sub(r"^# .*\n", f"# {name}: notes for Claude Code\n", cl, count=1)
        cl = re.sub(r"(?m)^Personal side projects.*\n",
                    f"{title}, graduated from goofing-around on {today}. Personal, not Brett AI work.\n", cl)
        cl = re.sub(r"(?ms)^## Graduating a project.*?(?=^## |\Z)", "", cl).rstrip() + "\n"
        (work / "CLAUDE.md").write_text(cl)
    changed, leftovers = rewrite_paths(work, folder)
    footer_src = repo / "tools" / "bai-footer.html"
    footed = [] if a.no_footer else add_footer(work, footer_src.read_text()) if footer_src.exists() else None
    run(["git", "add", "-A"], cwd=work)
    run(["git", "commit", "-q", "-m", f"Graduate from goofing-around/{folder}\n\n"
         f"README section, CLAUDE.md and paths moved over; Powered by Brett AI footer added. Last commit in goofing-around: {last}."], cwd=work)

    print(f"→ New repo built at {work}  ({n_commits} commits + 1 graduation commit)")
    print(f"  README.md: {'section moved' if sec else 'stub (no README section found)'}; paths fixed in: "
          f"{', '.join(changed) or 'none'}")
    if footed is None:
        print("  ! tools/bai-footer.html is missing, so no footer was added")
    elif not a.no_footer:
        print(f"  Footer added to: {', '.join(footed) or 'none (every page already had one)'}")
    if leftovers:
        print(f"  ! Still mentions '{folder}/' (check these by hand after graduating):\n    " +
              leftovers.replace("\n", "\n    "))

    if not a.go:
        print("\nDry run only. Nothing on GitHub or in goofing-around changed. Add --go to do it for real.")
        return

    print(f"→ Creating {OWNER}/{name} ({'public' if a.public else 'private'}) and pushing")
    # REST calls only: they work on a PC and inside Claude Code sessions (which block GraphQL)
    run(["gh", "api", "user/repos", "-f", f"name={name}", "-F", f"private={str(not a.public).lower()}",
         "-f", f"description={title}. Graduated from goofing-around."])
    run(["git", "remote", "add", "origin", f"https://github.com/{OWNER}/{name}.git"], cwd=work)
    run(["git", "push", "-q", "-u", "origin", "main"], cwd=work)

    branch = f"graduate/{folder}"
    run(["git", "switch", "-q", "-c", branch], cwd=repo)
    run(["git", "rm", "-r", "-q", folder], cwd=repo)
    pointer = (f"# {title}\n\nGraduated to [{OWNER}/{name}](https://github.com/{OWNER}/{name}) on {today}. "
               f"Its history went with it; the last commit here was `{last}`.\n")
    rd = readme_src
    if sec:
        rd = rd[:sec[0]] + pointer + ("\n---\n\n" if sec[1] < len(rd) else "") + rd[sec[1]:].lstrip("-\n")
    rd = add_graduated_row(rd, title, name, today)
    (repo / "README.md").write_text(rd)
    run(["git", "add", "-A"], cwd=repo)
    run(["git", "commit", "-q", "-m", f"Graduate {folder} to {OWNER}/{name}"], cwd=repo)
    run(["git", "push", "-q", "-u", "origin", branch], cwd=repo)
    url = run(["gh", "api", f"repos/{OWNER}/goofing-around/pulls", "--jq", ".html_url",
               "-f", f"title=Graduate {title} to its own repo", "-f", f"head={branch}", "-f", f"base={base}",
               "-f", f"body={title} now lives at https://github.com/{OWNER}/{name} with its history.\n\n"
                     f"This PR removes `{folder}/` here and leaves a pointer in README.md. "
                     f"Merge it once the new repo looks right."], cwd=repo)
    run(["git", "switch", "-q", base], cwd=repo)
    print(f"\n✓ Done. New repo: https://github.com/{OWNER}/{name}\n  Cleanup PR here: {url}")
    print("  Next: open a Claude Code session on the new repo, check deploy scripts and tests run from the root.")


def add_graduated_row(rd: str, title: str, name: str, today: str) -> str:
    row = f"| {title} | [{OWNER}/{name}](https://github.com/{OWNER}/{name}) | {today} |\n"
    if "## Graduated projects" not in rd:
        rd = rd.rstrip() + ("\n\n---\n\n## Graduated projects\n\nProjects that started here and moved to "
                            "their own repo.\n\n| Project | Repo | Graduated |\n| --- | --- | --- |\n")
    return rd.rstrip() + "\n" + row


if __name__ == "__main__":
    main()
