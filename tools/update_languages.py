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


def mathematical_monospace(character):
    if "A" <= character <= "Z":
        return chr(0x1D670 + ord(character) - ord("A"))
    if "a" <= character <= "z":
        return chr(0x1D68A + ord(character) - ord("a"))
    if "0" <= character <= "9":
        return chr(0x1D7F6 + ord(character) - ord("0"))
    return character


def svg(rows, dark):
    # Preserve the approved label spacing for subsequent automatic refreshes.
    rows = [(name if index == 0 or name.startswith(" ") else " " + name, percentage, color)
            for index, (name, percentage, color) in enumerate(rows)]
    bg, fg, muted, accent = (("#0d1117", "#c9d1d9", "#6e7681", "#7ee787") if dark
                            else ("#ffffff", "#24292f", "#6e7781", "#116329"))
    inner_width = 50
    cell_width = 12.5
    width = int(40 + (inner_width + 2) * cell_width)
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
    height = 48 + (len(lines) - 1) * 26
    pattern_id = "unfilled-dark" if dark else "unfilled-light"
    filled_color = "#e6edf3" if dark else "#24292f"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
             '<title id="title">Most Used Languages</title>',
             '<desc id="desc">' + html.escape(", ".join(f"{name}: {percentage:.2f}%" for name, percentage, _ in rows)) + '</desc>',
             f'<rect width="{width}" height="{height}" fill="{bg}"/>',
             f'<defs><pattern id="{pattern_id}" width="2" height="2" patternUnits="userSpaceOnUse"><path d="M0 0h1v1H0z M1 1h1v1H1z" fill="{muted}" opacity="0.65"/></pattern></defs>',
             '<style>.math{font-family:"Cambria Math","STIX Two Math","Noto Sans Math","Segoe UI Symbol",monospace}</style>',
             '<g font-family="Courier New,Courier,monospace" font-size="16" text-anchor="middle">']
    for index, (line, color) in enumerate(lines):
        parts.append(f'<g fill="{color}" aria-hidden="true">')
        is_bar_row = 4 <= index < 4 + len(rows)
        bar_start = name_width + 4
        bar_end = bar_start + bar_width
        if is_bar_row:
            left = 20 + bar_start * cell_width
            top = 31 + index * 26 - 12
            filled_cells = line[bar_start:bar_end].count("#")
            parts.append(f'<rect x="{left:.2f}" y="{top}" width="{bar_width * cell_width:.2f}" height="12" fill="url(#{pattern_id})"/>')
            parts.append(f'<rect x="{left:.2f}" y="{top}" width="{filled_cells * cell_width:.2f}" height="12" fill="{filled_color}"/>')
        for column, character in enumerate(line):
            if index in (0, len(lines) - 1) or character == "|":
                continue
            if is_bar_row and bar_start <= column < bar_end:
                continue
            if character != " ":
                converted = mathematical_monospace(character)
                font_class = ' class="math"' if converted != character else ""
                parts.append(f'<text x="{20 + (column + 0.5) * cell_width:.2f}" y="{31 + index * 26}"{font_class}>{html.escape(converted)}</text>')
        parts.append('</g>')
    return "\n".join(parts + ['</g>', '</svg>', ''])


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
