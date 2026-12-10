"""Export and independently verify the entire disposable database before teardown."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

from .conftest import Case

# These include payloads in the digest, without printing or returning their contents.
TABLES = (
    "alembic_version",
    "research_studies",
    "patients",
    "consent_records",
    "access_grants",
    "data_sources",
    "event_revisions",
    "outbox_events",
    "ingestion_batches",
    "cgm_readings",
    "insulin_events",
    "activity_events",
    "meals",
    "meal_components",
    "nutrition_records",
    "food_references",
    "patient_extensions",
    "memory_episodes",
    "memory_index_state",
    "memory_retrieval_snapshots",
    "forecast_manifests",
    "synthetic_forecast_receipts",
    "personalization_journal",
    "audit_events",
)


def verify_fingerprints(expected: dict[str, str], restored: dict[str, str]) -> None:
    if set(expected) != set(TABLES) or expected != restored:
        raise ValueError("Terminal snapshot is missing or differs from the captured inventory")


def snapshot_and_verify(
    case: Case, out: Path, denial_correlations: tuple[str, ...]
) -> dict[str, object]:
    container = os.environ["T1D_TEST_POSTGRES_CONTAINER"]
    name = case.admin.url.database or ""
    if not re.fullmatch(r"t1d-p2-tests-[a-f0-9]{12}", container) or not re.fullmatch(
        r"t1d_test_[a-f0-9]{32}", name
    ):
        raise ValueError("Recovery requires the dedicated disposable runner database")
    out.mkdir(mode=0o700)
    restored = "t1d_restore_" + uuid4().hex
    docker = ["docker", "exec", "-i", container]

    def sql(database: str, statement: str) -> str:
        return subprocess.check_output(
            [
                *docker,
                "psql",
                "-X",
                "-U",
                "postgres",
                "-d",
                database,
                "-At",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                statement,
            ],
            text=True,
            timeout=30,
        ).strip()

    def fingerprints(database: str) -> dict[str, str]:
        parts = [
            f"SELECT '{table}' AS name, count(*)::text || ':' || encode(sha256(convert_to("
            f"coalesce(string_agg(to_jsonb(r)::text, E'\\n' ORDER BY to_jsonb(r)::text),''),"
            f"'UTF8')), 'hex') AS proof FROM {table} r"
            for table in TABLES
        ]
        statement = "SELECT json_object_agg(name,proof) FROM (" + " UNION ALL ".join(parts) + ") p"
        result: dict[str, str] = json.loads(sql(database, statement))
        return result

    def inventory(database: str) -> dict[str, object]:
        study, patient = case.scope.study_id, case.scope.patient_id
        scope = f"study_id='{study}' AND patient_id='{patient}'"
        correlations = ",".join(f"'{UUID(value)}'" for value in denial_correlations)
        predicates = {
            **dict.fromkeys(
                (
                    "consent_records",
                    "access_grants",
                    "event_revisions",
                    "cgm_readings",
                    "meal_components",
                    "nutrition_records",
                    "food_references",
                    "patient_extensions",
                    "outbox_events",
                    "memory_episodes",
                    "memory_retrieval_snapshots",
                    "forecast_manifests",
                    "synthetic_forecast_receipts",
                    "personalization_journal",
                ),
                scope,
            ),
            "research_studies": f"id='{study}'",
            "patients": f"study_id='{study}' AND id='{patient}'",
            "data_sources": f"study_id='{study}'",
            "audit_events": f"({scope}) OR correlation_id IN ({correlations})",
        }
        parts = [
            f"SELECT '{table}' AS name, coalesce(jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)), "
            f"'[]'::jsonb) AS rows FROM public.{table} r WHERE {predicate}"
            for table, predicate in predicates.items()
        ]
        statement = "SELECT jsonb_object_agg(name,rows) FROM (" + " UNION ALL ".join(parts) + ") r"
        result: dict[str, object] = json.loads(sql(database, statement))
        return result

    if sql(name, "SELECT count(*) FROM research_studies WHERE NOT synthetic") != "0":
        raise ValueError("Terminal backup is limited to entirely synthetic databases")
    before = fingerprints(name)
    evidence = inventory(name)
    dump = out / "terminal-synthetic.dump"
    with os.fdopen(os.open(dump, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as output:
        subprocess.run(
            [*docker, "pg_dump", "-U", "postgres", "--format=custom", "--no-owner", name],
            stdout=output,
            check=True,
            timeout=120,
        )
    subprocess.run([*docker, "createdb", "-U", "postgres", restored], check=True, timeout=30)
    try:
        sql(
            restored, "CREATE EXTENSION IF NOT EXISTS timescaledb; SELECT timescaledb_pre_restore()"
        )
        with dump.open("rb") as source:
            subprocess.run(
                [
                    *docker,
                    "pg_restore",
                    "-U",
                    "postgres",
                    "--exit-on-error",
                    "--no-owner",
                    "--dbname",
                    restored,
                ],
                stdin=source,
                check=True,
                timeout=120,
            )
        sql(restored, "SELECT timescaledb_post_restore()")
        verify_fingerprints(before, fingerprints(restored))
        verify_fingerprints(before, fingerprints(name))
        if evidence != inventory(restored) or evidence != inventory(name):
            raise ValueError("Restored database evidence inventory differs from captured rows")
    finally:
        subprocess.run(
            [*docker, "dropdb", "-U", "postgres", "--force", restored], check=True, timeout=30
        )
    with dump.open("rb") as source:
        sha256 = hashlib.file_digest(source, "sha256").hexdigest()
    return {
        "sha256": sha256,
        "file": dump.name,
        "table_fingerprints": before,
        "restore_verified": True,
        "inventory": evidence,
    }
