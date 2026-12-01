#!/usr/bin/env python3
"""Serve `web/` locally alongside `dist/{web-manifest.json,FireRedVita-WebPayload.zip}`.

Keeps generated release payloads inside `dist/` while exposing them at the same
origin (`/web-manifest.json`, `/FireRedVita-WebPayload.zip`) expected by the
static GitHub Pages deployment.
"""

from __future__ import annotations

import argparse
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
MOUNTED_DIST_FILES = frozenset({"web-manifest.json", "FireRedVita-WebPayload.zip"})


class WebBuilderRequestHandler(SimpleHTTPRequestHandler):
    """Static file handler mounting clean release payload artifacts from `dist_dir`."""

    def __init__(self, *args, directory: str, dist_dir: Path, **kwargs) -> None:
        self._dist_dir = dist_dir
        super().__init__(*args, directory=directory, **kwargs)

    def translate_path(self, path: str) -> str:
        clean = unquote(urlsplit(path).path).lstrip("/")
        if clean in MOUNTED_DIST_FILES:
            candidate = self._dist_dir / clean
            if candidate.is_file():
                return str(candidate)
        return super().translate_path(path)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--web-dir", type=Path, default=ROOT / "web", help="Static web root directory")
    ap.add_argument("--dist-dir", type=Path, default=ROOT / "dist", help="Directory holding web-manifest.json and payload zip")
    ap.add_argument("--host", type=str, default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")
    args = ap.parse_args(argv)

    web_dir = args.web_dir.resolve()
    dist_dir = args.dist_dir.resolve()
    if not (web_dir / "index.html").is_file():
        raise SystemExit(f"serve_web: missing {web_dir / 'index.html'}")

    handler = partial(WebBuilderRequestHandler, directory=str(web_dir), dist_dir=dist_dir)
    with HTTPServer((args.host, args.port), handler) as httpd:
        print(f"Serving {web_dir} (dist={dist_dir}) on http://{args.host}:{args.port}/", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
