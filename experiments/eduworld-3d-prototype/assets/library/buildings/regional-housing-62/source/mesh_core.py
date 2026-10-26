import json
import math
import os
import struct
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs", "educational-props")


def srgb_to_linear(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_lin_rgba(hex_str, a=1.0):
    hex_str = hex_str.lstrip("#")
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), a)


def linear_to_srgb_u8(c):
    c = max(0.0, min(1.0, c))
    if c <= 0.0031308:
        s = c * 12.92
    else:
        s = 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return int(round(max(0.0, min(1.0, s)) * 255))


class MeshBuilder:
    def __init__(self):
        self.tris = {}

    def _compute_normal(self, p0, p1, p2):
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        length = math.sqrt(nx * nx + ny * ny + nz * nz)
        if length < 1e-9:
            return (0.0, 1.0, 0.0)
        return (nx / length, ny / length, nz / length)

    def add_tri(self, mat, p0, p1, p2, col):
        n = self._compute_normal(p0, p1, p2)
        self.tris.setdefault(mat, []).append((p0, p1, p2, n, col))

    def add_quad(self, mat, p0, p1, p2, p3, col):
        self.add_tri(mat, p0, p1, p2, col)
        self.add_tri(mat, p0, p2, p3, col)

    def add_box(self, mat, x0, y0, z0, x1, y1, z1, col, skip_faces=()):
        if "front" not in skip_faces:
            self.add_quad(mat, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), col)
        if "back" not in skip_faces:
            self.add_quad(mat, (x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), col)
        if "right" not in skip_faces:
            self.add_quad(mat, (x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1), col)
        if "left" not in skip_faces:
            self.add_quad(mat, (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), col)
        if "top" not in skip_faces:
            self.add_quad(mat, (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0), col)
        if "bottom" not in skip_faces:
            self.add_quad(mat, (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), col)

    def add_prism_y(self, mat, cx, cz, r0, r1, y0, y1, sides, col_side, col_top=None, col_bot=None,
                    rot_offset=0.0, cap_top=True, cap_bottom=False):
        pts0 = []
        pts1 = []
        for i in range(sides):
            ang = rot_offset + (2.0 * math.pi * i) / sides
            ca, sa = math.cos(ang), math.sin(ang)
            pts0.append((cx + r0 * ca, y0, cz + r0 * sa))
            pts1.append((cx + r1 * ca, y1, cz + r1 * sa))
        for i in range(sides):
            ni = (i + 1) % sides
            self.add_quad(mat, pts0[ni], pts0[i], pts1[i], pts1[ni], col_side)
        if cap_top and r1 > 1e-6:
            tc = col_top if col_top else col_side
            c_top = (cx, y1, cz)
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, c_top, pts1[ni], pts1[i], tc)
        if cap_bottom and r0 > 1e-6:
            bc = col_bot if col_bot else col_side
            c_bot = (cx, y0, cz)
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, c_bot, pts0[i], pts0[ni], bc)

    def add_prism_x(self, mat, x0, x1, cy, cz, r, sides, col_side, col_end=None, cap_left=True, cap_right=True, rot_offset=0.0):
        pts0 = []
        pts1 = []
        for i in range(sides):
            ang = rot_offset + (2.0 * math.pi * i) / sides
            vy = cy + r * math.sin(ang)
            vz = cz + r * math.cos(ang)
            pts0.append((x0, vy, vz))
            pts1.append((x1, vy, vz))
        for i in range(sides):
            ni = (i + 1) % sides
            self.add_quad(mat, pts0[i], pts1[i], pts1[ni], pts0[ni], col_side)
        ec = col_end if col_end else col_side
        if cap_left:
            c0 = (x0, cy, cz)
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, c0, pts0[i], pts0[ni], ec)
        if cap_right:
            c1 = (x1, cy, cz)
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, c1, pts1[i], pts1[ni], ec)

    def add_prism_z(self, mat, cx, cy, z0, z1, r, sides, col_side, col_end=None, cap_back=True, cap_front=True, rot_offset=0.0):
        pts0 = []
        pts1 = []
        for i in range(sides):
            ang = rot_offset + (2.0 * math.pi * i) / sides
            vx = cx + r * math.cos(ang)
            vy = cy + r * math.sin(ang)
            pts0.append((vx, vy, z0))
            pts1.append((vx, vy, z1))
        for i in range(sides):
            ni = (i + 1) % sides
            self.add_quad(mat, pts0[ni], pts1[ni], pts1[i], pts0[i], col_side)
        ec = col_end if col_end else col_side
        if cap_back:
            c0 = (cx, cy, z0)
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, c0, pts0[ni], pts0[i], ec)
        if cap_front:
            c1 = (cx, cy, z1)
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, c1, pts1[i], pts1[ni], ec)

    def add_cylinder_between(self, mat, p0, p1, r, sides, col_side, col_cap=None, cap0=True, cap1=True):
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        dz = p1[2] - p0[2]
        L = math.sqrt(dx * dx + dy * dy + dz * dz)
        if L < 1e-6:
            return
        Dx, Dy, Dz = dx / L, dy / L, dz / L
        if abs(Dy) < 0.95:
            ux = -Dz
            uy = 0.0
            uz = Dx
        else:
            ux = 0.0
            uy = Dz
            uz = -Dy
        u_len = math.sqrt(ux * ux + uy * uy + uz * uz)
        ux /= u_len
        uy /= u_len
        uz /= u_len
        vx = Dy * uz - Dz * uy
        vy = Dz * ux - Dx * uz
        vz = Dx * uy - Dy * ux

        pts0 = []
        pts1 = []
        for i in range(sides):
            ang = (2.0 * math.pi * i) / sides
            ca = math.cos(ang) * r
            sa = math.sin(ang) * r
            rx = ca * ux + sa * vx
            ry = ca * uy + sa * vy
            rz = ca * uz + sa * vz
            pts0.append((p0[0] + rx, p0[1] + ry, p0[2] + rz))
            pts1.append((p1[0] + rx, p1[1] + ry, p1[2] + rz))

        for i in range(sides):
            ni = (i + 1) % sides
            self.add_quad(mat, pts0[i], pts1[i], pts1[ni], pts0[ni], col_side)

        cc = col_cap if col_cap else col_side
        if cap0:
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, p0, pts0[ni], pts0[i], cc)
        if cap1:
            for i in range(sides):
                ni = (i + 1) % sides
                self.add_tri(mat, p1, pts1[i], pts1[ni], cc)

    def add_sphere(self, mat, cx, cy, cz, r, rings, sectors, col_fn):
        grid = []
        for k in range(rings + 1):
            theta = math.pi * k / rings
            y = cy + r * math.cos(theta)
            sin_th = math.sin(theta)
            row = []
            for j in range(sectors):
                phi = 2.0 * math.pi * j / sectors
                x = cx + r * sin_th * math.sin(phi)
                z = cz + r * sin_th * math.cos(phi)
                row.append((x, y, z))
            grid.append(row)

        for k in range(rings):
            lat = 90.0 - 180.0 * (k + 0.5) / rings
            for j in range(sectors):
                lon = (360.0 * (j + 0.5) / sectors) - 180.0
                col = col_fn(lat, lon) if callable(col_fn) else col_fn
                nj = (j + 1) % sectors
                p_tl = grid[k][j]
                p_tr = grid[k][nj]
                p_bl = grid[k + 1][j]
                p_br = grid[k + 1][nj]
                if k == 0:
                    self.add_tri(mat, p_tl, p_bl, p_br, col)
                elif k == rings - 1:
                    self.add_tri(mat, p_tl, p_bl, p_tr, col)
                else:
                    self.add_quad(mat, p_tl, p_bl, p_br, p_tr, col)

    def add_ring(self, mat, cx, cy, cz, r_major, r_minor, seg_major, seg_minor, col,
                 tilt_x=0.0, tilt_y=0.0, tilt_z=0.0):
        cx_x, sx_x = math.cos(tilt_x), math.sin(tilt_x)
        cy_y, sy_y = math.cos(tilt_y), math.sin(tilt_y)
        cz_z, sz_z = math.cos(tilt_z), math.sin(tilt_z)

        def rot(x, y, z):
            y1 = y * cx_x - z * sx_x
            z1 = y * sx_x + z * cx_x
            x2 = x * cy_y + z1 * sy_y
            z2 = -x * sy_y + z1 * cy_y
            x3 = x2 * cz_z - y1 * sz_z
            y3 = x2 * sz_z + y1 * cz_z
            return cx + x3, cy + y3, cz + z2

        grid = []
        for i in range(seg_major):
            theta = 2.0 * math.pi * i / seg_major
            row = []
            for j in range(seg_minor):
                phi = 2.0 * math.pi * j / seg_minor
                local_r = r_minor * math.cos(phi)
                local_y = r_minor * math.sin(phi)
                rx = (r_major + local_r) * math.cos(theta)
                rz = (r_major + local_r) * math.sin(theta)
                ry = local_y
                row.append(rot(rx, ry, rz))
            grid.append(row)

        for i in range(seg_major):
            ni = (i + 1) % seg_major
            for j in range(seg_minor):
                nj = (j + 1) % seg_minor
                self.add_quad(mat, grid[i][j], grid[i][nj], grid[ni][nj], grid[ni][j], col)


