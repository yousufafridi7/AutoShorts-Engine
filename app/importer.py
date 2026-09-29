"""CSV importer for facts with strict validation and no fabricated seed data."""

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any
from app.db import FACT_STATUSES, VALID_NICHES, insert_fact

REQUIRED_COLUMNS = {
    "niche",
    "title",
    "claim_text",
    "key_numbers",
    "named_entities",
    "source_name",
    "source_url",
}


def _parse_json_list(raw: str, field_name: str) -> list[Any]:
    val = (raw or "").strip()
    if not val:
        return []
    parsed = json.loads(val)
    if not isinstance(parsed, list):
        raise ValueError(f"{field_name} must be a JSON array")
    return parsed


def import_facts_csv(
    conn: sqlite3.Connection,
    csv_path: Path,
    *,
    default_status: str = "draft",
    verified_by: str | None = None,
) -> dict[str, Any]:
    """
    Import facts from a CSV file into SQLite.
    Returns summary dict: {inserted: int, errors: list[str]}.
    """
    if default_status not in FACT_STATUSES:
        raise ValueError(f"Invalid default_status: {default_status}")

    inserted = 0
    errors: list[str] = []

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("CSV file is empty")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(f"Missing required CSV columns: {sorted(missing)}")

        for row_num, row in enumerate(reader, start=2):
            try:
                niche = (row.get("niche") or "").strip().lower()
                if niche not in VALID_NICHES:
                    raise ValueError(f"Invalid niche '{niche}'")

                title = (row.get("title") or "").strip()
                claim_text = (row.get("claim_text") or "").strip()
                source_name = (row.get("source_name") or "").strip()
                source_url = (row.get("source_url") or "").strip()
                if not all([title, claim_text, source_name, source_url]):
                    raise ValueError("Empty required text field")
                if not source_url.startswith(("http://", "https://")):
                    raise ValueError(f"Invalid source_url '{source_url}'")

                key_numbers = _parse_json_list(row.get("key_numbers", "[]"), "key_numbers")
                named_entities = _parse_json_list(row.get("named_entities", "[]"), "named_entities")
                row_status = (row.get("status") or default_status).strip().lower()
                row_verified_by = (row.get("verified_by") or verified_by or "").strip() or None

                insert_fact(
                    conn,
                    niche=niche,
                    title=title,
                    claim_text=claim_text,
                    key_numbers=key_numbers,
                    named_entities=[str(x) for x in named_entities],
                    source_name=source_name,
                    source_url=source_url,
                    status=row_status,
                    verified_by=row_verified_by if row_status == "verified" else None,
                )
                inserted += 1
            except Exception as exc:
                errors.append(f"Row {row_num}: {exc}")

    conn.commit()
    return {"inserted": inserted, "errors": errors}

