import argparse
import base64
import json
from pathlib import Path

from report import load_results, report

ROOT = Path(__file__).resolve().parent


def build(directory):
    results = load_results(directory)
    list(report(*results))
    data = json.dumps(results, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )

    def embed(name):
        return base64.b64encode((ROOT / name).read_bytes()).decode()

    html = (ROOT / "dashboard.html").read_text()
    return (
        html.replace("FONT_DATA", embed("barlow-condensed.woff2"))
        .replace("MONO_DATA", embed("plex-mono.woff2"))
        .replace("WATCH_DATA", embed("stopwatch.webp"))
        .replace("MONO_LICENSE", (ROOT / "Plex-OFL.txt").read_text())
        .replace("FONT_LICENSE", (ROOT / "Barlow-OFL.txt").read_text())
        .replace("STYLE_DATA", (ROOT / "dashboard.css").read_text())
        .replace("APP_DATA", (ROOT / "dashboard.js").read_text())
        .replace("POLICY_DATA", embed("dashboard.mjs"))
        .replace("RESULT_DATA", data)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    (args.directory / "index.html").write_text(build(args.directory))
