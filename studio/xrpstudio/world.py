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

from . import model

WORLD_DIR = Path(__file__).parent / "worlds"


class World:
    def __init__(self, data):
        self.name = str(data.get("name", "World"))
        self.width, self.height = (float(v) for v in data["size"])
        self.start = tuple(float(v) for v in data["start"])
        self.boxes = [tuple(map(float, b)) for b in data.get("boxes", [])]
        self.inner_walls = [tuple(map(float, w)) for w in data.get("walls", [])]
        w, h = self.width, self.height
        self.walls = [(0, 0, w, 0), (w, 0, w, h), (w, h, 0, h), (0, h, 0, 0)]
        self.walls += self.inner_walls
        for x, y, bw, bh in self.boxes:
            self.walls += [(x, y, x + bw, y), (x + bw, y, x + bw, y + bh),
                           (x + bw, y + bh, x, y + bh), (x, y + bh, x, y)]
        self.lines = []             # (width, [points])
        self.tape = []              # (x1, y1, x2, y2, half width)
        for ln in data.get("lines", []):
            pts = [tuple(map(float, p)) for p in ln["points"]]
            if ln.get("closed"):
                pts.append(pts[0])
            width = float(ln.get("width", 2))
            self.lines.append((width, pts))
            for a, b in zip(pts, pts[1:]):
                self.tape.append((*a, *b, width / 2))

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def darkness(self, x, y):
        """0 on bare floor to 1 on tape, as one line sensor sees it."""
        r = model.LINE_SPOT_CM
        best = 0.0
        for x1, y1, x2, y2, half in self.tape:
            d = math.hypot(*_to_segment(x, y, x1, y1, x2, y2))
            best = max(best, min(1.0, (half + r - d) / (2 * r)))
        return best

    def ray(self, x, y, angle):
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

    def push_out(self, x, y, r):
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


def _to_segment(x, y, x1, y1, x2, y2):
    """Vector from a point to the nearest point of a segment."""
    ex, ey = x2 - x1, y2 - y1
    n = ex * ex + ey * ey
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((x - x1) * ex + (y - y1) * ey) / n))
    return x1 + t * ex - x, y1 + t * ey - y


def load_all():
    """All built-in worlds, in file name order."""
    return [World.load(p) for p in sorted(WORLD_DIR.glob("*.json"))]
