"""Point repo detector helpers at detector_store (Supabase only)."""
from __future__ import annotations


def install() -> None:
    try:
        import app.repo as repo
        from app import detector_store
        from app.models import Detector
    except Exception as e:
        print("repo_detector_patch:", e)
        return

    def _to_det(d: dict) -> Detector:
        return Detector(
            id=d.get("id") or "",
            name=d.get("name") or "",
            detector_type=d.get("detector_type") or "",
            serial_number=d.get("serial_number") or "",
            calibration_factor=float(d.get("calibration_factor") or 1.0),
            calibration_quality=d.get("calibration_quality") or "Co-60",
            calibration_date=d.get("calibration_date") or None,
            calibration_lab=d.get("calibration_lab") or None,
            next_due_date=d.get("next_due_date") or None,
            notes=d.get("notes") or "",
            unit=d.get("unit") or "Gy/nC",
        )

    def list_detectors():
        return [_to_det(d) for d in detector_store.list_detectors()]

    def get_detector(det_id: str):
        d = detector_store.get_detector(det_id)
        return _to_det(d) if d else None

    def save_detector(d: Detector):
        row = {
            "id": d.id,
            "name": d.name,
            "detector_type": d.detector_type,
            "serial_number": d.serial_number,
            "calibration_factor": d.calibration_factor,
            "calibration_quality": d.calibration_quality,
            "calibration_date": d.calibration_date or "",
            "calibration_lab": d.calibration_lab or "",
            "next_due_date": d.next_due_date or "",
            "notes": d.notes or "",
            "unit": d.unit or "Gy/nC",
        }
        out = detector_store.upsert_detector(row)
        return _to_det(out) if out else d

    def delete_detector(det_id: str) -> bool:
        return detector_store.delete_detector(det_id)

    repo.list_detectors = list_detectors
    repo.get_detector = get_detector
    repo.save_detector = save_detector
    repo.delete_detector = delete_detector
    print("repo_detector_patch: detectors → Supabase only")
