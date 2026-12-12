#!/usr/bin/env python3
"""
SKILLS command checker.

Reads the skills list (const D=[...]) out of the site's HTML, clones each
repository (shallow), finds every SKILL.md, and checks that the skill named
in each `npx skills add <repo> --skill <name>` command really exists
(by the `name:` in its frontmatter, or by its folder name).

Usage:
    python3 verify_skills.py SKILLS_free_for_any_one.html
Output:
    skills_status.json  -> {"repo:skill": "ok" | "missing" | "unverified"}
    skills_report.txt   -> readable summary
Re-running is safe: already-cloned repos in ./_repos are reused, so a run
that hits the time limit can simply be run again to continue.
"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HTML = sys.argv[1] if len(sys.argv) > 1 else "SKILLS_free_for_any_one.html"
CACHE = "_repos"
BUDGET = float(os.environ.get("BUDGET", "240"))  # seconds per run
T0 = time.time()

html = open(HTML, encoding="utf-8").read()
start = html.index("const D=") + 8
D, _ = json.JSONDecoder().raw_decode(html[start:])


def clone(repo):
    dest = os.path.join(CACHE, repo.replace("/", "__"))
    if os.path.isdir(dest):
        return repo, True
    left = BUDGET - (time.time() - T0)
    if left < 15:
        return repo, False
    os.makedirs(CACHE, exist_ok=True)
    try:
        r = subprocess.run(
            ["git", "clone", "--depth", "1", "-q",
             f"https://github.com/{repo}.git", dest],
            capture_output=True, timeout=min(left, 180),
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        return repo, r.returncode == 0
    except Exception:
        subprocess.run(["rm", "-rf", dest])
        return repo, False


def names_in(repo):
    dest = os.path.join(CACHE, repo.replace("/", "__"))
    found = set()
    for root, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if d != ".git"]
        if "SKILL.md" in files:
            found.add(os.path.basename(root))
            try:
                head = open(os.path.join(root, "SKILL.md"),
                            encoding="utf-8", errors="ignore").read(2000)
                m = re.search(r"^name:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", head, re.M)
                if m:
                    found.add(m.group(1).strip())
            except OSError:
                pass
    return found


repos = sorted({x[2] for x in D})
with ThreadPoolExecutor(8) as ex:
    cloned = dict(ex.map(clone, repos))

names = {r: names_in(r) for r, ok in cloned.items() if ok}
status = {}
for x in D:
    key = f"{x[2]}:{x[3]}"
    if not cloned.get(x[2]):
        status[key] = "unverified"
    elif not x[3]:
        status[key] = "ok"  # repo-level command
    else:
        status[key] = "ok" if x[3] in names[x[2]] else "missing"

json.dump(status, open("skills_status.json", "w"), indent=0)
counts = {s: list(status.values()).count(s) for s in ("ok", "missing", "unverified")}
lines = [f"{counts}", f"repos cloned: {sum(cloned.values())}/{len(repos)}", ""]
lines += [f"NOT CLONED: {r}" for r, ok in cloned.items() if not ok]
lines += [""] + [f"MISSING: {k}" for k, s in status.items() if s == "missing"]
open("skills_report.txt", "w", encoding="utf-8").write("\n".join(lines))
print("\n".join(lines[:3]))
