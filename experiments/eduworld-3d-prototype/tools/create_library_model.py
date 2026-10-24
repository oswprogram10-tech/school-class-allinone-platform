"""Generate an original, low-poly neighborhood library GLB for EduWorld.

The model is built from simple procedural geometry so it has no external
mesh, texture, font, or network dependency. Coordinates use game units with
Y up and the main entrance facing +Z.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets/buildings/ew3d-bld-civ-library-neighborhood-001-v1.glb"

MATERIALS = [
    ("brick", (0.56, 0.20, 0.15, 1.0), 0.92),
    ("brickAccent", (0.43, 0.15, 0.12, 1.0), 0.94),
    ("mortar", (0.77, 0.48, 0.37, 1.0), 1.0),
    ("roof", (0.22, 0.12, 0.12, 1.0), 0.83),
    ("roofEdge", (0.34, 0.16, 0.14, 1.0), 0.86),
    ("stone", (0.67, 0.62, 0.52, 1.0), 0.95),
    ("frame", (0.19, 0.16, 0.14, 1.0), 0.72),
    ("glass", (0.27, 0.56, 0.68, 1.0), 0.2),
    ("door", (0.31, 0.20, 0.15, 1.0), 0.62),
    ("sign", (0.30, 0.20, 0.14, 1.0), 0.86),
    ("page", (0.91, 0.84, 0.65, 1.0), 0.92),
    ("planter", (0.49, 0.40, 0.31, 1.0), 0.95),
    ("leaf", (0.22, 0.39, 0.23, 1.0), 0.98),
]
GEOMETRY: dict[str, tuple[list[float], list[float], list[int]]] = {
    name: ([], [], []) for name, _, _ in MATERIALS
}


def add_face(material: str, points: list[tuple[float, float, float]], outward: tuple[float, float, float]) -> None:
    positions, normals, indices = GEOMETRY[material]
    if len(points) < 3:
        return
    a, b, c = points[:3]
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    length = math.sqrt(sum(value * value for value in normal)) or 1.0
    normal = tuple(value / length for value in normal)
    if sum(normal[i] * outward[i] for i in range(3)) < 0:
        points = list(reversed(points))
        normal = tuple(-value for value in normal)
    offset = len(positions) // 3
    for point in points:
        positions.extend(point)
        normals.extend(normal)
    for index in range(1, len(points) - 1):
        indices.extend((offset, offset + index, offset + index + 1))


def add_box(material: str, center: tuple[float, float, float], size: tuple[float, float, float], rotate_z: float = 0.0) -> None:
    cx, cy, cz = center
    sx, sy, sz = (value / 2 for value in size)
    cosine, sine = math.cos(rotate_z), math.sin(rotate_z)

    def point(x: float, y: float, z: float) -> tuple[float, float, float]:
        return (cx + x * cosine - y * sine, cy + x * sine + y * cosine, cz + z)

    x0, x1, y0, y1, z0, z1 = -sx, sx, -sy, sy, -sz, sz
    faces = [
        ([point(x0, y0, z1), point(x1, y0, z1), point(x1, y1, z1), point(x0, y1, z1)], (0, 0, 1)),
        ([point(x1, y0, z0), point(x0, y0, z0), point(x0, y1, z0), point(x1, y1, z0)], (0, 0, -1)),
        ([point(x1, y0, z1), point(x1, y0, z0), point(x1, y1, z0), point(x1, y1, z1)], (cosine, sine, 0)),
        ([point(x0, y0, z0), point(x0, y0, z1), point(x0, y1, z1), point(x0, y1, z0)], (-cosine, -sine, 0)),
        ([point(x0, y1, z1), point(x1, y1, z1), point(x1, y1, z0), point(x0, y1, z0)], ( -sine, cosine, 0)),
        ([point(x0, y0, z0), point(x1, y0, z0), point(x1, y0, z1), point(x0, y0, z1)], (sine, -cosine, 0)),
    ]
    for vertices, normal in faces:
        add_face(material, vertices, normal)


def add_gable(z: float, front: bool) -> None:
    left = (-2.5, 2.94, z)
    right = (2.5, 2.94, z)
    peak = (0.0, 4.72, z)
    sign = 1 if front else -1
    add_face("brick", [left, right, peak] if front else [right, left, peak], (0, 0, sign))
    other_z = -z
    left_back = (left[0], left[1], other_z)
    right_back = (right[0], right[1], other_z)
    peak_back = (peak[0], peak[1], other_z)
    add_face("brick", [right_back, left_back, peak_back] if front else [left_back, right_back, peak_back], (0, 0, -sign))
    center_x = 0.0
    for p, q in ((left, right), (right, peak), (peak, left)):
        midpoint = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2)
        outward = (midpoint[0] - center_x, midpoint[1] - 3.5, 0)
        add_face("brick", [p, (p[0], p[1], other_z), (q[0], q[1], other_z), q], outward)


def add_front_mortar() -> None:
    # Horizontal mortar courses wrap around the door and two front windows.
    front_z = 2.515
    for row, y in enumerate((0.52, 0.84, 1.16, 1.48, 1.80, 2.12, 2.44, 2.76)):
        if y < 0.70:
            intervals = [(-2.48, -0.78), (0.78, 2.48)]
        elif y > 2.30:
            intervals = [(-2.48, 2.48)]
        else:
            intervals = [(-2.48, -2.08), (-1.28, -0.78), (0.78, 1.28), (2.08, 2.48)]
        for start, end in intervals:
            add_box("mortar", ((start + end) / 2, y, front_z), (end - start, 0.025, 0.025))
        # Staggered vertical joints hint at running-bond brickwork.
        y0 = 0.25 + row * 0.32
        y1 = min(y0 + 0.27, 2.91)
        offset = -2.24 if row % 2 == 0 else -1.94
        x = offset
        while x < 2.4:
            if not ((-0.82 <= x <= 0.82 and y0 < 2.28) or (1.26 <= x <= 2.08 and 0.68 < y0 < 2.30) or (-2.08 <= x <= -1.26 and 0.68 < y0 < 2.30)):
                add_box("mortar", (x, (y0 + y1) / 2, front_z), (0.022, y1 - y0, 0.025))
            x += 0.6


def add_side_mortar(side_x: float) -> None:
    outside_x = side_x * 2.515
    for row, y in enumerate((0.52, 0.84, 1.16, 1.48, 1.80, 2.12, 2.44, 2.76)):
        if y < 0.72 or y > 2.28:
            ranges = [(-2.43, 2.43)]
        else:
            ranges = [(-2.43, -0.72), (0.72, 2.43)]
        for start, end in ranges:
            add_box("mortar", (outside_x, y, (start + end) / 2), (0.025, 0.025, end - start))
        seam_z = -2.10 if row % 2 == 0 else -1.80
        while seam_z < 2.4:
            if not (-0.74 <= seam_z <= 0.74 and 0.72 < y < 2.28):
                add_box("mortar", (outside_x, 0.39 + row * 0.32, seam_z), (0.025, 0.27, 0.022))
            seam_z += 0.6


def build_model() -> None:
    # Stone plinth and four walls. The front wall is segmented to leave real
    # openings for the glazed entrance and the two large windows.
    add_box("stone", (0, 0.12, 0), (5.0, 0.24, 5.0))
    add_box("brick", (-1.65, 0.47, 2.39), (1.7, 0.46, 0.22))
    add_box("brick", (1.65, 0.47, 2.39), (1.7, 0.46, 0.22))
    add_box("brick", (0, 2.645, 2.39), (5.0, 0.59, 0.22))
    for panel_x, panel_width in ((-2.29, 0.42), (-1.04, 0.48), (1.04, 0.48), (2.29, 0.42)):
        add_box("brick", (panel_x, 1.55, 2.39), (panel_width, 1.60, 0.22))
    add_box("brick", (0, 1.59, -2.39), (5.0, 2.7, 0.22))

    # Side walls with centered openings for tall library windows.
    for side in (-1, 1):
        x = side * 2.39
        add_box("brick", (x, 1.59, -1.55), (0.22, 2.7, 1.7))
        add_box("brick", (x, 1.59, 1.55), (0.22, 2.7, 1.7))
        add_box("brick", (x, 2.62, 0), (0.22, 0.64, 1.4))
        add_box("brick", (x, 0.48, 0), (0.22, 0.44, 1.4))

    add_gable(2.50, True)
    add_front_mortar()
    add_side_mortar(-1)
    add_side_mortar(1)

    # Dark red pitched roof slabs, fascia, and a compact chimney.
    roof_angle = math.atan2(1.82, 2.72)
    roof_length = math.hypot(2.72, 1.82) + 0.15
    add_box("roof", (-1.36, 3.88, 0), (roof_length, 0.18, 5.45), rotate_z=roof_angle)
    add_box("roof", (1.36, 3.88, 0), (roof_length, 0.18, 5.45), rotate_z=-roof_angle)
    add_box("roofEdge", (-1.36, 3.78, 2.72), (roof_length, 0.12, 0.16), rotate_z=roof_angle)
    add_box("roofEdge", (1.36, 3.78, 2.72), (roof_length, 0.12, 0.16), rotate_z=-roof_angle)
    add_box("roofEdge", (-1.36, 3.78, -2.72), (roof_length, 0.12, 0.16), rotate_z=roof_angle)
    add_box("roofEdge", (1.36, 3.78, -2.72), (roof_length, 0.12, 0.16), rotate_z=-roof_angle)
    add_box("brickAccent", (1.25, 4.20, -1.82), (0.50, 1.20, 0.56))
    add_box("stone", (1.25, 4.83, -1.82), (0.66, 0.10, 0.70))

    # Glazed front windows and glazed double door with dark frames.
    front = 2.535
    for x in (-1.68, 1.68):
        add_box("glass", (x, 1.55, front), (0.76, 1.58, 0.045))
        for dx in (-0.42, 0.42):
            add_box("frame", (x + dx, 1.55, front + 0.035), (0.08, 1.78, 0.09))
        for y in (0.66, 2.44):
            add_box("frame", (x, y, front + 0.035), (0.92, 0.08, 0.09))
        add_box("frame", (x, 1.55, front + 0.045), (0.06, 1.58, 0.09))
    add_box("door", (-0.36, 1.24, front + 0.03), (0.66, 2.04, 0.12))
    add_box("door", (0.36, 1.24, front + 0.03), (0.66, 2.04, 0.12))
    add_box("glass", (-0.36, 1.63, front + 0.10), (0.48, 1.08, 0.045))
    add_box("glass", (0.36, 1.63, front + 0.10), (0.48, 1.08, 0.045))
    for x in (-0.72, 0.0, 0.72):
        add_box("frame", (x, 1.24, front + 0.12), (0.08, 2.12, 0.13))
    add_box("frame", (0, 2.30, front + 0.12), (1.5, 0.10, 0.13))
    add_box("sign", (0, 2.68, front + 0.08), (1.55, 0.42, 0.14))
    # A simple open-book emblem makes the building's library function legible.
    add_box("page", (-0.14, 2.68, front + 0.16), (0.22, 0.22, 0.035), rotate_z=-0.12)
    add_box("page", (0.14, 2.68, front + 0.16), (0.22, 0.22, 0.035), rotate_z=0.12)
    add_box("frame", (0, 2.67, front + 0.18), (0.035, 0.25, 0.04))
    add_box("frame", (0, 1.17, front + 0.17), (0.045, 0.12, 0.05))

    # Side glazing, front canopy, entry posts, steps, and small planters.
    for side in (-1, 1):
        sx = side * 2.535
        add_box("glass", (sx, 1.55, 0), (0.045, 1.55, 1.26))
        for z in (-0.70, 0.70):
            add_box("frame", (sx + side * 0.035, 1.55, z), (0.09, 1.76, 0.08))
        for y in (0.66, 2.44):
            add_box("frame", (sx + side * 0.035, y, 0), (0.09, 0.08, 1.48))
        add_box("frame", (sx + side * 0.045, 1.55, 0), (0.10, 1.55, 0.06))
    add_box("roofEdge", (0, 2.43, 2.61), (2.45, 0.16, 0.72))
    for x in (-1.05, 1.05):
        add_box("stone", (x, 1.25, 2.88), (0.14, 2.50, 0.14))
    add_box("stone", (0, 0.08, 2.75), (2.35, 0.16, 0.46))
    add_box("stone", (0, 0.22, 2.63), (2.10, 0.12, 0.22))
    for x in (-2.12, 2.12):
        add_box("planter", (x, 0.30, 2.30), (0.54, 0.48, 0.60))
        add_box("leaf", (x, 0.75, 2.30), (0.48, 0.50, 0.48))


def make_glb() -> bytes:
    build_model()
    binary = bytearray()
    buffer_views = []
    accessors = []
    meshes = []
    nodes = []

    def align() -> None:
        while len(binary) % 4:
            binary.append(0)

    def append_accessor(values: list[float] | list[int], component_type: int, kind: str, target: int, bounds: bool = False) -> int:
        align()
        offset = len(binary)
        packer = struct.Struct("<f" if component_type == 5126 else "<I")
        for value in values:
            binary.extend(packer.pack(value))
        view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(binary) - offset, "target": target})
        width = 3 if kind == "VEC3" else 1
        count = len(values) // width
        accessor = {"bufferView": view, "componentType": component_type, "count": count, "type": kind}
        if bounds and count:
            rows = [values[i:i + 3] for i in range(0, len(values), 3)]
            accessor["min"] = [min(row[i] for row in rows) for i in range(3)]
            accessor["max"] = [max(row[i] for row in rows) for i in range(3)]
        accessors.append(accessor)
        return len(accessors) - 1

    materials = []
    for name, color, roughness in MATERIALS:
        materials.append({
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": list(color),
                "metallicFactor": 0.0,
                "roughnessFactor": roughness,
            },
            "doubleSided": True,
        })

    for material_index, (name, _, _) in enumerate(MATERIALS):
        positions, normals, indices = GEOMETRY[name]
        if not indices:
            continue
        position_accessor = append_accessor(positions, 5126, "VEC3", 34962, bounds=True)
        normal_accessor = append_accessor(normals, 5126, "VEC3", 34962)
        index_accessor = append_accessor(indices, 5125, "SCALAR", 34963)
        mesh_index = len(meshes)
        meshes.append({
            "name": "library-" + name,
            "primitives": [{
                "attributes": {"POSITION": position_accessor, "NORMAL": normal_accessor},
                "indices": index_accessor,
                "material": material_index,
            }],
        })
        nodes.append({"name": "library-" + name, "mesh": mesh_index})

    document = {
        "asset": {
            "version": "2.0",
            "generator": "EduWorld procedural neighborhood library model",
            "extras": {
                "design": "동네형 도서관: 붉은 벽돌, 박공지붕, 유리 입구",
                "author": "EduWorld Project",
                "license": "Internal project use",
                "unitSystem": "EduWorld game units",
                "frontDirection": "+Z",
                "yUp": True,
            },
        },
        "scene": 0,
        "scenes": [{"name": "neighborhood-library", "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
    }
    json_chunk = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    while len(json_chunk) % 4:
        json_chunk += b" "
    while len(binary) % 4:
        binary.append(0)
    total_length = 12 + 8 + len(json_chunk) + 8 + len(binary)
    return b"".join((
        struct.pack("<III", 0x46546C67, 2, total_length),
        struct.pack("<II", len(json_chunk), 0x4E4F534A), json_chunk,
        struct.pack("<II", len(binary), 0x004E4942), binary,
    ))


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(make_glb())
    print(OUTPUT)
