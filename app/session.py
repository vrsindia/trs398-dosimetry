"""Guided session store with disk persistence (multi-worker safe on single host)."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, List, Any

_SESSION_DIR_CANDIDATES = [
    Path("/tmp/dosepro_sessions"),
    Path(__file__).resolve().parent / "data" / "sessions",
]

_SESSIONS: Dict[str, "DosimetrySession"] = {}
_dir: Optional[Path] = None


def _data_dir() -> Optional[Path]:
    global _dir
    if _dir is not None:
        return _dir
    for p in _SESSION_DIR_CANDIDATES:
        try:
            p.mkdir(parents=True, exist_ok=True)
            t = p / ".w"
            t.write_text("ok")
            t.unlink()
            _dir = p
            return _dir
        except Exception:
            continue
    return None


@dataclass
class SessionCorrectionFactors:
    k_TP: float = 1.0
    k_pol: float = 1.0
    k_s: float = 1.0
    temperature_C: float = 20.0
    pressure_hPa: float = 1013.25
    calculated: bool = False


@dataclass
class DosimetrySession:
    id: str
    linac_id: str
    modality: str
    detector_id: Optional[str] = None
    calc_profile_id: Optional[str] = None
    corrections: SessionCorrectionFactors = field(default_factory=SessionCorrectionFactors)
    beam_quality_index: Dict[str, float] = field(default_factory=dict)
    beam_readings: Dict[str, List[float]] = field(default_factory=dict)
    completed_energies: List[str] = field(default_factory=list)
    k_B: float = 1.0
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())


def _to_dict(sess: DosimetrySession) -> dict:
    return {
        "id": sess.id,
        "linac_id": sess.linac_id,
        "modality": sess.modality,
        "detector_id": sess.detector_id,
        "calc_profile_id": sess.calc_profile_id,
        "corrections": asdict(sess.corrections) if sess.corrections else {},
        "beam_quality_index": dict(sess.beam_quality_index or {}),
        "beam_readings": {k: list(v) for k, v in (sess.beam_readings or {}).items()},
        "completed_energies": list(sess.completed_energies or []),
        "k_B": float(sess.k_B or 1.0),
        "created_at": sess.created_at or "",
    }


def _from_dict(d: dict) -> DosimetrySession:
    c = d.get("corrections") or {}
    corr = SessionCorrectionFactors(
        k_TP=float(c.get("k_TP", 1) or 1),
        k_pol=float(c.get("k_pol", 1) or 1),
        k_s=float(c.get("k_s", 1) or 1),
        temperature_C=float(c.get("temperature_C", 20) or 20),
        pressure_hPa=float(c.get("pressure_hPa", 1013.25) or 1013.25),
        calculated=bool(c.get("calculated", False)),
    )
    return DosimetrySession(
        id=str(d["id"]),
        linac_id=str(d.get("linac_id") or ""),
        modality=str(d.get("modality") or "photon"),
        detector_id=d.get("detector_id"),
        calc_profile_id=d.get("calc_profile_id"),
        corrections=corr,
        beam_quality_index={str(k): float(v) for k, v in (d.get("beam_quality_index") or {}).items()},
        beam_readings={
            str(k): [float(x) for x in (v or [])]
            for k, v in (d.get("beam_readings") or {}).items()
        },
        completed_energies=list(d.get("completed_energies") or []),
        k_B=float(d.get("k_B") or 1.0),
        created_at=str(d.get("created_at") or ""),
    )


def _save(sess: DosimetrySession) -> None:
    _SESSIONS[sess.id] = sess
    d = _data_dir()
    if not d:
        return
    try:
        (d / ("%s.json" % sess.id)).write_text(json.dumps(_to_dict(sess), indent=2))
    except Exception as e:
        print("session save:", e)


def _load(sid: str) -> Optional[DosimetrySession]:
    if sid in _SESSIONS:
        return _SESSIONS[sid]
    d = _data_dir()
    if not d:
        return None
    path = d / ("%s.json" % sid)
    if not path.exists():
        return None
    try:
        sess = _from_dict(json.loads(path.read_text()))
        _SESSIONS[sid] = sess
        return sess
    except Exception as e:
        print("session load:", e)
        return None


def create_session(linac_id: str, modality: str) -> DosimetrySession:
    sid = uuid.uuid4().hex[:8]
    sess = DosimetrySession(id=sid, linac_id=linac_id, modality=modality)
    _save(sess)
    return sess


def get_session(sid: str) -> Optional[DosimetrySession]:
    return _load(sid)


def save_session(sess: DosimetrySession) -> None:
    _save(sess)
