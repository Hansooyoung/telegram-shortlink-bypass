"""Command-line interface for BypassLinkShort."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .models import BypassResult
from .pipeline import resolve_url


def _print_result(console: Console, result: BypassResult) -> None:
    color = {
        "resolved": "green",
        "captcha_required": "yellow",
        "partial": "cyan",
        "unsupported": "magenta",
        "error": "red",
    }.get(result.status, "white")

    lines = [f"[bold {color}]Status:[/] {result.status} ({result.elapsed_ms} ms) — {result.message}"]
    if result.final_url:
        lines.append(f"[bold]Resolved URL:[/] {result.final_url}")
    if result.direct_download_url:
        lines.append(f"[bold green]Direct Download:[/] {result.direct_download_url}")
    if result.hoster:
        meta = result.hoster
        info = f"{meta.hoster}"
        if meta.filename:
            info += f" | {meta.filename}"
        if meta.size:
            info += f" ({meta.size})"
        lines.append(f"[bold]File Info:[/] {info}")
    if result.blockers:
        lines.append(f"[yellow]Blockers:[/] {', '.join(result.blockers)}")

    console.print(Panel("\n".join(lines), title="BypassLinkShort", border_style=color))

    if result.hops:
        table = Table(show_header=True, header_style="bold dim")
        table.add_column("#", width=3)
        table.add_column("Handler", width=18)
        table.add_column("Status", width=16)
        table.add_column("Detail / Next URL")
        for h in result.hops:
            target = h.next_url or h.detail or ""
            table.add_row(str(h.step), h.handler, h.status, target)
        console.print(table)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bypasslink", description="Bypass shortlink ad-walls & extract direct file links.")
    parser.add_argument("urls", nargs="*", help="One or more URLs to resolve")
    parser.add_argument("--batch", type=Path, help="Text file with one URL per line")
    parser.add_argument("--no-hoster", action="store_true", help="Stop at landing page without extracting direct file hoster URL")
    parser.add_argument("--browser", action="store_true", help="Fallback to Brave CDP (:9222) when HTTP lane hits JS/CAPTCHA")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output")
    args = parser.parse_args(argv)

    targets = list(args.urls)
    if args.batch:
        if not args.batch.is_file():
            print(f"Batch file not found: {args.batch}", file=sys.stderr)
            return 2
        targets.extend(line.strip() for line in args.batch.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#"))

    if not targets:
        parser.print_help()
        return 1

    console = Console()
    results = [
        resolve_url(u, resolve_hoster=not args.no_hoster, use_browser=args.browser)
        for u in targets
    ]

    if args.json:
        payload = results[0].to_dict() if len(results) == 1 else [r.to_dict() for r in results]
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for res in results:
            _print_result(console, res)

    return 0 if all(r.status == "resolved" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
