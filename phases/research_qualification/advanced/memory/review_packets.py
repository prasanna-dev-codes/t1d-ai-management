"""Prepare separate reviewer packets or aggregate independently submitted judgments."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from review import compare, prepare
from t1d_memory.episodes import canonical_hash

FROZEN_CARDS = "16d38ccfd95f5a591e3a0dcd99402c5430465fa7687a3ac820f4aa6980319595"
FIELDS = {
    "pair_id",
    "query_id",
    "query",
    "historical",
    "historical_glucose_mg_dl",
    "overlapping_meal",
}


def prepare_packets(destination):
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        path = Path(directory)
        prepare(path)
        material = path / "reviewers"
        cards = json.loads((material / "cards.json").read_bytes())
        if canonical_hash(cards["pairs"]) != FROZEN_CARDS or cards["corpus_digest"] != FROZEN_CARDS:
            raise ValueError("Frozen blinded corpus changed")
        if len(cards["pairs"]) != 28 or any(set(p) != FIELDS for p in cards["pairs"]):
            raise ValueError("Unexpected card fields or count")
        orders = []
        for slot in (1, 2):
            sheet = material / f"reviewer-{slot}.json"
            rows = json.loads(sheet.read_bytes())["judgments"]
            ids = [row["pair_id"] for row in rows]
            if sorted(ids) != sorted(p["pair_id"] for p in cards["pairs"]) or any(
                any(row[field] is not None for field in ("food", "nutrition", "context", "overall"))
                or row["rationale"]
                for row in rows
            ):
                raise ValueError("Unexpected template contents")
            orders.append(ids)
        if orders[0] == orders[1]:
            raise ValueError("Independent response order expected")
        results = []
        for slot in (1, 2):
            out = destination / f"Phase05-Blinded-Reviewer-{slot}.zip"
            with ZipFile(out, "x") as z:
                for filename in (
                    "cards.json",
                    "instructions.md",
                    "response-schema.json",
                    "responses.json",
                ):
                    source = material / (
                        f"reviewer-{slot}.json" if filename == "responses.json" else filename
                    )
                    member = ZipInfo(filename, (2026, 1, 1, 0, 0, 0))
                    member.compress_type = ZIP_DEFLATED
                    # Keep packet bytes identical across platforms.
                    z.writestr(member, source.read_bytes().replace(b"\r\n", b"\n"))
            results.append(
                {"file": out.name, "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
            )
    return results


def kappa(counts):
    total = sum(counts.values())
    if total <= 0:
        raise ValueError("Pairs required")
    pairs = {tuple(key.split("/")): n for key, n in counts.items()}
    labels = {"relevant", "unrelated", "insufficient"}
    if any(
        a not in labels or b not in labels or type(n) is not int or n < 0
        for (a, b), n in pairs.items()
    ):
        raise ValueError("Invalid agreement table")
    expected = sum(
        sum(n for (a, _), n in pairs.items() if a == label)
        * sum(n for (_, b), n in pairs.items() if b == label)
        for label in labels
    )
    denom = total * total - expected
    observed = sum(n for (a, b), n in pairs.items() if a == b)
    return (observed * total - expected) / denom if denom else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("prepare").add_argument("directory", type=Path)
    review = modes.add_parser("compare")
    for name in ["first", "second", "output"]:
        review.add_argument(name, type=Path)
    review.add_argument("--adjudication", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        print(json.dumps(prepare_packets(args.directory), indent=2))
    else:
        result = compare(args.first, args.second, args.adjudication)
        for item in result["agreement"].values():
            item["cohens_kappa"] = kappa(item["counts"])
        with args.output.open("x", encoding="utf8") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")


if __name__ == "__main__":
    main()
