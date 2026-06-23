from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class CheckResult:
    name: str
    ok: bool
    message: str


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return data


def get_nested(data: dict[str, Any], dotted_path: str) -> Any:
    current: Any = data
    for part in dotted_path.split("."):
        if not isinstance(current, dict) or part not in current:
            raise KeyError(dotted_path)
        current = current[part]
    return current


def resolve_report(run_dir: Path, explicit_report: Path | None) -> Path:
    if explicit_report is not None:
        return explicit_report
    return run_dir / "reports" / "run_report.json"


def resolve_required_file(run_dir: Path, report: dict[str, Any], item: str) -> Path:
    if item == "__output_blend_from_report__":
        output = report.get("output_blend")
        if not output:
            return run_dir / "output_clean.blend"
        candidate = Path(output)
        if candidate.is_absolute():
            return candidate
        direct = Path.cwd() / candidate
        if direct.exists():
            return direct
        return run_dir / candidate
    path = Path(item)
    if path.is_absolute():
        return path
    return run_dir / path


def check_required_files(
    baseline: dict[str, Any],
    report: dict[str, Any],
    run_dir: Path,
) -> list[CheckResult]:
    results: list[CheckResult] = []
    for item in baseline.get("required_files", []):
        path = resolve_required_file(run_dir, report, str(item))
        results.append(
            CheckResult(
                name=f"file:{item}",
                ok=path.exists(),
                message=str(path),
            )
        )
    return results


def check_quality_gate(baseline: dict[str, Any], report: dict[str, Any]) -> list[CheckResult]:
    results: list[CheckResult] = []
    expected_accept = baseline.get("expect_quality_gate_accepted", True)
    accepted = bool(get_nested(report, "quality_gate.accepted"))
    results.append(
        CheckResult(
            name="quality_gate.accepted",
            ok=accepted is bool(expected_accept),
            message=f"actual={accepted} expected={bool(expected_accept)}",
        )
    )
    if baseline.get("fail_on_quality_warnings", True):
        warnings = get_nested(report, "quality_gate.warnings")
        results.append(
            CheckResult(
                name="quality_gate.warnings",
                ok=len(warnings) == 0,
                message=f"warnings={warnings}",
            )
        )
    return results


def check_best_strategy(baseline: dict[str, Any], report: dict[str, Any]) -> list[CheckResult]:
    expected = baseline.get("expected_best_strategy")
    if not expected:
        return []
    actual = report.get("best_strategy")
    return [
        CheckResult(
            name="best_strategy",
            ok=actual == expected,
            message=f"actual={actual} expected={expected}",
        )
    ]


def check_relative_metrics(baseline: dict[str, Any], report: dict[str, Any]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for path, rule in baseline.get("relative_metrics", {}).items():
        expected = float(rule["expected"])
        tolerance = float(rule["max_relative_delta"])
        actual = float(get_nested(report, path))
        denom = max(abs(expected), 1e-12)
        delta = abs(actual - expected) / denom
        results.append(
            CheckResult(
                name=f"relative:{path}",
                ok=delta <= tolerance,
                message=(
                    f"actual={actual:.12g} expected={expected:.12g} "
                    f"rel_delta={delta:.6g} tolerance={tolerance:.6g}"
                ),
            )
        )
    return results


def check_absolute_metrics(baseline: dict[str, Any], report: dict[str, Any]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for path, rule in baseline.get("absolute_metrics", {}).items():
        expected = float(rule["expected"])
        tolerance = float(rule["max_absolute_delta"])
        actual = float(get_nested(report, path))
        delta = abs(actual - expected)
        results.append(
            CheckResult(
                name=f"absolute:{path}",
                ok=delta <= tolerance,
                message=(
                    f"actual={actual:.12g} expected={expected:.12g} "
                    f"abs_delta={delta:.6g} tolerance={tolerance:.6g}"
                ),
            )
        )
    return results


def check_minimum_metrics(baseline: dict[str, Any], report: dict[str, Any]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for path, minimum in baseline.get("minimum_metrics", {}).items():
        actual = float(get_nested(report, path))
        threshold = float(minimum)
        results.append(
            CheckResult(
                name=f"minimum:{path}",
                ok=actual >= threshold,
                message=f"actual={actual:.12g} minimum={threshold:.12g}",
            )
        )
    return results


def check_maximum_metrics(baseline: dict[str, Any], report: dict[str, Any]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for path, maximum in baseline.get("maximum_metrics", {}).items():
        actual = float(get_nested(report, path))
        threshold = float(maximum)
        results.append(
            CheckResult(
                name=f"maximum:{path}",
                ok=actual <= threshold,
                message=f"actual={actual:.12g} maximum={threshold:.12g}",
            )
        )
    return results


def run_checks(
    baseline: dict[str, Any],
    report: dict[str, Any],
    run_dir: Path,
) -> list[CheckResult]:
    checks: list[CheckResult] = []
    checks.extend(check_required_files(baseline, report, run_dir))
    checks.extend(check_quality_gate(baseline, report))
    checks.extend(check_best_strategy(baseline, report))
    checks.extend(check_relative_metrics(baseline, report))
    checks.extend(check_absolute_metrics(baseline, report))
    checks.extend(check_minimum_metrics(baseline, report))
    checks.extend(check_maximum_metrics(baseline, report))
    return checks


def write_summary(path: Path, checks: list[CheckResult]) -> None:
    payload = {
        "passed": all(item.ok for item in checks),
        "checks": [
            {"name": item.name, "ok": item.ok, "message": item.message}
            for item in checks
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare a cleaner run against a JSON baseline.")
    parser.add_argument("--baseline", required=True, help="Baseline JSON file")
    parser.add_argument("--run", required=True, help="Run directory")
    parser.add_argument("--report", default=None, help="Optional explicit run_report.json")
    parser.add_argument("--write-summary", default=None, help="Optional JSON comparison summary path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    baseline_path = Path(args.baseline)
    run_dir = Path(args.run)
    report_path = resolve_report(run_dir, Path(args.report) if args.report else None)

    baseline = load_json(baseline_path)
    report = load_json(report_path)
    checks = run_checks(baseline, report, run_dir)

    for item in checks:
        prefix = "PASS" if item.ok else "FAIL"
        print(f"[{prefix}] {item.name}: {item.message}")

    if args.write_summary:
        write_summary(Path(args.write_summary), checks)

    passed = all(item.ok for item in checks)
    print("")
    print(f"Result: {'PASS' if passed else 'FAIL'} ({sum(item.ok for item in checks)}/{len(checks)} checks)")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
