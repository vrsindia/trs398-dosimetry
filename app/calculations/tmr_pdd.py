"""TMR / PDD / output-factor table interpolation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple


def parse_xy_table(text: str) -> List[Tuple[float, float]]:
    """Parse lines of 'x y' or 'x,y' or 'x;y' into sorted unique x pairs."""
    points: List[Tuple[float, float]] = []
    if not text:
        return points
    for raw in text.replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        for sep in [",", ";", "\t", "|"]:
            line = line.replace(sep, " ")
        parts = [p for p in line.split() if p]
        if len(parts) < 2:
            continue
        try:
            x = float(parts[0])
            y = float(parts[1])
        except ValueError:
            continue
        points.append((x, y))
    # sort by x; average duplicates
    if not points:
        return []
    points.sort(key=lambda t: t[0])
    merged: List[Tuple[float, float]] = []
    i = 0
    while i < len(points):
        x0 = points[i][0]
        ys = [points[i][1]]
        j = i + 1
        while j < len(points) and abs(points[j][0] - x0) < 1e-12:
            ys.append(points[j][1])
            j += 1
        merged.append((x0, sum(ys) / len(ys)))
        i = j
    return merged


def interpolate(
    points: Sequence[Tuple[float, float]],
    xq: float,
    method: str = "linear",
) -> Dict[str, Any]:
    if not points:
        raise ValueError("Table is empty — enter at least two x,y points")
    if len(points) == 1:
        return {
            "x": float(xq),
            "y": float(points[0][1]),
            "method": "single-point",
            "extrapolated": abs(float(xq) - points[0][0]) > 1e-9,
            "points": list(points),
        }

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    xq = float(xq)
    method = (method or "linear").lower()

    # Exact hit
    for x, y in points:
        if abs(x - xq) < 1e-12:
            return {
                "x": xq,
                "y": float(y),
                "method": "exact",
                "extrapolated": False,
                "points": list(points),
            }

    extrapolated = xq < xs[0] or xq > xs[-1]

    # Find bracket
    if xq <= xs[0]:
        i = 0
    elif xq >= xs[-1]:
        i = len(xs) - 2
    else:
        i = 0
        for k in range(len(xs) - 1):
            if xs[k] <= xq <= xs[k + 1]:
                i = k
                break

    x1, y1 = xs[i], ys[i]
    x2, y2 = xs[i + 1], ys[i + 1]
    if abs(x2 - x1) < 1e-15:
        y = y1
        used = "linear"
    elif method == "log" and y1 > 0 and y2 > 0 and xq > 0 and x1 > 0 and x2 > 0:
        # log-log style on y vs linear x (common for OF-ish curves)
        import math
        t = (xq - x1) / (x2 - x1)
        ly = math.log(y1) + t * (math.log(y2) - math.log(y1))
        y = math.exp(ly)
        used = "log-y"
    else:
        t = (xq - x1) / (x2 - x1)
        y = y1 + t * (y2 - y1)
        used = "linear"

    return {
        "x": xq,
        "y": float(y),
        "method": used,
        "extrapolated": extrapolated,
        "bracket": [x1, x2],
        "points": list(points),
    }


def run_query(
    table_text: str,
    query_x: float,
    method: str = "linear",
    quantity: str = "TMR",
) -> Dict[str, Any]:
    pts = parse_xy_table(table_text)
    if len(pts) < 1:
        raise ValueError("Could not parse any points. Use one pair per line: depth value")
    out = interpolate(pts, query_x, method=method)
    out["quantity"] = quantity
    out["n_points"] = len(pts)
    return out
