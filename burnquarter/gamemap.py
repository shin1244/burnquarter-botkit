"""The map file the server and every client read (maps/test.json).

Terrain, roads, starting trees, bases, lanes and oil fields are public, so a bot
reads them from the same file. The server checks the file's SHA-256 on connect.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

BLOCKED, LAND, ROAD, WALL, TREE = "#", ".", "R", "W", "T"


@dataclass(frozen=True)
class Lane:
    name: str
    points: tuple  # ((x, z), ...) from team 1's base to team 2's

    def path(self, team: int) -> list:
        """Waypoints in the order team's minions walk them."""
        return list(self.points) if team == 1 else list(reversed(self.points))


@dataclass(frozen=True)
class OilField:
    id: str
    center: tuple  # An oil derrick always stands exactly here.
    radii: tuple

    def contains(self, x: float, z: float) -> bool:
        dx, dz = (x - self.center[0]) / self.radii[0], (z - self.center[1]) / self.radii[1]
        return dx * dx + dz * dz <= 1


class GameMap:
    def __init__(self, path: str):
        with open(path, "rb") as f:
            raw = f.read()
        self.path = path
        self.hash = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw)
        self.name = data["name"]
        self.rows = data["rows"]
        self.width, self.height = len(self.rows[0]), len(self.rows)
        self.origin_x, self.origin_z = data["originX"], data["originZ"]
        self.cell_size = data["cellSize"]
        self.tree_amount = data["treeAmount"]
        self.tree_size = data.get("treeSize", 1)
        self.bases = [tuple(b) for b in data["bases"]]
        self.lanes = [Lane(l["name"], tuple(tuple(p) for p in l["points"])) for l in data.get("lanes", [])]
        self.oil_fields = [OilField(f["id"], tuple(f["center"]), tuple(f["radii"]))
                           for f in data.get("oilFields", []) if f["radii"][0] > 0 and f["radii"][1] > 0]
        self.fortress_spots = [(t["side"], tuple(t["pos"])) for t in data.get("towers", [])]

    # Tree IDs are the server's resource IDs: one plus the index of the tree's first cell.
    def starting_trees(self) -> dict:
        """{tree id: (cx, cz)} for every tree on the map before anyone cuts it."""
        trees = {}
        for cz, row in enumerate(self.rows):
            for cx, ch in enumerate(row):
                if ch == TREE:
                    trees[cz * self.width + cx + 1] = (cx, cz)
        return trees

    def tree_center(self, cx: int, cz: int) -> tuple:
        half = self.tree_size * 0.5
        return (self.origin_x + (cx + half) * self.cell_size, self.origin_z + (cz + half) * self.cell_size)

    def cell_of(self, x: float, z: float) -> tuple:
        return (math.floor((x - self.origin_x) / self.cell_size), math.floor((z - self.origin_z) / self.cell_size))

    def cell_center(self, cx: int, cz: int) -> tuple:
        return (self.origin_x + (cx + 0.5) * self.cell_size, self.origin_z + (cz + 0.5) * self.cell_size)

    def in_bounds(self, cx: int, cz: int) -> bool:
        return 0 <= cx < self.width and 0 <= cz < self.height

    def tile(self, cx: int, cz: int) -> str:
        return self.rows[cz][cx] if self.in_bounds(cx, cz) else BLOCKED

    def snap_building(self, x: float, z: float, size: tuple) -> tuple:
        """The center the server moves a building to: its lower-left corner on a grid line."""
        def snap(v, origin, half):
            return round((v - half - origin) / self.cell_size) * self.cell_size + origin + half
        return (snap(x, self.origin_x, size[0] / 2), snap(z, self.origin_z, size[1] / 2))

    def rect_cells(self, x: float, z: float, size: tuple, margin: int = 0):
        """Grid cells a building of size centered at (x, z) covers, grown by margin cells."""
        x0 = math.floor((x - size[0] / 2 - self.origin_x) / self.cell_size) - margin
        z0 = math.floor((z - size[1] / 2 - self.origin_z) / self.cell_size) - margin
        x1 = math.ceil((x + size[0] / 2 - self.origin_x) / self.cell_size) - 1 + margin
        z1 = math.ceil((z + size[1] / 2 - self.origin_z) / self.cell_size) - 1 + margin
        for cz in range(z0, z1 + 1):
            for cx in range(x0, x1 + 1):
                yield cx, cz

    def oil_field_at(self, x: float, z: float):
        best = None
        for field in self.oil_fields:
            if field.contains(x, z):
                d = (x - field.center[0]) ** 2 + (z - field.center[1]) ** 2
                if best is None or d < best[0]:
                    best = (d, field)
        return best[1] if best else None
