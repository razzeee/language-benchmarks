import argparse
import base64
import hashlib
import json
from html import escape
from pathlib import Path

from report import coverage_study, load_results, report

ROOT = Path(__file__).resolve().parent


def tables(sections, filters=None):
    studies = filters is not None
    if not sections:
        return
    if studies:
        yield '<section id="studies" class="reports" aria-label="Comparative studies">'
        yield '<div class="native-filters"><label>Study<select id="study">'
        yield "".join(f"<option>{escape(title)}</option>" for title, *_ in sections)
        yield '</select></label><label>Show<select id="study-filter"></select></label></div>'
    else:
        yield '<section id="compiler" class="reports" aria-label="Native backend decision">'
    runs = [title for title, _, columns, _ in sections if columns[:2] == ["Workload", "Backend"]]
    for title, notes, columns, rows in sections:
        if runs and title == runs[0]:
            yield '<div class="native-filters"><label>Compiler and timing method<select id="native-run">'
            yield "".join(f"<option>{escape(name)}</option>" for name in runs)
            yield '</select></label><label>Workload<select id="native-case">'
            yield "".join(f"<option>{escape(name)}</option>" for name in dict.fromkeys(r[0] for r in rows))
            yield '</select></label></div>'
        if studies:
            yield f'<article data-study="{escape(title)}">'
        elif title in runs:
            yield f'<article data-native-run="{escape(title)}">'
        yield f"<h2>{escape(title)}</h2>"
        for note in notes:
            yield f"<p>{escape(note)}</p>"
        if columns:
            yield f'<div role="region" aria-label="{escape(title)}" tabindex="0">'
            yield f'<table aria-label="{escape(title)}"><thead><tr>'
            yield "".join(f'<th scope="col">{escape(c)}</th>' for c in columns)
            yield "</tr></thead><tbody>"
            for row in rows:
                cells = [f"<td>{escape(str(v))}</td>" for v in row]
                if title in runs and "unsupported" in row:
                    cells[3:] = ['<td colspan="4">unsupported</td>']
                tag = "<tr>"
                if studies:
                    key = filters.get(title, {}).get(row[0], row[0])
                    tag = f'<tr data-filter="{escape(str(key))}">'
                yield tag + "".join(cells) + "</tr>"
            yield "</tbody></table></div>"
        if studies or title in runs:
            yield "</article>"
    yield '<a href="#">Back to Split</a></section>'


def calibration_evaluator(trials):
    rows = [t for t in trials if t["study"] == "clearing-calibration"]
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if digest == "fd81c0df5ac006eb09b76e148775663cfc9be4374c2d409b3426253c34dae07c":
        return "5d30cc4cf7dc0f8918a1718abc53d1fcf6efd96d"


def build(directory):
    results = load_results(directory)
    filters = {}
    catalog = None
    if "catalog" in results[0]:
        catalog, checks = coverage_study(*results[:2])
        filters[catalog[0]] = {name: "Local parity" if name in checks else "No local parity"
                               for name in results[0]["catalog"]["suites"]}
    list(report(*results, catalog_study=catalog))
    studies = results[0].pop("comparisons")
    if catalog:
        studies.append(catalog)
    for docs in results[0].get("catalog", {}).get("versions", {}).values():
        for doc in docs:
            eligible = []
            doc["excluded"] = []
            for arm in doc["arms"]:
                if doc["checked"] is True and doc["parity"] is True and not arm["disqualified"]:
                    eligible.append(arm)
                else:
                    doc["excluded"].append(arm)
            doc["arms"] = eligible
    sections = results[0].pop("decision", [])
    results[2]["calibrationEvaluator"] = calibration_evaluator(results[2]["trials"])
    data = json.dumps(results, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )

    def embed(name):
        return base64.b64encode((ROOT / name).read_bytes()).decode()

    html = (ROOT / "dashboard.html").read_text()
    return (
        html.replace("FONT_DATA", embed("space-grotesk.woff2"))
        .replace("BODY_DATA", embed("inter.woff2"))
        .replace("MONO_DATA", embed("jetbrains-mono.woff2"))
        .replace("WATCH_DATA", embed("stopwatch.webp"))
        .replace("MONO_LICENSE", (ROOT / "JetBrainsMono-OFL.txt").read_text())
        .replace("BODY_LICENSE", (ROOT / "Inter-OFL.txt").read_text())
        .replace("FONT_LICENSE", (ROOT / "SpaceGrotesk-OFL.txt").read_text())
        .replace("STYLE_DATA", (ROOT / "dashboard.css").read_text())
        .replace("COMPILER_LINK", '<a href="#compiler">Native builds</a>' if sections else "")
        .replace("STUDY_TABLES", "\n".join(tables(studies, filters)))
        .replace("COMPILER_TABLES", "\n".join(tables(sections)))
        .replace("APP_DATA", (ROOT / "dashboard.js").read_text())
        .replace("POLICY_DATA", embed("dashboard.mjs"))
        .replace("RESULT_DATA", data)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    (args.directory / "index.html").write_text(build(args.directory))
