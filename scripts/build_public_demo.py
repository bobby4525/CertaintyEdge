"""Build the read-only public research studio from the checked-in backtests.

No raw transactions, credentials, model binaries, or runtime API are deployed.
Every scenario is recomputed with the Python reference simulator before export.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
from retailiq.research import RATIOS, CAPACITIES, FEES, aggregate, scenario_key, simulate_research


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected research studio markup: {old}")
    return text.replace(old, new)


def build(output: Path):
    results = ROOT / "results"
    report = read_json(results / "research_report.json")
    warehouse = read_json(results / "warehouse_report.json")
    products = read_json(results / "research_products.json")
    scenarios = read_json(results / "research_scenarios.json")
    predictions = pd.read_csv(results / "backtest_predictions.csv", dtype={"product_code": str}, float_precision="round_trip")
    expected_keys = {scenario_key(r, c, f) for r, c, f in itertools.product(RATIOS, CAPACITIES, FEES)}
    if set(scenarios) != expected_keys:
        raise ValueError("Scenario grid mismatch")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}; remove the generated output first.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="certaintyedge-", dir=output.parent) as tmp:
        site = Path(tmp) / "site"
        site.mkdir()
        data = site / "data"
        static = site / "static"
        static.mkdir()
        write_json(data / "research.json", {"research": report, "warehouse": warehouse, "products": products})
        write_json(data / "scenarios.json", scenarios)
        fold_summaries = {key: [] for key in scenarios}
        count = 0
        forecast_cols = ["origin", "target_end", "actual", "q50", "lower", "upper"]
        for fold in report["folds"]:
            fid = fold["id"]
            if fid not in ("spring", "summer", "autumn"):
                raise ValueError("Unexpected fold")
            frame = predictions[predictions.fold == fid].sort_values(["origin", "product_code"])
            files = {}
            for code, rows in frame.groupby("product_code", sort=False):
                if not re.fullmatch(r"[A-Za-z0-9_-]+", code):
                    raise ValueError("Unsafe product code")
                forecasts = rows[forecast_cols].to_dict(orient="records")
                if len(forecasts) != 8:
                    raise ValueError("Incomplete SKU-week series")
                files[code] = {"product_code": code, "fold": fid, "forecasts": forecasts, "scenarios": {}}
            metadata_codes = {p["product_code"] for p in products if p["fold"] == fid}
            if set(files) != metadata_codes or len(files) != 500:
                raise ValueError("Product metadata mismatch")
            for ratio, cap, fee in itertools.product(RATIOS, CAPACITIES, FEES):
                key = scenario_key(ratio, cap, fee)
                computed = simulate_research(frame, fold["gates"][str(ratio)], ratio, cap, fee, trace=True)
                if computed["policies"] != scenarios[key]["folds"][fid]:
                    raise ValueError(f"Stored scenario differs from simulation: {fid}/{key}")
                fold_summaries[key].append(computed["policies"])
                trace = {(t["policy"], t["product_code"], t["origin"]): t for t in computed["trace"]
                         if t["policy"] in ("ml", "adaptive")}
                if len(trace) != 2 * len(frame):
                    raise ValueError("Incomplete scenario trace")
                for code, product in files.items():
                    packed = []
                    for row in product["forecasts"]:
                        m = trace["ml", code, row["origin"]]
                        a = trace["adaptive", code, row["origin"]]
                        packed.append([m["target"], a["target"], a["switched"], a["calibration_advantage"]])
                    product["scenarios"][key] = packed
            for code, product in files.items():
                write_json(data / "products" / fid / f"{code}.json", product)
            count += len(files)
            print(f"Verified {fid}: {len(files)} SKUs × {len(scenarios)} scenarios", flush=True)
        for key, summaries in fold_summaries.items():
            if aggregate(summaries) != scenarios[key]["aggregate"]:
                raise ValueError(f"Aggregate mismatch: {key}")
        if count != len(products):
            raise ValueError("Exported product count mismatch")

        src = ROOT / "retailiq" / "static"
        for name in ("lab.css", "lab-helpers.mjs", "public-api.mjs"):
            shutil.copyfile(src / name, static / name)
        js = replace_once((src / "lab.js").read_text(encoding="utf-8"), "esc,api,params", "esc,params")
        (static / "lab.js").write_text('import {api} from "./public-api.mjs";\n' + js, encoding="utf-8")
        html = (src / "lab.html").read_text(encoding="utf-8")
        for old, new in [
            ('href="/static/lab.css"', 'href="./static/lab.css"'),
            ('src="/static/lab.js"', 'src="./static/lab.js"'),
            ('href="/lab"', 'href="./"'),
            ('<a href="/">V1 transaction dashboard ↗</a><a href="/docs">REST API ↗</a>',
             '<a href="https://github.com/bobby4525/CertaintyEdge">Source code ↗</a><a href="https://github.com/bobby4525/CertaintyEdge#quick-start-verified-python-path">Run the full API locally ↗</a>'),
            ('Evidence, uncertainty, and replenishment trade-offs across three historical windows.',
             'Explore real historical evaluation results across three test windows. No installation required.'),
            ('CertaintyEdge v2.0 · Historical research laboratory · Read-only',
             'CertaintyEdge v2.0 · Public demo · Precomputed historical scenarios · Read-only'),
        ]:
            html = replace_once(html, old, new)
        (site / "index.html").write_text(html, encoding="utf-8")
        (site / ".nojekyll").touch()
        size = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
        site.rename(output)
        print(f"Published export: {count} fold-SKU files, {len(scenarios)} scenarios, {size:,} bytes.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "public-demo")
    args = parser.parse_args()
    build(args.output.resolve())
