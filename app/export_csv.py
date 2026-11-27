"""CSV export for history sections."""
from __future__ import annotations

import csv
import io
from typing import Iterable, List


def rows_to_csv(headers: List[str], rows: Iterable[Iterable]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for row in rows:
        w.writerow(list(row))
    return buf.getvalue().encode("utf-8-sig")


def export_output_records(records) -> bytes:
    headers = ["date", "machine", "energy", "modality", "output", "status", "physicist"]
    rows = []
    for r in records or []:
        if isinstance(r, dict):
            rows.append([
                r.get("date") or r.get("date_time") or r.get("created_at") or "",
                r.get("linac_name") or r.get("machine") or r.get("linac_id") or "",
                r.get("energy") or "",
                r.get("modality") or "",
                r.get("output") or r.get("measured_output_cgy_mu") or r.get("result") or "",
                r.get("status") or "",
                r.get("physicist") or r.get("performed_by") or "",
            ])
        else:
            rows.append([
                getattr(r, "date_time", "") or getattr(r, "created_at", ""),
                getattr(r, "linac_id", ""),
                getattr(r, "energy", ""),
                getattr(r, "modality", ""),
                getattr(r, "measured_output_cGy_MU", getattr(r, "measured_output_cgy_mu", "")),
                getattr(r, "status", ""),
                getattr(r, "physicist", ""),
            ])
    return rows_to_csv(headers, rows)


def export_qa_results(sessions) -> bytes:
    headers = ["id", "kind", "date", "machine", "overall", "performed_by", "notes"]
    rows = []
    for s in sessions or []:
        rows.append([
            s.get("id") or "",
            s.get("kind") or "",
            s.get("performed_at") or "",
            s.get("linac_name") or s.get("linac_id") or "",
            s.get("overall") or "",
            s.get("performed_by") or "",
            (s.get("notes") or "")[:200],
        ])
    return rows_to_csv(headers, rows)
