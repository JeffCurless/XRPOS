# MIT License with Commons Clause
#
# Copyright (c) 2026 Jeff Curless
#
# Required Notice: Copyright (c) 2026 Jeff Curless.
#
# This software is licensed under the MIT License, subject to the Commons Clause
# License Condition v1.0. You may use, copy, modify, and distribute this software,
# but you may not sell the software itself, offer it as a paid service, or use it
# in a product or service whose value derives substantially from the software
# without prior written permission from the copyright holder.

"""Worlds: the floor the simulated robot drives on.

A world is a JSON file, in centimetres, with x to the right and y up:
  name    shown in the menu
  size    [width, height]; there is always a wall around the edge
  start   [x, y, heading]; heading 0 faces right, 90 faces up
  walls   [[x1, y1, x2, y2], ...]
  boxes   [[x, y, width, height], ...]
  lines   [{"width": 2, "points": [[x, y], ...], "closed": false}, ...]
"""

import json
import math
from pathlib import Path
from typing import Any

from . import model

WORLD_DIR = Path(__file__).parent / "worlds"


class WorldError(Exception):
    """A world file cannot be used; the message is for the user."""


class World:
    def __init__(self, data: dict[str, Any]) -> None:
        self.name = str(data.get("name", "World"))
        self.width, self.height = (float(v) for v in data["size"])
        if not min(self.width, self.height) > 2 * model.BODY_RADIUS_CM:
            raise ValueError("the size is too small for the robot")
        x, y, heading = (float(v) for v in data["start"])
        self.start = (x, y, heading)
        self.boxes = [_four(b) for b in data.get("boxes", [])]
        self.inner_walls = [_four(w) for w in data.get("walls", [])]
        w, h = self.width, self.height
        self.walls: list[tuple[float, float, float, float]] = [
            (0, 0, w, 0), (w, 0, w, h), (w, h, 0, h), (0, h, 0, 0)]
        self.walls += self.inner_walls
        for x, y, bw, bh in self.boxes:
            self.walls += [(x, y, x + bw, y), (x + bw, y, x + bw, y + bh),
                           (x + bw, y + bh, x, y + bh), (x, y + bh, x, y)]
        # (width, [points])
        self.lines: list[tuple[float, list[tuple[float, float]]]] = []
        # (x1, y1, x2, y2, half width)
        self.tape: list[tuple[float, float, float, float, float]] = []
        for ln in data.get("lines", []):
            pts = [(float(px), float(py)) for px, py in ln["points"]]
            if len(pts) < 2:
                raise ValueError("a line needs at least 2 points")
            if ln.get("closed"):
                pts.append(pts[0])
            width = float(ln.get("width", 2))
            self.lines.append((width, pts))
            for a, b in zip(pts, pts[1:]):
                self.tape.append((*a, *b, width / 2))

    @classmethod
    def load(cls, path: Path) -> "World":
        try:
            return cls(json.loads(path.read_text(encoding="utf-8-sig")))
        except KeyError as e:
            raise WorldError(f"{path.name}: {e} is missing") from e
        except (OSError, ValueError, TypeError, AttributeError) as e:
            raise WorldError(f"{path.name}: {e}") from e

    def darkness(self, x: float, y: float) -> float:
        """0 on bare floor to 1 on tape, as one line sensor sees it."""
        r = model.LINE_SPOT_CM
        best = 0.0
        for x1, y1, x2, y2, half in self.tape:
            d = math.hypot(*_to_segment(x, y, x1, y1, x2, y2))
            best = max(best, min(1.0, (half + r - d) / (2 * r)))
        return best

    def ray(self, x: float, y: float, angle: float) -> float:
        """Distance to the first wall in this direction (radians)."""
        dx, dy = math.cos(angle), math.sin(angle)
        best = math.inf
        for x1, y1, x2, y2 in self.walls:
            ex, ey = x2 - x1, y2 - y1
            den = dx * ey - dy * ex
            if abs(den) < 1e-12:
                continue
            t = ((x1 - x) * ey - (y1 - y) * ex) / den
            u = ((x1 - x) * dy - (y1 - y) * dx) / den
            if t >= 0 and -1e-9 <= u <= 1 + 1e-9:
                best = min(best, t)
        return best

    def push_out(self, x: float, y: float, r: float) -> tuple[float, float, bool]:
        """Move a circle out of any wall it overlaps. Returns x, y, touched."""
        touched = False
        for _ in range(3):
            moved = False
            for w in self.walls:
                vx, vy = _to_segment(x, y, *w)
                d = math.hypot(vx, vy)
                if 1e-9 < d < r:
                    x -= vx / d * (r - d)
                    y -= vy / d * (r - d)
                    moved = touched = True
            if not moved:
                break
        x = min(max(x, r), self.width - r)
        y = min(max(y, r), self.height - r)
        return x, y, touched


def _four(values: Any) -> tuple[float, float, float, float]:
    a, b, c, d = (float(v) for v in values)
    return a, b, c, d


def _to_segment(x: float, y: float, x1: float, y1: float,
                x2: float, y2: float) -> tuple[float, float]:
    """Vector from a point to the nearest point of a segment."""
    ex, ey = x2 - x1, y2 - y1
    n = ex * ex + ey * ey
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((x - x1) * ex + (y - y1) * ey) / n))
    return x1 + t * ex - x, y1 + t * ey - y


def load_all(problems: list[str] | None = None) -> list[World]:
    """All the worlds, in file name order, each with its own name.

    With a list for the problems, a file that cannot be used is left out and the
    reason added to the list.  Without one, it raises WorldError.
    """
    worlds: list[World] = []
    for p in sorted(WORLD_DIR.glob("*.json")):
        try:
            w = World.load(p)
        except WorldError as e:
            if problems is None:
                raise
            problems.append(str(e))
            continue
        if w.name in [other.name for other in worlds]:
            w.name += f" ({p.stem})"        # a copy that kept the old name
        worlds.append(w)
    return worlds
