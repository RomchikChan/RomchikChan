"""Publish language percentages only. Authentication stays in GitHub CLI's keyring."""
import argparse
import html
import json
import logging
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OWNER = "RomchikChan"
ASSETS = ["assets/languages-light.svg", "assets/languages-dark.svg"]
GH = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"


def run(args):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        # Never copy API payloads or potentially private diagnostics into logs.
        raise RuntimeError(f"Command failed: {Path(args[0]).stem}")
    return result.stdout.strip()


def languages():
    if run([GH, "api", "user", "--jq", ".login"]).lower() != OWNER.lower():
        raise RuntimeError("GitHub account does not match profile owner")
    query = """query($login:String!,$cursor:String){user(login:$login){repositories(
      first:100,after:$cursor,ownerAffiliations:OWNER,isFork:false){nodes{name
      languages(first:100){edges{size node{name color}}}}
      pageInfo{hasNextPage endCursor}}}}"""
    totals, colors, cursor = {}, {}, None
    while True:
        args = [GH, "api", "graphql", "-f", f"query={query}", "-f", f"login={OWNER}"]
        if cursor:
            args += ["-f", f"cursor={cursor}"]
        payload = json.loads(run(args))
        if payload.get("errors"):
            raise RuntimeError("GitHub language query failed")
        page = payload["data"]["user"]["repositories"]
        for repo in page["nodes"]:
            if repo["name"].lower() == OWNER.lower():
                continue  # Exclude this generated profile and its updater.
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                totals[name] = totals.get(name, 0) + edge["size"]
                colors[name] = edge["node"]["color"] or "#999999"
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    total = sum(totals.values())
    if not total:
        raise RuntimeError("No language data available")
    return [(name, size / total * 100, colors[name])
            for name, size in sorted(totals.items(), key=lambda item: (-item[1], item[0]))]


def svg(rows, dark):
    bg, fg, muted, accent = (("#0d1117", "#c9d1d9", "#6e7681", "#7ee787") if dark
                              else ("#ffffff", "#24292f", "#6e7781", "#116329"))
    inner_width = 58
    name_width = min(18, max(12, max((len(name) for name, _, _ in rows), default=12)))
    bar_width = inner_width - name_width - 13

    def framed(text=""):
        return "|" + text[:inner_width].ljust(inner_width) + "|"

    border = "+" + "-" * inner_width + "+"
    lines = [(border, muted), (framed(" MOST USED LANGUAGES"), accent),
             (framed(" PUBLIC + PRIVATE PROJECTS"), muted), (framed(), muted)]
    for name, percentage, _ in rows:
        label = name if len(name) <= name_width else name[:name_width - 1] + "~"
        filled = min(bar_width, max(1 if percentage > 0 else 0, round(percentage * bar_width / 100)))
        bar = "#" * filled + "." * (bar_width - filled)
        lines.append((framed(f" {label:<{name_width}} [{bar}] {percentage:6.2f}% "), fg))
    lines.extend([(framed(), muted), (border, muted)])
    height = 40 + (len(lines) - 1) * 22
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="520" height="{height}" viewBox="0 0 520 {height}" role="img" aria-labelledby="title desc">',
             '<title id="title">Most Used Languages</title>',
             '<desc id="desc">' + html.escape(", ".join(f"{n}: {p:.2f}%" for n, p, _ in rows)) + '</desc>',
             f'<rect width="520" height="{height}" fill="{bg}"/>',
             '<g font-family="Courier New,Courier,monospace" font-size="13">']
    for index, (line, color) in enumerate(lines):
        parts.append(f'<g fill="{color}" aria-hidden="true">')
        for column, character in enumerate(line):
            if character != " ":
                parts.append(f'<text x="{26 + column * 7.8:.1f}" y="{27 + index * 22}">{html.escape(character)}</text>')
        parts.append('</g>')
    parts.append('</g>')
    return "\n".join(parts + ['</svg>', ''])


def main(push):
    if push:
        if run(["git", "status", "--porcelain"]):
            raise RuntimeError("Working tree has local changes; automatic update skipped")
        run(["git", "fetch", "origin", "main"])
        run(["git", "merge", "--ff-only", "origin/main"])
    rows = languages()
    (ROOT / "assets").mkdir(exist_ok=True)
    for path, dark in zip(ASSETS, [False, True]):
        (ROOT / path).write_text(svg(rows, dark), encoding="utf-8")
    if push and run(["git", "status", "--porcelain", "--", *ASSETS]):
        run(["git", "add", "--", *ASSETS])
        run(["git", "commit", "-m", "Update language percentages", "--", *ASSETS])
    if push:
        # Also retries a previous successful commit whose push was interrupted.
        run(["git", "push", "origin", "main"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    (ROOT / ".automation").mkdir(exist_ok=True)
    logging.basicConfig(filename=ROOT / ".automation" / "last-run.log",
                        level=logging.INFO, format="%(asctime)s %(message)s", filemode="w")
    try:
        main(args.push)
        logging.info("Language card updated successfully")
    except Exception as exc:
        logging.error("%s", exc if isinstance(exc, RuntimeError) else type(exc).__name__)
        raise SystemExit(1)