def export_glb(builder, path, meta_config, materials):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bin_chunks = []
    buffer_views = []
    accessors = []
    primitives = []

    total_tris = 0
    total_verts = 0
    g_min = [float("inf")] * 3
    g_max = [float("-inf")] * 3

    for mat_idx in sorted(builder.tris.keys()):
        tris = builder.tris[mat_idx]
        if not tris:
            continue
        pos_bytes = bytearray()
        norm_bytes = bytearray()
        col_bytes = bytearray()
        idx_bytes = bytearray()

        p_min = [float("inf")] * 3
        p_max = [float("-inf")] * 3

        v_count = 0
        index_component = 5125 if len(tris) * 3 > 65535 else 5123
        index_format = "<3I" if index_component == 5125 else "<3H"
        for (p0, p1, p2, n, col) in tris:
            for p in (p0, p1, p2):
                pos_bytes.extend(struct.pack("<3f", p[0], p[1], p[2]))
                norm_bytes.extend(struct.pack("<3f", n[0], n[1], n[2]))
                col_bytes.extend(struct.pack("<4f", col[0], col[1], col[2], col[3]))
                for k in range(3):
                    p_min[k] = min(p_min[k], p[k])
                    p_max[k] = max(p_max[k], p[k])
                    g_min[k] = min(g_min[k], p[k])
                    g_max[k] = max(g_max[k], p[k])
            idx_bytes.extend(struct.pack(index_format, v_count, v_count + 1, v_count + 2))
            v_count += 3

        total_tris += len(tris)
        total_verts += v_count

        def add_bv(data, target):
            offset = sum(len(c) for c in bin_chunks)
            padded = data + b"\x00" * ((4 - (len(data) % 4)) % 4)
            bin_chunks.append(padded)
            bv_idx = len(buffer_views)
            buffer_views.append({
                "buffer": 0,
                "byteOffset": offset,
                "byteLength": len(data),
                "target": target,
            })
            return bv_idx

        bv_pos = add_bv(pos_bytes, 34962)
        bv_norm = add_bv(norm_bytes, 34962)
        bv_col = add_bv(col_bytes, 34962)
        bv_idx = add_bv(idx_bytes, 34963)

        acc_pos = len(accessors)
        accessors.append({
            "bufferView": bv_pos,
            "componentType": 5126,
            "count": v_count,
            "type": "VEC3",
            "min": [round(x, 5) for x in p_min],
            "max": [round(x, 5) for x in p_max],
        })
        acc_norm = len(accessors)
        accessors.append({
            "bufferView": bv_norm,
            "componentType": 5126,
            "count": v_count,
            "type": "VEC3",
        })
        acc_col = len(accessors)
        accessors.append({
            "bufferView": bv_col,
            "componentType": 5126,
            "count": v_count,
            "type": "VEC4",
        })
        acc_idx = len(accessors)
        accessors.append({
            "bufferView": bv_idx,
            "componentType": index_component,
            "count": v_count,
            "type": "SCALAR",
        })

        primitives.append({
            "attributes": {
                "POSITION": acc_pos,
                "NORMAL": acc_norm,
                "COLOR_0": acc_col,
            },
            "indices": acc_idx,
            "material": mat_idx,
            "mode": 4,
        })

    bin_blob = b"".join(bin_chunks)
    dims = [round(g_max[k] - g_min[k], 4) for k in range(3)]

    extras_meta = {
        "assetId": meta_config["assetId"],
        "koreanName": meta_config["koreanName"],
        "englishName": meta_config["englishName"],
        "category": meta_config["category"],
        "version": "1.0.0",
        "reviewStatus": "ready for user review",
        "createdDate": "2026-10-26",
        "unitSystem": "EduWorld game units; raw numeric coordinates are preserved",
        "units": "EduWorld game units",
        "metersPerGameUnit": None,
        "nominalDimensionsGameUnits": {
            "width": dims[0],
            "depth": dims[2],
            "height": dims[1],
        },
        "boundingBoxGameUnits": {
            "min": [round(x, 4) for x in g_min],
            "max": [round(x, 4) for x in g_max],
        },
        "origin": "bottom-center (0, 0, 0)",
        "upAxis": "+Y",
        "frontAxis": "+Z",
        "rotationAxis": "+Y",
        "materialSlots": len(materials),
        "textures": "none (PBR material slots + baked linear COLOR_0 vertex colors)",
        "colorTreatment": meta_config["colorTreatment"],
        "triangleCount": total_tris,
        "vertexCount": total_verts,
        "lod": "single low-poly mesh; no LOD support in the reference prototype",
        "collisionRecommendation": f"box footprint {dims[0]} x {dims[2]} game units centered at (0, 0, 0)",
        "source": "original stylized regional residential mesh authored in workspace; no third-party mesh or texture used",
        "license": "internal project asset; not assigned for public redistribution",
    }

    extras_meta.update(meta_config.get("housing", {}))
    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "EduWorld Regional Housing Author v1.0",
            "extras": extras_meta,
        },
        "scene": 0,
        "scenes": [{"name": meta_config.get("sceneName", "EduWorldScene"), "nodes": [0]}],
        "nodes": [{
            "name": meta_config["assetId"].replace("-", "_"),
            "mesh": 0,
            "translation": [0.0, 0.0, 0.0],
        }],
        "meshes": [{
            "name": meta_config.get("meshName", "PropMesh"),
            "primitives": primitives,
            "extras": extras_meta,
        }],
        "materials": materials,
        "bufferViews": buffer_views,
        "accessors": accessors,
        "buffers": [{"byteLength": len(bin_blob)}],
    }

    json_bytes = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_pad = (4 - (len(json_bytes) % 4)) % 4
    json_bytes += b" " * json_pad

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total_len))
        f.write(struct.pack("<I4s", len(json_bytes), b"JSON"))
        f.write(json_bytes)
        f.write(struct.pack("<I4s", len(bin_blob), b"BIN\x00"))
        f.write(bin_blob)

    return extras_meta, os.path.getsize(path)


