"""Publish language percentages only. Authentication stays in GitHub CLI's keyring."""
import argparse
import html
import json
import logging
from pathlib import Path
import re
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
    bg, fg, muted, border = (("#111111", "#e8e8e8", "#ababab", "#363636") if dark
                              else ("#ffffff", "#24292f", "#57606a", "#d8dee4"))
    height = 100 + ((len(rows) + 1) // 2) * 28
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="520" height="{height}" viewBox="0 0 520 {height}" role="img" aria-labelledby="title desc">',
             '<title id="title">Most Used Languages</title>',
             '<desc id="desc">' + html.escape(", ".join(f"{n}: {p:.2f}%" for n, p, _ in rows)) + '</desc>',
             f'<rect x="0.5" y="0.5" width="519" height="{height-1}" rx="8" fill="{bg}" stroke="{border}"/>',
             '<text x="24" y="33" fill="#2f80ed" font-family="Arial,sans-serif" font-size="19" font-weight="700">Most Used Languages</text>',
             '<defs><clipPath id="bar"><rect x="24" y="54" width="472" height="10" rx="5"/></clipPath></defs>',
             '<g clip-path="url(#bar)">']
    x = 24.0
    for name, percentage, color in rows:
        color = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#999999"
        width = percentage * 4.72
        parts.append(f'<rect x="{x:.3f}" y="54" width="{width:.3f}" height="10" fill="{color}"/>')
        x += width
    parts.append('</g>')
    for i, (name, percentage, color) in enumerate(rows):
        x, y = 30 + (i % 2) * 240, 93 + (i // 2) * 28
        color = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#999999"
        parts += [f'<circle cx="{x}" cy="{y-4}" r="5" fill="{color}"/>',
                  f'<text x="{x+13}" y="{y}" fill="{fg}" font-family="Arial,sans-serif" font-size="13">{html.escape(name)} <tspan fill="{muted}">{percentage:.2f}%</tspan></text>']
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
