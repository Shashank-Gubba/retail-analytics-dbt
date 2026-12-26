"""Orchestrate CSV ingestion, freshness, critical quality gate, marts, and audits."""
from argparse import ArgumentParser
from datetime import date, datetime, timezone
from pathlib import Path
from collections import Counter
import json
import os
import shutil
import subprocess
import sys

from generate_data import generate, write_csvs
from load_data import load

ROOT = Path(__file__).resolve().parents[1]

def run(args):
    os.chdir(ROOT)
    directory = args.report_dir or ROOT / "reports" / ("run-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    summary = {"orders_requested": args.orders, "dirty": args.dirty, "seed": args.seed, "as_of": args.as_of.isoformat(), "phases": [], "marts_built": False}
    target = ROOT / "target"

    def report():
        (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    def dbt_phase(name, *command):
        artifacts = ("run_results.json", "sources.json", "manifest.json", "catalog.json")
        for artifact in artifacts:
            (target / artifact).unlink(missing_ok=True)
        dbt = shutil.which("dbt")
        if not dbt:
            raise RuntimeError("dbt not installed; install requirements.txt first")
        env = {**os.environ, "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
        log = directory / f"{name}.log"
        print(f"\n=== {name} ===", flush=True)
        with log.open("w", encoding="utf-8") as f:
            process = subprocess.Popen([dbt, "--no-use-colors", *command, "--profiles-dir", str(ROOT)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
            assert process.stdout is not None
            for line in process.stdout:
                f.write(line)
                print(line, end="", flush=True)
            code = process.wait()
        phase = {"phase": name, "exit_code": code}
        for artifact in artifacts:
            source = target / artifact
            if source.exists():
                shutil.copy2(source, directory / f"{name}-{artifact}")
                if artifact in ("sources.json", "run_results.json"):
                    rows = json.loads(source.read_text())["results"]
                    phase["counts"] = dict(Counter(row["status"] for row in rows))
                    phase["nonpassing"] = [
                        {key: row.get(key) for key in ("unique_id", "status", "failures", "message")}
                        for row in rows if row["status"] not in ("pass", "success")
                    ]
        summary["phases"].append(phase)
        report()
        return code

    try:
        tables = generate(args.orders, args.seed, args.as_of, args.dirty)
        summary["generated_rows"] = write_csvs(tables, ROOT / "data")
        summary["loaded_rows"] = load(ROOT / "data")
        report()
        phases = [
            ("freshness", ("source", "freshness")),
            ("prepare", ("run", "--select", "path:models/staging", "path:models/intermediate")),
            ("quality_gate", ("test", "--select", "tag:gate")),
            ("marts", ("run", "--select", "path:models/marts")),
            ("mart_checks", ("test", "--select", "tag:mart_checks")),
        ]
        for name, command in phases:
            code = dbt_phase(name, *command)
            if code:
                summary["outcome"] = "blocked" if name in ("freshness", "prepare", "quality_gate") else "failed_after_gate"
                summary["failed_phase"] = name
                report()
                print(f"Pipeline stopped at {name}. See {directory}.", flush=True)
                return code
            if name == "marts":
                summary["marts_built"] = True
                report()
        if args.docs:
            code = dbt_phase("docs", "docs", "generate")
            if code:
                summary["outcome"] = "docs_failed"
                report()
                return code
        summary["outcome"] = "passed"
        report()
        print(f"Pipeline passed. See {directory}.", flush=True)
        return 0
    except Exception as exc:
        summary["outcome"] = "error"
        summary["error"] = str(exc)
        report()
        raise

def main():
    parser = ArgumentParser()
    parser.add_argument("--orders", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--dirty", action="store_true")
    parser.add_argument("--docs", action="store_true")
    parser.add_argument("--report-dir", type=Path)
    sys.exit(run(parser.parse_args()))

if __name__ == "__main__":
    main()
