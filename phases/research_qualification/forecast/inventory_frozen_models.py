"""Check recorded research artifact digests without copying private files."""

import argparse
import hashlib
import json
from pathlib import Path


def check(root: Path) -> dict[str, object]:
    runs = ("pooled", "external-azt1d", "external-ohio", "external-physiocgm")
    models = []
    reports = []
    families = (
        "three-dataset-v1",
        "history-v3",
        "history-v4",
        "history-v4-dense",
        "analogues-v5",
        "analogues-v5-neural",
        "uncertainty-v2",
    )
    for family in families:
        for run in runs:
            directory = root / family / run
            raw = (directory / "report.json").read_bytes()
            report = json.loads(raw)
            settings = {
                "report": str((directory / "report.json").relative_to(root).as_posix()),
                "report_sha256": hashlib.sha256(raw).hexdigest(),
                "feature_version": report.get("feature_version"),
                "feature_count": len(report.get("feature_names", [])) or None,
                "context_policy": report.get("context_policy"),
                "selected_profiles": report.get(
                    "selected_by_horizon", report.get("selected_on_validation")
                ),
                "split_counts": report.get("role_counts", report.get("partitions")),
            }
            reports.append(settings)
            pairs = {
                directory / filename: sha
                for filename, sha in report.get("artifact_sha256", {}).items()
            }
            for component, sha in report.get("model_sha256", {}).items():
                if component in {"v4", "v4-cgm"}:
                    detailed = "long-context-huber.json" if component == "v4" else "long-cgm.json"
                    path = root / "history-v4" / run / detailed
                elif component == "neural":
                    path = directory / "neural.npz"
                else:
                    path = directory / (component + ".json")
                pairs[path] = sha
            if "scale_model_sha256" in report:
                pairs[directory / "residual-scale.json"] = report["scale_model_sha256"]
                pairs[root / "three-dataset-v1" / run / "xgb-context.json"] = report[
                    "point_model_sha256"
                ]
            if "frozen_model_sha256" in report:
                pairs[root / "three-dataset-v1" / run / "xgb-context.json"] = report[
                    "frozen_model_sha256"
                ]
            for path, sha in pairs.items():
                relative = path.relative_to(root)
                status = "missing"
                if path.is_file():
                    actual = hashlib.sha256(path.read_bytes()).hexdigest()
                    status = "verified" if actual == sha else "mismatch"
                models.append(
                    {
                        "path_in_local_results": relative.as_posix(),
                        "expected_sha256": sha,
                        "status": status,
                        "referenced_by": settings["report"],
                        "model_format": path.suffix.lstrip("."),
                    }
                )
    return {
        "reports": reports,
        "components": models,
        "verified_reference_count": sum(model["status"] == "verified" for model in models),
        "unique_files_verified": len(
            {model["path_in_local_results"] for model in models if model["status"] == "verified"}
        ),
        "unverified_reference_count": sum(model["status"] != "verified" for model in models),
        "distribution": "Hashes and aggregate evidence only. Research weights remain local.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = check(args.results)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{result['unique_files_verified']} unique files verified.")
    if result["unverified_reference_count"]:
        print(f"{result['unverified_reference_count']} references need investigation.")
        raise SystemExit(1)
