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


def check_coplanar_overlaps(builder, prec=3, verbose=False):
    plane_buckets = {}
    for mat, tris in builder.tris.items():
        for (p0, p1, p2, n, _col) in tris:
            d = n[0] * p0[0] + n[1] * p0[1] + n[2] * p0[2]
            key = (round(n[0], prec), round(n[1], prec), round(n[2], prec), round(d, prec))
            plane_buckets.setdefault(key, []).append((p0, p1, p2))

    def project_2d(pt, n):
        ax, ay, az = abs(n[0]), abs(n[1]), abs(n[2])
        if ax >= ay and ax >= az:
            return (pt[1], pt[2])
        elif ay >= ax and ay >= az:
            return (pt[0], pt[2])
        return (pt[0], pt[1])

    def tri_overlap_2d(t1, t2, eps=1e-4):
        polys = [t1, t2]
        for poly in polys:
            for i in range(3):
                j = (i + 1) % 3
                ex = poly[j][0] - poly[i][0]
                ey = poly[j][1] - poly[i][1]
                nx, ny = -ey, ex
                length = math.hypot(nx, ny)
                if length < 1e-9:
                    continue
                nx /= length
                ny /= length
                min1 = min(nx * p[0] + ny * p[1] for p in t1)
                max1 = max(nx * p[0] + ny * p[1] for p in t1)
                min2 = min(nx * p[0] + ny * p[1] for p in t2)
                max2 = max(nx * p[0] + ny * p[1] for p in t2)
                if max1 <= min2 + eps or max2 <= min1 + eps:
                    return False
        return True

    overlap_count = 0
    for key, tris in plane_buckets.items():
        if len(tris) < 2:
            continue
        n = key[:3]
        proj = [[project_2d(p, n) for p in t] for t in tris]
        for i in range(len(proj)):
            for j in range(i + 1, len(proj)):
                if tri_overlap_2d(proj[i], proj[j]):
                    overlap_count += 1
                    if verbose:
                        print(f"  [OVERLAP] Plane {key}: tri1={tris[i]} vs tri2={tris[j]}")
    return overlap_count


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
            idx_bytes.extend(struct.pack("<3H", v_count, v_count + 1, v_count + 2))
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
            "componentType": 5123,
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
        "createdDate": "2026-10-25",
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
        "source": "original procedural educational prop mesh authored in workspace; no third-party mesh or texture used",
        "license": "internal project asset; not assigned for public redistribution",
    }

    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "EduWorld Educational Props Procedural Author v1.0",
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


def render_preview(builder, png_path):
    ss = 2
    w, h = 1024 * ss, 1024 * ss
    bg = (238, 234, 226)
    img = Image.new("RGB", (w, h), bg)

    g_min = [float("inf")] * 3
    g_max = [float("-inf")] * 3
    ground_pts = []

    for mat_idx, tris in builder.tris.items():
        for (p0, p1, p2, n, col) in tris:
            for p in (p0, p1, p2):
                for k in range(3):
                    g_min[k] = min(g_min[k], p[k])
                    g_max[k] = max(g_max[k], p[k])
                if p[1] <= 0.08:
                    ground_pts.append((p[0], p[2]))

    yaw = math.radians(-38.0)
    pitch = math.radians(26.5)
    cy_y, sy_y = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)

    def project_raw(x, y, z):
        x1 = x * cy_y + z * sy_y
        z1 = -x * sy_y + z * cy_y
        y2 = y * cp - z1 * sp
        z2 = y * sp + z1 * cp
        return x1, y2, z2

    proj_corners = []
    for cx in (g_min[0], g_max[0]):
        for cy in (g_min[1], g_max[1]):
            for cz in (g_min[2], g_max[2]):
                proj_corners.append(project_raw(cx, cy, cz))

    min_x1 = min(p[0] for p in proj_corners)
    max_x1 = max(p[0] for p in proj_corners)
    min_y2 = min(p[1] for p in proj_corners)
    max_y2 = max(p[1] for p in proj_corners)

    span_x = max(1e-4, max_x1 - min_x1)
    span_y = max(1e-4, max_y2 - min_y2)

    target_extent = 850.0 * ss
    scale = min(target_extent / span_y, target_extent / span_x)

    center_x1 = 0.5 * (min_x1 + max_x1)
    center_y2 = 0.5 * (min_y2 + max_y2)

    cx_scr = w * 0.50 - center_x1 * scale
    cy_scr = h * 0.52 + center_y2 * scale

    def xform(pt):
        x, y, z = pt
        x1, y2, z2 = project_raw(x, y, z)
        sx = cx_scr + x1 * scale
        sy = cy_scr - y2 * scale
        return sx, sy, z2

    if ground_pts:
        xs = [pt[0] for pt in ground_pts]
        zs = [pt[1] for pt in ground_pts]
        mid_x = 0.5 * (min(xs) + max(xs))
        mid_z = 0.5 * (min(zs) + max(zs))
        radius_x = max(0.25, 0.5 * (max(xs) - min(xs)) + 0.12)
        radius_z = max(0.25, 0.5 * (max(zs) - min(zs)) + 0.12)
    else:
        mid_x, mid_z = 0.0, 0.0
        radius_x, radius_z = 0.35, 0.35

    s_cx, s_cy, _ = xform((mid_x, 0.0, mid_z))
    sh_rx = max(35.0 * ss, radius_x * scale * 1.10)
    sh_ry = max(16.0 * ss, radius_z * scale * 0.46)

    shadow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sdraw.ellipse(
        [s_cx - sh_rx, s_cy - sh_ry, s_cx + sh_rx, s_cy + sh_ry],
        fill=(170, 164, 153, 125)
    )
    sdraw.ellipse(
        [s_cx - sh_rx * 0.65, s_cy - sh_ry * 0.65, s_cx + sh_rx * 0.65, s_cy + sh_ry * 0.65],
        fill=(145, 138, 126, 80)
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=int(28 * ss)))
    img.paste(shadow_layer, (0, 0), shadow_layer)

    pixels = img.load()
    zbuf = [float("-inf")] * (w * h)

    def norm_vec(v):
        l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        return (v[0] / l, v[1] / l, v[2] / l)

    l_key = norm_vec((0.52, 0.78, 0.44))
    l_fill = norm_vec((-0.65, 0.40, 0.52))
    l_rim = norm_vec((0.0, 0.85, -0.52))

    for mat_idx, tris in builder.tris.items():
        for (p0, p1, p2, n, col) in tris:
            v0 = xform(p0)
            v1 = xform(p1)
            v2 = xform(p2)

            area = (v1[0] - v0[0]) * (v2[1] - v0[1]) - (v1[1] - v0[1]) * (v2[0] - v0[0])
            if area >= 0:
                continue

            dk = max(0.0, n[0] * l_key[0] + n[1] * l_key[1] + n[2] * l_key[2])
            df = max(0.0, n[0] * l_fill[0] + n[1] * l_fill[1] + n[2] * l_fill[2])
            dr = max(0.0, n[0] * l_rim[0] + n[1] * l_rim[1] + n[2] * l_rim[2])

            amb = 0.48 + 0.12 * (0.5 * (n[1] + 1.0))
            lit = amb + 0.50 * dk + 0.16 * df + 0.08 * dr

            if mat_idx == 2:
                spec = (dk ** 10) * 0.22
            elif mat_idx == 1:
                spec = (dk ** 8) * 0.18
            else:
                spec = (dk ** 5) * 0.05

            r_u8 = linear_to_srgb_u8(col[0] * lit + spec)
            g_u8 = linear_to_srgb_u8(col[1] * lit + spec)
            b_u8 = linear_to_srgb_u8(col[2] * lit + spec)
            rgb = (r_u8, g_u8, b_u8)

            min_x = max(0, int(math.floor(min(v0[0], v1[0], v2[0]))))
            max_x = min(w - 1, int(math.ceil(max(v0[0], v1[0], v2[0]))))
            min_y = max(0, int(math.floor(min(v0[1], v1[1], v2[1]))))
            max_y = min(h - 1, int(math.ceil(max(v0[1], v1[1], v2[1]))))

            inv_area = 1.0 / area
            for py in range(min_y, max_y + 1):
                qy = py + 0.5
                row_off = py * w
                for px in range(min_x, max_x + 1):
                    qx = px + 0.5
                    w0 = ((v1[0] - v0[0]) * (qy - v0[1]) - (v1[1] - v0[1]) * (qx - v0[0])) * inv_area
                    if w0 < 0.0:
                        continue
                    w1 = ((v2[0] - v1[0]) * (qy - v1[1]) - (v2[1] - v1[1]) * (qx - v1[0])) * inv_area
                    if w1 < 0.0:
                        continue
                    w2 = 1.0 - w0 - w1
                    if w2 < 0.0:
                        continue
                    z = w1 * v0[2] + w2 * v1[2] + w0 * v2[2]
                    idx = row_off + px
                    if z > zbuf[idx]:
                        zbuf[idx] = z
                        pixels[px, py] = rgb

    final_img = img.resize((1024, 1024), Image.Resampling.LANCZOS)
    final_img.save(png_path, "PNG")


# ==============================================================================
# COLOR PALETTE DEFINITIONS (Linear sRGB)
# ==============================================================================
C_WOOD_MAHOGANY  = hex_to_lin_rgba("#58321C")
C_WOOD_MAHOG_DK  = hex_to_lin_rgba("#422212")
C_WOOD_WALNUT    = hex_to_lin_rgba("#623B1E")
C_WOOD_WALNUT_DK = hex_to_lin_rgba("#482A14")
C_WOOD_TEAK      = hex_to_lin_rgba("#764826")
C_WOOD_BIRCH     = hex_to_lin_rgba("#D2AC7C")
C_WOOD_OAK       = hex_to_lin_rgba("#6B4426")

C_BRASS_GOLD     = hex_to_lin_rgba("#E6B836")
C_BRASS_DARK     = hex_to_lin_rgba("#C89824")
C_BRASS_LIGHT    = hex_to_lin_rgba("#F6CC52")
C_CHROME_SILVER  = hex_to_lin_rgba("#DCE4EC")
C_CHROME_DARK    = hex_to_lin_rgba("#B8C2CC")
C_IRON_CHARCOAL  = hex_to_lin_rgba("#262E36")
C_IRON_DARK      = hex_to_lin_rgba("#1A2026")
C_STEEL_SLATE    = hex_to_lin_rgba("#3A4B58")
C_STEEL_DARK     = hex_to_lin_rgba("#2A3640")

C_GLOBE_OCEAN    = hex_to_lin_rgba("#1D6CB6")
C_GLOBE_CYAN     = hex_to_lin_rgba("#3492DC")
C_GLOBE_GREEN    = hex_to_lin_rgba("#3CA648")
C_GLOBE_SAVANNA  = hex_to_lin_rgba("#DCAE42")
C_GLOBE_WHITE    = hex_to_lin_rgba("#F2F7FA")

C_TELESCOPE_NAVY = hex_to_lin_rgba("#1E365C")
C_TELESCOPE_DEEP = hex_to_lin_rgba("#142440")
C_OPTICS_CYAN    = hex_to_lin_rgba("#38D2E8")
C_RUBBER_BLACK   = hex_to_lin_rgba("#181B1E")

C_STAGE_BLACK    = hex_to_lin_rgba("#1C2024")
C_OBJ_RED        = hex_to_lin_rgba("#D83228")
C_OBJ_YELLOW     = hex_to_lin_rgba("#EAB020")
C_OBJ_BLUE       = hex_to_lin_rgba("#2470D4")
C_SPECIMEN_MAG   = hex_to_lin_rgba("#D82674")

C_NUCLEUS_RED    = hex_to_lin_rgba("#E23628")
C_NUCLEUS_BLUE   = hex_to_lin_rgba("#2266D6")
C_ELECTRON_GLOW  = hex_to_lin_rgba("#3DE8A4")
C_ELECTRON_YEL   = hex_to_lin_rgba("#F8E432")

C_GLASS_CLEAR    = hex_to_lin_rgba("#D4EAF4", 0.85)
C_CHEM_BLUE      = hex_to_lin_rgba("#186EC8")
C_CHEM_GREEN     = hex_to_lin_rgba("#22C468")
C_CHEM_MAGENTA   = hex_to_lin_rgba("#D6247A")
C_CHEM_AMBER     = hex_to_lin_rgba("#E87E18")
C_CHEM_CYAN      = hex_to_lin_rgba("#22B4E8")
C_CHEM_YELLOW    = hex_to_lin_rgba("#F4C624")
C_CHEM_RED       = hex_to_lin_rgba("#D82834")
C_CORK_BROWN     = hex_to_lin_rgba("#BA8454")
C_TRAY_LINER     = hex_to_lin_rgba("#ECE7DC")

C_BOOK_LEATHER   = hex_to_lin_rgba("#7A1E26")
C_BOOK_PARCHMENT = hex_to_lin_rgba("#F6F1E2")
C_BOOK_TEXT_NAVY = hex_to_lin_rgba("#263A54")
C_BOOK_TEXT_GOLD = hex_to_lin_rgba("#CF9626")
C_BOOK_DIAG_SUN  = hex_to_lin_rgba("#F2B824")
C_BOOK_DIAG_BLUE = hex_to_lin_rgba("#2872CC")
C_BOOK_RIBBON    = hex_to_lin_rgba("#CC2224")

C_SOLAR_PV_BLUE  = hex_to_lin_rgba("#14244E")
C_SOLAR_BUSBAR   = hex_to_lin_rgba("#DCE4EC")
C_TURBINE_YELLOW = hex_to_lin_rgba("#FAB81E")
C_LED_GREEN      = hex_to_lin_rgba("#32D054")
C_CABLE_RED      = hex_to_lin_rgba("#D62E22")
C_CABLE_BLACK    = hex_to_lin_rgba("#1E2226")

C_RECYCLE_BLUE   = hex_to_lin_rgba("#1E6EB8")
C_RECYCLE_YELLOW = hex_to_lin_rgba("#EAA218")
C_RECYCLE_GREEN  = hex_to_lin_rgba("#24904C")
C_RECYCLE_RED    = hex_to_lin_rgba("#D43628")
C_RECYCLE_WHITE  = hex_to_lin_rgba("#F6F8FA")


# ==============================================================================
# MODEL 1: GLOBE WITH STAND (지구본)
# Target: diameter ~0.85, height 1.35
# ==============================================================================
def build_globe(out_dir):
    b = MeshBuilder()
    mid = "globe"
    kname = "받침대가 있는 지구본"
    ename = "Globe with Stand"
    asset_id = "ew3d-prop-edu-globe-001"

    # Base at Y=0.0
    b.add_prism_y(0, 0.0, 0.0, 0.27, 0.27, 0.0, 0.04, 20, C_WOOD_MAHOGANY, col_top=C_WOOD_MAHOG_DK, col_bot=C_WOOD_MAHOG_DK, cap_top=True, cap_bottom=True)
    b.add_prism_y(0, 0.0, 0.0, 0.23, 0.23, 0.04, 0.08, 20, C_WOOD_MAHOG_DK, col_top=C_WOOD_MAHOGANY, cap_top=True)
    b.add_prism_y(0, 0.0, 0.0, 0.21, 0.13, 0.08, 0.14, 20, C_WOOD_MAHOGANY, col_top=C_WOOD_MAHOG_DK, cap_top=True)
    b.add_prism_y(0, 0.0, 0.0, 0.065, 0.065, 0.14, 0.36, 16, C_WOOD_MAHOGANY)
    b.add_prism_y(1, 0.0, 0.0, 0.082, 0.082, 0.23, 0.26, 16, C_BRASS_GOLD, cap_top=True, cap_bottom=True)
    b.add_prism_y(0, 0.0, 0.0, 0.095, 0.095, 0.36, 0.42, 16, C_WOOD_MAHOGANY, cap_top=True)
    b.add_prism_y(1, 0.0, 0.0, 0.05, 0.05, 0.42, 0.448, 12, C_BRASS_GOLD, cap_top=False)

    # Meridian C-bracket: outer radius 0.425 (diameter = 0.850!), center at (0, 0.875, 0)
    c_y = 0.875
    r_arc_out = 0.425
    r_arc_in = 0.380
    thick_z = 0.038
    seg_arc = 20
    arc_pts_out = []
    arc_pts_in = []
    for i in range(seg_arc + 1):
        th = -0.5 * math.pi + math.pi * i / seg_arc
        x_o = -r_arc_out * math.cos(th)
        y_o = c_y + r_arc_out * math.sin(th)
        x_i = -r_arc_in * math.cos(th)
        y_i = c_y + r_arc_in * math.sin(th)
        arc_pts_out.append((x_o, y_o))
        arc_pts_in.append((x_i, y_i))

    for i in range(seg_arc):
        p_o0, p_o1 = arc_pts_out[i], arc_pts_out[i + 1]
        p_i0, p_i1 = arc_pts_in[i], arc_pts_in[i + 1]
        hz = thick_z * 0.5
        b.add_quad(1, (p_o0[0], p_o0[1], hz), (p_o1[0], p_o1[1], hz), (p_i1[0], p_i1[1], hz), (p_i0[0], p_i0[1], hz), C_BRASS_GOLD)
        b.add_quad(1, (p_i0[0], p_i0[1], -hz), (p_i1[0], p_i1[1], -hz), (p_o1[0], p_o1[1], -hz), (p_o0[0], p_o0[1], -hz), C_BRASS_DARK)
        b.add_quad(1, (p_o0[0], p_o0[1], -hz), (p_o1[0], p_o1[1], -hz), (p_o1[0], p_o1[1], hz), (p_o0[0], p_o0[1], hz), C_BRASS_LIGHT)
        b.add_quad(1, (p_i1[0], p_i1[1], -hz), (p_i0[0], p_i0[1], -hz), (p_i0[0], p_i0[1], hz), (p_i1[0], p_i1[1], hz), C_BRASS_GOLD)

    hz = thick_z * 0.5
    b.add_quad(1, (arc_pts_in[0][0], arc_pts_in[0][1], -hz), (arc_pts_out[0][0], arc_pts_out[0][1], -hz),
               (arc_pts_out[0][0], arc_pts_out[0][1], hz), (arc_pts_in[0][0], arc_pts_in[0][1], hz), C_BRASS_GOLD)
    b.add_quad(1, (arc_pts_out[-1][0], arc_pts_out[-1][1], -hz), (arc_pts_in[-1][0], arc_pts_in[-1][1], -hz),
               (arc_pts_in[-1][0], arc_pts_in[-1][1], hz), (arc_pts_out[-1][0], arc_pts_out[-1][1], hz), C_BRASS_GOLD)

    # Top finial reaches exactly 1.350
    b.add_prism_y(1, 0.0, 0.0, 0.024, 0.008, 1.30, 1.35, 12, C_BRASS_GOLD, col_top=C_BRASS_LIGHT, cap_top=True)
    b.add_prism_y(1, 0.0, 0.0, 0.024, 0.024, 0.449, 0.455, 12, C_BRASS_GOLD)

    # Equatorial ring around globe (Y=c_y=0.875)
    b.add_ring(1, 0.0, c_y, 0.0, 0.405, 0.020, 24, 8, C_BRASS_GOLD)

    # Central spindle axis (tilted at 23.44° from vertical)
    tilt = math.radians(23.44)
    sin_t = math.sin(tilt)
    cos_t = math.cos(tilt)
    p_np = (0.375 * sin_t, c_y + 0.375 * cos_t, 0.0)
    p_sp = (-0.375 * sin_t, c_y - 0.375 * cos_t, 0.0)
    b.add_cylinder_between(1, p_sp, p_np, 0.015, 8, C_BRASS_GOLD)
    b.add_prism_y(1, p_np[0], p_np[2], 0.026, 0.010, p_np[1], p_np[1] + 0.035, 10, C_BRASS_GOLD, cap_top=True)
    b.add_prism_y(1, p_sp[0], p_sp[2], 0.026, 0.010, p_sp[1] - 0.035, p_sp[1], 10, C_BRASS_GOLD, cap_bottom=True)

    def globe_color(lat, lon):
        if lat < -62:
            return C_GLOBE_WHITE
        if lat > 72:
            return C_GLOBE_WHITE
        if abs(lat) < 3.5:
            return C_BRASS_GOLD
        if -10 <= lon <= 145 and 10 <= lat <= 70:
            return C_GLOBE_GREEN if lat > 28 else C_GLOBE_SAVANNA
        if -18 <= lon <= 50 and -35 <= lat < 10:
            return C_GLOBE_SAVANNA if lon > 20 and lat < 0 else C_GLOBE_GREEN
        if -135 <= lon <= -35 and -55 <= lat <= 70:
            return C_GLOBE_GREEN if (lat > 35 or lat < 0) else C_GLOBE_SAVANNA
        if 112 <= lon <= 155 and -42 <= lat <= -10:
            return C_GLOBE_SAVANNA
        return C_GLOBE_OCEAN

    b.add_sphere(2, 0.0, c_y, 0.0, 0.355, 14, 24, globe_color)

    materials = [
        {"name": "GlobeBaseWood", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.05, "roughnessFactor": 0.65}},
        {"name": "GlobeBrassMeridian", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.65, "roughnessFactor": 0.30}},
        {"name": "GlobeSurfaceMap", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.08, "roughnessFactor": 0.42}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.geography_globe",
        "colorTreatment": "Vibrant maritime blue oceans with green/savanna continents, white polar caps, polished brass meridian and turned mahogany wood base",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 2: TRIPOD TELESCOPE (삼각대 망원경)
# Target: floor ~0.9 x 0.9, height 1.6
# ==============================================================================
def build_telescope(out_dir):
    b = MeshBuilder()
    mid = "telescope"
    kname = "삼각대 망원경"
    ename = "Tripod Telescope"
    asset_id = "ew3d-prop-edu-telescope-001"

    # Tripod feet at Y=0.0:
    collar_y = 0.98
    feet = [
        ( 0.415, 0.0,  0.220),
        (-0.415, 0.0,  0.220),
        ( 0.000, 0.0, -0.415),
    ]

    for fx, fy, fz in feet:
        b.add_prism_y(1, fx, fz, 0.035, 0.035, 0.0, 0.06, 8, C_BRASS_GOLD, cap_top=True, cap_bottom=True)
        p_bot = (fx, 0.06, fz)
        p_top = (fx * 0.14, collar_y, fz * 0.14)
        b.add_cylinder_between(1, p_bot, p_top, 0.026, 8, C_WOOD_WALNUT, cap0=False, cap1=False)

    # Triangular accessory spreader tray at Y=0.375
    t_y = 0.375
    t_pts = [(fx * 0.58, t_y, fz * 0.58) for fx, fy, fz in feet]
    b.add_tri(1, t_pts[0], t_pts[1], t_pts[2], C_WOOD_WALNUT)
    b.add_tri(1, t_pts[0], t_pts[2], t_pts[1], C_WOOD_WALNUT_DK)
    for i in range(3):
        ni = (i + 1) % 3
        b.add_cylinder_between(1, t_pts[i], t_pts[ni], 0.012, 6, C_BRASS_GOLD)

    # Azimuth Hub (Y=0.98 to 1.06)
    b.add_prism_y(1, 0.0, 0.0, 0.082, 0.082, 0.98, 1.06, 12, C_BRASS_GOLD, cap_top=True)

    # Alt-Azimuth fork arms (Y=1.06 to 1.20)
    b.add_box(1, -0.12, 1.06, -0.04, -0.08, 1.21, 0.04, C_BRASS_GOLD)
    b.add_box(1,  0.08, 1.06, -0.04,  0.12, 1.21, 0.04, C_BRASS_GOLD)
    b.add_prism_x(1, 0.125, 0.155, 1.18, 0.0, 0.038, 10, C_BRASS_GOLD, col_end=C_BRASS_LIGHT)
    b.add_prism_x(1, -0.145, -0.125, 1.18, 0.0, 0.028, 10, C_BRASS_GOLD)

    # Telescope Tube Assembly:
    # Center pivot at (0, 1.18, 0.0)
    # Elevation angle = 42.15°
    elev = math.radians(42.15)
    se, ce = math.sin(elev), math.cos(elev)
    p_piv = (0.0, 1.18, 0.0)
    r_tube = 0.082
    r_dew = 0.095

    # Main barrel from t = -0.26 to +0.32
    p_rear = (p_piv[0], p_piv[1] - 0.26 * se, p_piv[2] - 0.26 * ce)
    p_front = (p_piv[0], p_piv[1] + 0.32 * se, p_piv[2] + 0.32 * ce)
    b.add_cylinder_between(0, p_rear, p_front, r_tube, 16, C_TELESCOPE_NAVY, cap1=False)

    # Brass decorative rings
    p_ring1 = (p_piv[0], p_piv[1] - 0.08 * se, p_piv[2] - 0.08 * ce)
    p_ring2 = (p_piv[0], p_piv[1] + 0.08 * se, p_piv[2] + 0.08 * ce)
    b.add_cylinder_between(1, (p_ring1[0], p_ring1[1] - 0.015 * se, p_ring1[2] - 0.015 * ce),
                           (p_ring1[0], p_ring1[1] + 0.015 * se, p_ring1[2] + 0.015 * ce), r_tube + 0.010, 16, C_BRASS_GOLD)
    b.add_cylinder_between(1, (p_ring2[0], p_ring2[1] - 0.015 * se, p_ring2[2] - 0.015 * ce),
                           (p_ring2[0], p_ring2[1] + 0.015 * se, p_ring2[2] + 0.015 * ce), r_tube + 0.010, 16, C_BRASS_GOLD)

    # Dew shield reaches exactly Y = 1.6000 and Z = 0.4500!
    t_dew = 0.5186
    p_dew_end = (p_piv[0], p_piv[1] + t_dew * se, p_piv[2] + t_dew * ce)
    b.add_cylinder_between(0, p_front, p_dew_end, r_dew, 16, C_TELESCOPE_DEEP, cap0=False)
    b.add_cylinder_between(1, (p_dew_end[0], p_dew_end[1] - 0.02 * se, p_dew_end[2] - 0.02 * ce),
                           p_dew_end, r_dew + 0.002, 16, C_BRASS_GOLD, cap1=True)

    # Objective lens
    p_lens = (p_piv[0], p_piv[1] + 0.35 * se, p_piv[2] + 0.35 * ce)
    b.add_cylinder_between(2, p_lens, (p_lens[0], p_lens[1] + 0.015 * se, p_lens[2] + 0.015 * ce), r_tube - 0.006, 14, C_OPTICS_CYAN, cap0=True, cap1=True)

    # Rear focuser & diagonal
    p_draw_end = (p_piv[0], p_piv[1] - 0.35 * se, p_piv[2] - 0.35 * ce)
    b.add_cylinder_between(1, p_rear, p_draw_end, 0.045, 12, C_BRASS_GOLD)
    b.add_prism_x(1, -0.075, 0.075, p_draw_end[1] + 0.03 * se, p_draw_end[2] + 0.03 * ce, 0.024, 8, C_BRASS_GOLD)
    b.add_box(1, -0.038, p_draw_end[1] - 0.038, p_draw_end[2] - 0.038, 0.038, p_draw_end[1] + 0.038, p_draw_end[2] + 0.038, C_IRON_CHARCOAL)

    # Eyepiece
    p_eye_base = (p_draw_end[0], p_draw_end[1] + 0.038, p_draw_end[2])
    p_eye_top = (p_draw_end[0], p_draw_end[1] + 0.10, p_draw_end[2])
    b.add_cylinder_between(2, p_eye_base, p_eye_top, 0.022, 10, C_CHROME_SILVER)
    b.add_cylinder_between(0, p_eye_top, (p_eye_top[0], p_eye_top[1] + 0.020, p_eye_top[2]), 0.025, 10, C_RUBBER_BLACK, cap1=True)

    # Finder scope
    p_find_piv = (0.0, p_piv[1] + r_tube + 0.052, p_piv[2])
    b.add_box(1, -0.012, p_piv[1] + r_tube - 0.01, -0.10, 0.012, p_find_piv[1], -0.08, C_BRASS_GOLD)
    b.add_box(1, -0.012, p_piv[1] + r_tube - 0.01,  0.08, 0.012, p_find_piv[1],  0.10, C_BRASS_GOLD)
    p_fs_rear = (0.0, p_find_piv[1] - 0.16 * se, p_find_piv[2] - 0.16 * ce)
    p_fs_front = (0.0, p_find_piv[1] + 0.16 * se, p_find_piv[2] + 0.16 * ce)
    b.add_cylinder_between(0, p_fs_rear, p_fs_front, 0.022, 10, C_TELESCOPE_NAVY)
    b.add_cylinder_between(2, p_fs_front, (p_fs_front[0], p_fs_front[1] + 0.015 * se, p_fs_front[2] + 0.015 * ce), 0.024, 10, C_OPTICS_CYAN, cap1=True)

    materials = [
        {"name": "TelescopeTubeEnamel", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.15, "roughnessFactor": 0.36}},
        {"name": "TelescopeWoodAndBrass", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.50, "roughnessFactor": 0.42}},
        {"name": "TelescopeOpticsGlass", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.35, "roughnessFactor": 0.12}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.astronomy_telescope",
        "colorTreatment": "Midnight royal navy optical tube, polished brass alt-azimuth mount, walnut tripod legs with brass shoes, and cyan anti-reflective coated objective lens",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 3: MICROSCOPE (현미경)
# Target: floor ~0.65 x 0.55, height 0.9
# ==============================================================================
def build_microscope(out_dir):
    b = MeshBuilder()
    mid = "microscope"
    kname = "현미경"
    ename = "Student Microscope"
    asset_id = "ew3d-prop-edu-microscope-001"

    # Base at Y=0.015 to 0.075, resting on 4 rubber feet at Y=0.0 to 0.015
    for fx, fz in [(-0.29, 0.24), (0.29, 0.24), (-0.20, -0.24), (0.20, -0.24)]:
        b.add_prism_y(0, fx, fz, 0.028, 0.028, 0.0, 0.015, 8, C_RUBBER_BLACK, cap_top=False, cap_bottom=True)

    b.add_box(0, -0.24, 0.015, -0.275, 0.24, 0.075, -0.10, C_IRON_CHARCOAL, skip_faces=("bottom",))
    b.add_box(0, -0.325, 0.015, -0.10, -0.165, 0.075, 0.275, C_IRON_CHARCOAL, skip_faces=("bottom",))
    b.add_box(0,  0.165, 0.015, -0.10,  0.325, 0.075, 0.275, C_IRON_CHARCOAL, skip_faces=("bottom",))

    # Upright pillar & pivot hinge (Y=0.075 to 0.38, Z=-0.16)
    b.add_box(0, -0.075, 0.075, -0.20, 0.075, 0.38, -0.12, C_IRON_CHARCOAL)
    b.add_prism_x(1, -0.09, 0.09, 0.32, -0.16, 0.028, 10, C_BRASS_GOLD)

    # Substage assembly (Y=0.14 to 0.34, Z=0.02)
    b.add_box(1, -0.015, 0.12, 0.0, 0.015, 0.22, 0.04, C_BRASS_GOLD)
    b.add_prism_x(2, -0.065, 0.065, 0.18, 0.02, 0.052, 12, C_CHROME_SILVER)
    b.add_prism_y(1, 0.0, 0.02, 0.058, 0.058, 0.28, 0.36, 12, C_BRASS_GOLD, cap_bottom=True)

    # Mechanical Stage at Y=0.42 to 0.448
    b.add_box(0, -0.19, 0.42, -0.14, 0.19, 0.448, 0.20, C_STAGE_BLACK)
    b.add_prism_y(2, 0.0, 0.02, 0.035, 0.035, 0.450, 0.453, 12, C_OPTICS_CYAN, cap_top=True)
    b.add_box(1, -0.14, 0.460, -0.02, -0.11, 0.472, 0.12, C_CHROME_SILVER)
    b.add_box(1,  0.11, 0.460, -0.02,  0.14, 0.472, 0.12, C_CHROME_SILVER)

    # Specimen Slide (Y=0.455 to 0.463)
    b.add_box(2, -0.10, 0.455, -0.02, 0.10, 0.463, 0.06, C_GLASS_CLEAR)
    b.add_prism_y(2, 0.0, 0.02, 0.022, 0.022, 0.464, 0.469, 10, C_SPECIMEN_MAG, cap_top=True)

    # One continuous cast support runs from the rear hinge to the eyepiece body.
    b.add_cylinder_between(0, (0.0, 0.30, -0.16), (0.0, 0.74, 0.02),
                           0.065, 12, C_IRON_CHARCOAL, cap0=True, cap1=False)

    # Compact paired focus wheels with restrained dark grips and small metal hubs.
    b.add_prism_x(0, -0.17, -0.055, 0.58, -0.07, 0.040, 12, C_STAGE_BLACK, col_end=C_CHROME_SILVER)
    b.add_prism_x(0,  0.055,  0.17, 0.58, -0.07, 0.040, 12, C_STAGE_BLACK, col_end=C_CHROME_SILVER)

    # Revolving Nosepiece Turret (Y=0.55 to 0.60, Z=0.02)
    b.add_prism_y(1, 0.0, 0.02, 0.075, 0.060, 0.55, 0.60, 14, C_CHROME_SILVER, cap_top=True, cap_bottom=True)
    b.add_prism_y(1, 0.0, 0.02, 0.022, 0.016, 0.47, 0.55, 8, C_CHROME_SILVER, cap_bottom=True)
    b.add_prism_y(0, 0.0, 0.02, 0.023, 0.023, 0.50, 0.52, 8, C_OBJ_RED)
    b.add_cylinder_between(1, (-0.03, 0.55, 0.02), (-0.06, 0.48, 0.02), 0.018, 8, C_CHROME_SILVER, cap1=True)
    b.add_cylinder_between(0, (-0.04, 0.525, 0.02), (-0.05, 0.505, 0.02), 0.019, 8, C_OBJ_YELLOW)
    b.add_cylinder_between(1, (0.03, 0.55, 0.02), (0.06, 0.48, 0.02), 0.018, 8, C_CHROME_SILVER, cap1=True)
    b.add_cylinder_between(0, (0.04, 0.525, 0.02), (0.05, 0.505, 0.02), 0.019, 8, C_OBJ_BLUE)

    # Inclined Viewing Body Tube & Eyepiece (Reaches exactly Y = 0.9000!)
    p_tb_base = (0.0, 0.74, 0.02)
    p_tb_mid = (0.0, 0.835, 0.115)
    b.add_cylinder_between(0, p_tb_base, p_tb_mid, 0.040, 12, C_IRON_CHARCOAL, cap1=False)
    p_oc_top = (0.0, 0.8798, 0.1598)
    b.add_cylinder_between(1, p_tb_mid, p_oc_top, 0.030, 10, C_CHROME_SILVER, cap0=False, cap1=False)
    b.add_cylinder_between(2, (0.0, 0.8748, 0.1548), p_oc_top, 0.028, 10, C_OPTICS_CYAN, cap0=False, cap1=True)

    materials = [
        {"name": "MicroscopeCastBody", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.15, "roughnessFactor": 0.50}},
        {"name": "MicroscopeChromeAndBrass", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.68, "roughnessFactor": 0.28}},
        {"name": "MicroscopeOpticsSpecimen", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.12, "roughnessFactor": 0.14}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.biology_microscope",
        "colorTreatment": "Charcoal cast-iron horseshoe base and limb, satin black mechanical stage, polished brass and chrome focus hardware, revolving triple-lens nosepiece, and stained specimen slide",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 4: ATOMIC MODEL EXHIBIT (원자 모형 전시물)
# Target: floor ~0.9 x 0.9, height 1.45
# ==============================================================================
def build_atomic_model(out_dir):
    b = MeshBuilder()
    mid = "atomicmodel"
    kname = "원자 모형 전시물"
    ename = "Atomic Model Exhibit"
    asset_id = "ew3d-prop-edu-atomicmodel-001"

    # Museum Exhibit Base at Y=0.0
    b.add_prism_y(0, 0.0, 0.0, 0.35, 0.35, 0.0, 0.06, 16, C_IRON_CHARCOAL, col_top=C_IRON_DARK, cap_top=True, cap_bottom=True)
    b.add_prism_y(0, 0.0, 0.0, 0.28, 0.28, 0.06, 0.14, 16, C_IRON_CHARCOAL, col_top=C_IRON_DARK, cap_top=True)
    b.add_prism_y(1, 0.0, 0.0, 0.12, 0.08, 0.14, 0.18, 16, C_BRASS_GOLD, cap_top=True)

    b.add_quad(1, (-0.12, 0.07, 0.283), (0.12, 0.07, 0.283), (0.12, 0.13, 0.283), (-0.12, 0.13, 0.283), C_BRASS_GOLD)
    b.add_quad(0, (-0.04, 0.085, 0.285), (0.04, 0.085, 0.285), (0.04, 0.115, 0.285), (-0.04, 0.115, 0.285), C_IRON_DARK)

    b.add_prism_y(1, 0.0, 0.0, 0.024, 0.024, 0.18, 0.88, 12, C_BRASS_GOLD)

    # Atomic Center at (0.0, 0.90, 0.0)
    c_y = 0.90
    r_nuc = 0.042
    nuc_offsets = [
        ( 0.040,  0.038,  0.035, C_NUCLEUS_RED),
        (-0.042,  0.036, -0.038, C_NUCLEUS_RED),
        ( 0.038, -0.040, -0.036, C_NUCLEUS_RED),
        (-0.035, -0.038,  0.040, C_NUCLEUS_RED),
        ( 0.000,  0.055, -0.010, C_NUCLEUS_RED),
        ( 0.000, -0.055,  0.010, C_NUCLEUS_RED),
        (-0.045,  0.000,  0.042, C_NUCLEUS_BLUE),
        ( 0.045,  0.000, -0.042, C_NUCLEUS_BLUE),
        ( 0.000,  0.040,  0.050, C_NUCLEUS_BLUE),
        ( 0.000, -0.040, -0.050, C_NUCLEUS_BLUE),
        ( 0.050,  0.040,  0.000, C_NUCLEUS_BLUE),
        (-0.050, -0.040,  0.000, C_NUCLEUS_BLUE),
    ]
    for nx, ny, nz, col in nuc_offsets:
        b.add_sphere(2, nx, c_y + ny, nz, r_nuc, 8, 12, col)

    # 3 Orbital Rings calibrated: width exactly 0.900, depth exactly 0.900, height 1.450!
    r_u = 0.438
    r_v = 0.5277
    r_elec = 0.045

    def add_ellipse_orbit(u_vec, v_vec, electrons_t):
        seg = 32
        pts = []
        for i in range(seg):
            th = 2.0 * math.pi * i / seg
            cu = r_u * math.cos(th)
            sv = r_v * math.sin(th)
            px = cu * u_vec[0] + sv * v_vec[0]
            py = c_y + cu * u_vec[1] + sv * v_vec[1]
            pz = cu * u_vec[2] + sv * v_vec[2]
            pts.append((px, py, pz))

        for i in range(seg):
            ni = (i + 1) % seg
            b.add_cylinder_between(1, pts[i], pts[ni], 0.014, 6, C_BRASS_GOLD)

        for t in electrons_t:
            cu = r_u * math.cos(t)
            sv = r_v * math.sin(t)
            ex = cu * u_vec[0] + sv * v_vec[0]
            ey = c_y + cu * u_vec[1] + sv * v_vec[1]
            ez = cu * u_vec[2] + sv * v_vec[2]
            b.add_sphere(2, ex, ey, ez, r_elec, 8, 12, C_ELECTRON_GLOW)

    u1 = (1.0, 0.0, 0.0)
    v1 = (0.0, 0.957, 0.290)
    add_ellipse_orbit(u1, v1, [math.pi * 0.5, math.pi * 1.5])

    u2 = (0.0, 0.0, 1.0)
    v2 = (0.290, 0.957, 0.0)
    add_ellipse_orbit(u2, v2, [math.pi * 0.25, math.pi * 1.25])

    u3 = (0.7071, 0.0, -0.7071)
    v3 = (-0.205, 0.957, -0.205)
    add_ellipse_orbit(u3, v3, [0.0, math.pi])

    materials = [
        {"name": "AtomicExhibitPlinth", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.15, "roughnessFactor": 0.58}},
        {"name": "AtomicOrbitalRings", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.72, "roughnessFactor": 0.26}},
        {"name": "AtomicParticlesEnergy", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.15, "roughnessFactor": 0.30}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.physics_atomic_model",
        "colorTreatment": "Charcoal museum display plinth with brass plaque, central Carbon-12 nucleus with red protons and blue neutrons, 3 polished brass orbital rings, and glowing quantum electrons",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 5: CHEMISTRY FLASK & TEST TUBE SET (실험용 플라스크와 시험관 세트)
# Target: floor with tray ~1.2 x 0.7, height 0.85
# ==============================================================================
def build_flask_set(out_dir):
    b = MeshBuilder()
    mid = "flaskset"
    kname = "실험용 플라스크와 시험관 세트"
    ename = "Chemistry Flask & Test Tube Set"
    asset_id = "ew3d-prop-edu-flaskset-001"

    # Base spill tray: X in [-0.60, 0.60] (1.20), Z in [-0.35, 0.35] (0.70)
    b.add_box(0, -0.60, 0.0, -0.35, 0.60, 0.03, 0.35, C_WOOD_TEAK, skip_faces=("top",))
    b.add_box(0, -0.60, 0.03,  0.32,  0.60, 0.06,  0.35, C_WOOD_TEAK)
    b.add_box(0, -0.60, 0.03, -0.35,  0.60, 0.06, -0.32, C_WOOD_TEAK)
    b.add_box(0, -0.60, 0.03, -0.32, -0.57, 0.06,  0.32, C_WOOD_TEAK)
    b.add_box(0,  0.57, 0.03, -0.32,  0.60, 0.06,  0.32, C_WOOD_TEAK)
    b.add_quad(0, (-0.57, 0.032,  0.32), ( 0.57, 0.032,  0.32),
                  ( 0.57, 0.032, -0.32), (-0.57, 0.032, -0.32), C_TRAY_LINER)

    # 1. Test Tube Rack
    b.add_box(0, 0.12, 0.032, -0.15, 0.15, 0.36, 0.15, C_WOOD_TEAK)
    b.add_box(0, 0.51, 0.032, -0.15, 0.54, 0.36, 0.15, C_WOOD_TEAK)
    b.add_box(0, 0.15, 0.060, -0.12, 0.51, 0.08, 0.12, C_WOOD_TEAK)
    b.add_box(0, 0.15, 0.260, -0.12, 0.51, 0.28, 0.12, C_WOOD_TEAK)

    tt_data = [
        (0.186, C_CHEM_GREEN),
        (0.258, C_CHEM_MAGENTA),
        (0.330, C_CHEM_AMBER),
        (0.402, C_CHEM_CYAN),
        (0.474, C_CHEM_YELLOW),
    ]
    for tx, col in tt_data:
        b.add_prism_y(1, tx, 0.0, 0.026, 0.026, 0.082, 0.52, 10, C_GLASS_CLEAR, col_top=C_CHROME_SILVER, cap_top=True, cap_bottom=True)
        b.add_prism_y(2, tx, 0.0, 0.022, 0.022, 0.085, 0.42, 8, col, col_top=col, cap_top=True)
        b.add_quad(1, (tx - 0.015, 0.32, 0.027), (tx + 0.015, 0.32, 0.027), (tx + 0.015, 0.33, 0.027), (tx - 0.015, 0.33, 0.027), C_RECYCLE_WHITE)

    # 2. Erlenmeyer Flask with a broad body, short neck, and open-looking rim.
    fx, fz = -0.32, -0.06
    b.add_prism_y(1, fx, fz, 0.18, 0.065, 0.034, 0.39, 16, C_GLASS_CLEAR, cap_bottom=True)
    b.add_prism_y(1, fx, fz, 0.065, 0.065, 0.39, 0.52, 14, C_GLASS_CLEAR)
    b.add_prism_y(1, fx, fz, 0.072, 0.072, 0.52, 0.545, 14, C_GLASS_CLEAR)
    b.add_prism_y(2, fx, fz, 0.17, 0.11, 0.038, 0.25, 14, C_CHEM_BLUE, col_top=C_CHEM_CYAN, cap_top=True)
    for gy in [0.12, 0.18, 0.24]:
        b.add_quad(1, (fx - 0.04, gy, fz + 0.14), (fx + 0.04, gy, fz + 0.14), (fx + 0.04, gy + 0.01, fz + 0.14), (fx - 0.04, gy + 0.01, fz + 0.14), C_RECYCLE_WHITE)

    # 3. Spherical Boiling Flask on Cork Ring (Left-front)
    bx, bz = -0.14, 0.18
    b.add_prism_y(0, bx, bz, 0.088, 0.088, 0.035, 0.08, 14, C_CORK_BROWN, cap_top=True)
    b.add_sphere(1, bx, 0.18, bz, 0.11, 10, 16, C_GLASS_CLEAR)
    b.add_prism_y(2, bx, bz, 0.095, 0.085, 0.085, 0.175, 12, C_CHEM_RED, col_top=C_CHEM_RED, cap_top=True)
    b.add_prism_y(1, bx, bz, 0.042, 0.042, 0.28, 0.52, 12, C_GLASS_CLEAR, cap_top=True)

    # 4. Graduated Cylinder (Rear-left)
    cx, cz = -0.44, 0.18
    b.add_prism_y(1, cx, cz, 0.075, 0.075, 0.035, 0.06, 6, C_GLASS_CLEAR, cap_top=True)
    b.add_prism_y(1, cx, cz, 0.042, 0.042, 0.06, 0.72, 12, C_GLASS_CLEAR, cap_top=True)
    b.add_prism_y(2, cx, cz, 0.036, 0.036, 0.065, 0.54, 10, C_CHEM_AMBER, col_top=C_CHEM_AMBER, cap_top=True)
    b.add_cylinder_between(1, (cx - 0.02, 0.08, cz - 0.02), (cx + 0.05, 0.78, cz + 0.05), 0.009, 6, C_GLASS_CLEAR)

    # 5. Dropper Reagent Bottle (Front-center: moved to X=0.04, Z=0.22 to eliminate overlap with flask)
    dx, dz = 0.04, 0.22
    b.add_prism_y(2, dx, dz, 0.044, 0.044, 0.035, 0.18, 12, C_CHEM_AMBER, cap_top=True)
    b.add_prism_y(1, dx, dz, 0.020, 0.020, 0.18, 0.23, 10, C_GLASS_CLEAR)
    b.add_prism_y(0, dx, dz, 0.025, 0.015, 0.23, 0.30, 10, C_RUBBER_BLACK, cap_top=True)

    materials = [
        {"name": "LabTrayAndWood", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.05, "roughnessFactor": 0.65}},
        {"name": "LabGlassware", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.20, "roughnessFactor": 0.10}},
        {"name": "LabChemicalLiquids", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.10, "roughnessFactor": 0.22}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.chemistry_lab_set",
        "colorTreatment": "Teak spill tray with chemical liner, wooden test tube rack with 5 rainbow reagent solutions, short-neck Erlenmeyer flask, round boiling flask on cork ring, and calibrated cylinder",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 6: BOOKSTAND WITH OPEN BOOK (독서대와 펼친 책)
# Target: floor ~0.9 x 0.65, height 1.25
# ==============================================================================
def build_bookstand(out_dir):
    b = MeshBuilder()
    mid = "bookstand"
    kname = "독서대와 펼친 책"
    ename = "Lectern & Open Book"
    asset_id = "ew3d-prop-edu-bookstand-001"

    # Floor base: X in [-0.45, 0.45] (0.90), Z in [-0.325, 0.325] (0.65)
    corners = [
        (-0.410,  0.285),
        ( 0.410,  0.285),
        (-0.410, -0.285),
        ( 0.410, -0.285),
    ]
    for cx, cz in corners:
        b.add_prism_y(1, cx, cz, 0.040, 0.040, 0.0, 0.04, 8, C_BRASS_GOLD, cap_top=True, cap_bottom=True)
        p_foot = (cx, 0.04, cz)
        p_hub = (cx * 0.18, 0.12, cz * 0.18)
        b.add_cylinder_between(0, p_foot, p_hub, 0.038, 8, C_WOOD_OAK)

    b.add_prism_y(0, 0.0, 0.0, 0.16, 0.16, 0.10, 0.16, 16, C_WOOD_OAK, cap_top=True)
    b.add_prism_y(0, 0.0, 0.0, 0.075, 0.065, 0.16, 0.86, 16, C_WOOD_OAK)
    for cy in [0.28, 0.56, 0.82]:
        b.add_prism_y(1, 0.0, 0.0, 0.088, 0.088, cy, cy + 0.03, 14, C_BRASS_GOLD, cap_top=True, cap_bottom=True)

    b.add_prism_y(0, 0.0, 0.0, 0.14, 0.14, 0.86, 0.90, 16, C_WOOD_OAK, cap_top=True)

    # Sloped Reading Desk:
    p_b_bl = (-0.39, 0.89,  0.20)
    p_b_br = ( 0.39, 0.89,  0.20)
    p_b_tr = ( 0.39, 1.06, -0.20)
    p_b_tl = (-0.39, 1.06, -0.20)
    b.add_quad(0, p_b_bl, p_b_br, p_b_tr, p_b_tl, C_WOOD_MAHOG_DK)

    p_t_bl = (-0.39, 0.92,  0.20)
    p_t_br = ( 0.39, 0.92,  0.20)
    p_t_tr = ( 0.39, 1.09, -0.20)
    p_t_tl = (-0.39, 1.09, -0.20)
    b.add_quad(0, p_t_tl, p_t_tr, p_t_br, p_t_bl, C_WOOD_OAK)

    b.add_quad(0, p_b_bl, p_b_tl, p_t_tl, p_t_bl, C_WOOD_MAHOGANY)
    b.add_quad(0, p_b_tr, p_b_br, p_t_br, p_t_tr, C_WOOD_MAHOGANY)
    b.add_quad(0, p_b_tl, p_b_tr, p_t_tr, p_t_tl, C_WOOD_MAHOGANY)
    b.add_quad(0, p_b_br, p_b_bl, p_t_bl, p_t_br, C_WOOD_MAHOGANY)

    b.add_box(1, -0.39, 0.92, 0.19, 0.39, 0.98, 0.22, C_BRASS_GOLD)

    b.add_box(1, -0.38, 0.93, 0.17, 0.38, 0.95, 0.19, C_BOOK_LEATHER)
    b.add_cylinder_between(1, (0.0, 0.935, 0.18), (0.0, 1.13, -0.18), 0.035, 10, C_BOOK_LEATHER)

    p_lp_bl = (-0.36, 0.95,  0.18)
    p_lp_br = (-0.02, 0.94,  0.18)
    p_lp_tr = (-0.02, 1.13, -0.18)
    p_lp_tl = (-0.36, 1.15, -0.18)
    b.add_quad(2, p_lp_tl, p_lp_tr, p_lp_br, p_lp_bl, C_BOOK_PARCHMENT)

    p_rp_bl = ( 0.02, 0.94,  0.18)
    p_rp_br = ( 0.36, 0.95,  0.18)
    p_rp_tr = ( 0.36, 1.15, -0.18)
    p_rp_tl = ( 0.02, 1.13, -0.18)
    b.add_quad(2, p_rp_tl, p_rp_tr, p_rp_br, p_rp_bl, C_BOOK_PARCHMENT)

    b.add_quad(2, (-0.36, 0.92, 0.18), (-0.36, 0.92, -0.18), p_lp_tl, p_lp_bl, C_BOOK_PARCHMENT)
    b.add_quad(2, ( 0.36, 0.92, -0.18), ( 0.36, 0.92, 0.18), p_rp_br, p_rp_tr, C_BOOK_PARCHMENT)

    b.add_prism_y(2, -0.19, 0.0, 0.045, 0.045, 1.045, 1.050, 12, C_BOOK_DIAG_SUN, cap_top=True)
    b.add_ring(2, -0.19, 1.048, 0.0, 0.085, 0.005, 16, 4, C_BOOK_DIAG_BLUE)

    for py, pz in [(1.09, -0.12), (1.06, -0.06), (1.03, 0.0), (1.00, 0.06), (0.97, 0.12)]:
        b.add_quad(2, (0.07, py, pz), (0.32, py, pz), (0.32, py + 0.012, pz), (0.07, py + 0.012, pz), C_BOOK_TEXT_NAVY)

    # Top crest reaches exactly Y = 1.2500! Wood headpiece stops at Y = 1.21, brass finial goes from 1.21 to 1.25
    b.add_prism_y(0, 0.0, -0.21, 0.08, 0.03, 1.09, 1.21, 12, C_WOOD_OAK, cap_top=False)
    b.add_prism_y(1, 0.0, -0.21, 0.028, 0.006, 1.21, 1.25, 10, C_BRASS_GOLD, cap_top=True)

    b.add_quad(1, (-0.02, 1.13, -0.18), (0.02, 1.13, -0.18), (0.02, 0.94, 0.18), (-0.02, 0.94, 0.18), C_BOOK_RIBBON)
    b.add_quad(1, (-0.02, 0.94, 0.18), (0.02, 0.94, 0.18), (0.02, 0.84, 0.23), (-0.02, 0.84, 0.23), C_BOOK_RIBBON)
    b.add_box(1, -0.28, 0.94, 0.15, -0.26, 0.97, 0.20, C_BRASS_GOLD)
    b.add_box(1,  0.26, 0.94, 0.15,  0.28, 0.97, 0.20, C_BRASS_GOLD)

    materials = [
        {"name": "LecternOakWood", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.05, "roughnessFactor": 0.62}},
        {"name": "BookLeatherAndBrass", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.45, "roughnessFactor": 0.38}},
        {"name": "BookParchmentPages", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.02, "roughnessFactor": 0.72}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.literature_bookstand",
        "colorTreatment": "Carved oak wooden lectern with turned baluster column and brass foot shoes, open encyclopedic tome with burgundy leather binding, parchment pages with solar system diagrams, and red silk bookmark ribbon",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 7: SOLAR ENERGY EDUCATIONAL EXHIBIT (태양광 에너지 학습 전시물)
# Target: floor ~1.45 x 1.0, height 1.1
# ==============================================================================
def build_solar_exhibit(out_dir):
    b = MeshBuilder()
    mid = "solarexhibit"
    kname = "태양광 에너지 학습 전시물"
    ename = "Solar Energy Learning Exhibit"
    asset_id = "ew3d-prop-edu-solarexhibit-001"

    # Base Frame: X in [-0.725, 0.725] (1.45), Z in [-0.50, 0.50] (1.00)
    feet = [
        (-0.687,  0.462),
        ( 0.687,  0.462),
        (-0.687, -0.462),
        ( 0.687, -0.462),
    ]
    for fx, fz in feet:
        b.add_prism_y(0, fx, fz, 0.038, 0.038, 0.0, 0.04, 8, C_RUBBER_BLACK, cap_bottom=True)

    b.add_cylinder_between(0, (-0.687, 0.06,  0.462), ( 0.687, 0.06,  0.462), 0.022, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, (-0.687, 0.06, -0.462), ( 0.687, 0.06, -0.462), 0.022, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, (-0.687, 0.06, -0.462), (-0.687, 0.06,  0.462), 0.022, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, ( 0.687, 0.06, -0.462), ( 0.687, 0.06,  0.462), 0.022, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, ( 0.08, 0.06, -0.462), ( 0.08, 0.06,  0.462), 0.022, 8, C_STEEL_SLATE)

    # 1. Photovoltaic Solar Panel
    b.add_cylinder_between(0, (-0.65, 0.06,  0.36), (-0.65, 0.38,  0.36), 0.025, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, ( 0.06, 0.06,  0.36), ( 0.06, 0.38,  0.36), 0.025, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, (-0.65, 0.06, -0.42), (-0.65, 0.86, -0.42), 0.025, 8, C_STEEL_SLATE)
    b.add_cylinder_between(0, ( 0.06, 0.06, -0.42), ( 0.06, 0.86, -0.42), 0.025, 8, C_STEEL_SLATE)

    p_fl = (-0.67, 0.38,  0.38)
    p_fr = ( 0.09, 0.38,  0.38)
    p_br = ( 0.09, 0.86, -0.44)
    p_bl = (-0.67, 0.86, -0.44)
    b.add_quad(0, p_fl, p_fr, p_br, p_bl, C_CHROME_DARK)

    p_c_fl = (-0.65, 0.395,  0.36)
    p_c_fr = ( 0.07, 0.395,  0.36)
    p_c_br = ( 0.07, 0.875, -0.42)
    p_c_bl = (-0.65, 0.875, -0.42)
    # Winding follows the panel's visible upper face so viewers show the intended navy surface.
    b.add_quad(1, p_c_fl, p_c_fr, p_c_br, p_c_bl, C_SOLAR_PV_BLUE)

    p_m0 = (-0.29, 0.40,  0.36)
    p_m1 = (-0.29, 0.88, -0.42)
    b.add_cylinder_between(1, p_m0, p_m1, 0.008, 6, C_SOLAR_BUSBAR)
    for f in [0.33, 0.66]:
        y_b = 0.395 + f * (0.875 - 0.395)
        z_b = 0.36 + f * (-0.42 - 0.36)
        b.add_cylinder_between(1, (-0.65, y_b + 0.005, z_b), (0.07, y_b + 0.005, z_b), 0.006, 6, C_SOLAR_BUSBAR)

    # 2. Wind Turbine Demonstrator (Reaches exactly Y = 1.1000!)
    tx, tz = 0.44, 0.0
    b.add_prism_y(0, tx, tz, 0.045, 0.030, 0.06, 0.88, 12, C_CHROME_SILVER, cap_top=True)
    b.add_prism_z(0, tx, 0.88, -0.09, 0.088, 0.040, 10, C_IRON_CHARCOAL, col_end=C_CHROME_SILVER, cap_front=True)

    b.add_sphere(2, tx, 0.88, 0.098, 0.035, 8, 12, C_TURBINE_YELLOW)
    # Blade 1 (Vertical, reaches exactly Y = 1.1000!)
    b.add_quad(2, (tx - 0.024, 0.88, 0.096), (tx + 0.024, 0.88, 0.096), (tx + 0.012, 1.10, 0.096), (tx - 0.012, 1.10, 0.096), C_TURBINE_YELLOW)
    th2 = math.radians(210)
    dx2, dy2 = 0.22 * math.cos(th2), 0.22 * math.sin(th2)
    b.add_quad(2, (tx, 0.88, 0.096), (tx + dx2, 0.88 + dy2, 0.096), (tx + dx2 - 0.02, 0.88 + dy2 + 0.02, 0.096), (tx - 0.02, 0.88 + 0.02, 0.096), C_TURBINE_YELLOW)
    th3 = math.radians(330)
    dx3, dy3 = 0.22 * math.cos(th3), 0.22 * math.sin(th3)
    b.add_quad(2, (tx, 0.88, 0.096), (tx + dx3, 0.88 + dy3, 0.096), (tx + dx3 + 0.02, 0.88 + dy3 + 0.02, 0.096), (tx + 0.02, 0.88 + 0.02, 0.096), C_TURBINE_YELLOW)

    # 3. Interactive Educational Console
    b.add_box(0, 0.16, 0.06, 0.20, 0.67, 0.42, 0.45, C_STEEL_SLATE)
    p_dp_bl = (0.17, 0.42, 0.45)
    p_dp_br = (0.66, 0.42, 0.45)
    p_dp_tr = (0.66, 0.48, 0.22)
    p_dp_tl = (0.17, 0.48, 0.22)
    b.add_quad(0, p_dp_bl, p_dp_br, p_dp_tr, p_dp_tl, C_IRON_CHARCOAL)

    b.add_prism_y(2, 0.30, 0.33, 0.075, 0.075, 0.452, 0.462, 12, C_RECYCLE_WHITE, cap_top=True)
    b.add_quad(2, (0.28, 0.463, 0.32), (0.34, 0.463, 0.32), (0.33, 0.463, 0.29), (0.29, 0.463, 0.29), C_LED_GREEN)
    b.add_cylinder_between(2, (0.30, 0.463, 0.33), (0.32, 0.466, 0.28), 0.005, 4, C_CABLE_RED)

    for i in range(5):
        lx = 0.42 + i * 0.045
        b.add_box(2, lx, 0.455, 0.34, lx + 0.035, 0.465, 0.37, C_LED_GREEN)

    b.add_prism_y(2, 0.54, 0.26, 0.040, 0.040, 0.465, 0.472, 10, C_TURBINE_YELLOW, cap_top=True)
    b.add_box(1, 0.42, 0.455, 0.26, 0.46, 0.485, 0.29, C_BRASS_GOLD)

    b.add_cylinder_between(0, (0.08, 0.40, 0.30), (0.16, 0.38, 0.30), 0.012, 6, C_CABLE_RED)
    b.add_cylinder_between(0, (0.08, 0.36, 0.30), (0.16, 0.34, 0.30), 0.012, 6, C_CABLE_BLACK)
    b.add_cylinder_between(0, (0.44, 0.42, 0.20), (tx, 0.20, 0.0), 0.012, 6, C_CABLE_RED)

    materials = [
        {"name": "ExhibitChassisSteel", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.40, "roughnessFactor": 0.52}},
        {"name": "SolarPhotovoltaic", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.30, "roughnessFactor": 0.18}},
        {"name": "ExhibitDemonstrator", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.10, "roughnessFactor": 0.40}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.clean_energy_solar",
        "colorTreatment": "Industrial slate chassis, tilted monocrystalline blue photovoltaic solar array with silver busbars, miniature yellow 3-blade wind turbine demonstrator, and control console with LED power bar",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MODEL 8: RECYCLING BIN SET (재활용 분리수거함 세트)
# Target: floor ~1.8 x 0.7, height 1.1
# ==============================================================================
def build_recycle_bins(out_dir):
    b = MeshBuilder()
    mid = "recyclebins"
    kname = "재활용 분리수거함 세트"
    ename = "4-Stream Recycling Station"
    asset_id = "ew3d-prop-edu-recyclebins-001"

    # Base Frame: X in [-0.90, 0.90] (1.80), Z in [-0.35, 0.35] (0.70)
    foot_pts = [
        (-0.85, -0.308), ( 0.0, -0.308), ( 0.85, -0.308),
        (-0.85,  0.308), ( 0.0,  0.308), ( 0.85,  0.308),
    ]
    for fx, fz in foot_pts:
        b.add_prism_y(1, fx, fz, 0.042, 0.042, 0.0, 0.02, 8, C_IRON_CHARCOAL, cap_bottom=True)

    b.add_box(1, -0.90, 0.02, -0.33, 0.90, 0.10, 0.33, C_IRON_CHARCOAL, skip_faces=("bottom",))
    b.add_box(1, -0.89, 0.02,  0.33, 0.89, 0.14, 0.345, C_CHROME_SILVER)

    bins_data = [
        (-0.66, C_RECYCLE_BLUE,   "paper"),
        (-0.22, C_RECYCLE_YELLOW, "plastic"),
        ( 0.22, C_RECYCLE_GREEN,  "canglass"),
        ( 0.66, C_RECYCLE_RED,    "trash"),
    ]

    for cx, col, btype in bins_data:
        x0, x1 = cx - 0.205, cx + 0.205
        z0, z1 = -0.31, 0.31
        b.add_box(0, x0, 0.10, z0, x1, 0.86, z1, col, skip_faces=("top",))
        b.add_box(1, cx + 0.14, 0.44, z1, cx + 0.16, 0.54, z1 + 0.025, C_CHROME_SILVER)
        b.add_prism_z(1, cx + 0.15, 0.80, z1, z1 + 0.018, 0.014, 8, C_CHROME_SILVER)

        # 3D Embossed Recycling Möbius Loop (inset from z1 to avoid coplanar overlap)
        rc_y = 0.72
        b.add_prism_z(0, cx, rc_y, z1 + 0.003, z1 + 0.015, 0.045, 3, C_RECYCLE_WHITE, cap_front=True)
        b.add_prism_z(0, cx, rc_y, z1 + 0.005, z1 + 0.018, 0.020, 8, col, cap_front=True)

        # 3D Category Symbol
        sym_y = 0.36
        if btype == "paper":
            b.add_box(0, cx - 0.065, sym_y - 0.05, z1 + 0.003, cx + 0.065, sym_y + 0.05, z1 + 0.015, C_RECYCLE_WHITE)
            b.add_box(0, cx - 0.045, sym_y - 0.03, z1 + 0.016, cx + 0.045, sym_y + 0.03, z1 + 0.019, col)
        elif btype == "plastic":
            b.add_box(0, cx - 0.035, sym_y - 0.06, z1 + 0.003, cx + 0.035, sym_y + 0.03, z1 + 0.015, C_RECYCLE_WHITE)
            b.add_box(0, cx - 0.018, sym_y + 0.03, z1 + 0.003, cx + 0.018, sym_y + 0.06, z1 + 0.015, C_RECYCLE_WHITE)
        elif btype == "canglass":
            b.add_box(0, cx - 0.038, sym_y - 0.06, z1 + 0.003, cx + 0.038, sym_y + 0.06, z1 + 0.015, C_RECYCLE_WHITE)
            b.add_prism_z(0, cx, sym_y, z1 + 0.005, z1 + 0.018, 0.022, 10, col, cap_front=True)
        else:
            b.add_prism_y(0, cx, z1 - 0.015, 0.045, 0.030, sym_y - 0.06, sym_y + 0.05, 8, C_RECYCLE_WHITE, cap_top=True)

        # Sloped Rain Canopy Hood (Y reaches exactly 1.1000!)
        p_h_fl = (x0 - 0.01, 0.94,  0.345)
        p_h_fr = (x1 + 0.01, 0.94,  0.345)
        p_h_br = (x1 + 0.01, 1.10, -0.345)
        p_h_bl = (x0 - 0.01, 1.10, -0.345)
        b.add_quad(1, p_h_bl, p_h_br, p_h_fr, p_h_fl, C_IRON_CHARCOAL)
        b.add_quad(1, (x0 - 0.01, 0.86, -0.345), (x0 - 0.01, 0.86,  0.345), p_h_fl, p_h_bl, C_IRON_DARK)
        b.add_quad(1, (x1 + 0.01, 0.86,  0.345), (x1 + 0.01, 0.86, -0.345), p_h_br, p_h_fr, C_IRON_DARK)

        # Apertures
        if btype == "paper":
            b.add_box(2, cx - 0.13, 0.88, 0.12, cx + 0.13, 0.93, 0.32, C_IRON_DARK)
        elif btype == "plastic":
            b.add_prism_y(2, cx, 0.16, 0.065, 0.065, 0.88, 0.96, 12, C_IRON_DARK, cap_top=True)
        elif btype == "canglass":
            b.add_prism_y(2, cx - 0.07, 0.16, 0.045, 0.045, 0.88, 0.96, 10, C_IRON_DARK, cap_top=True)
            b.add_prism_y(2, cx + 0.07, 0.16, 0.045, 0.045, 0.88, 0.96, 10, C_IRON_DARK, cap_top=True)
        else:
            b.add_box(1, cx - 0.12, 0.88, 0.12, cx + 0.12, 0.98, 0.30, C_CHROME_SILVER)

    materials = [
        {"name": "RecycleBinsPowderCoat", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.08, "roughnessFactor": 0.50}},
        {"name": "RecycleBinsStainlessFrame", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.55, "roughnessFactor": 0.35}},
        {"name": "RecycleBinsChutesLids", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.05, "roughnessFactor": 0.75}},
    ]

    meta = {
        "assetId": asset_id,
        "koreanName": kname,
        "englishName": ename,
        "category": "prop.education.recycling_waste_bins",
        "colorTreatment": "Anthracite steel framing with stainless kickplates, 4 vivid color-coded sorting bins (blue paper, yellow plastic, green can/glass, red general waste) with 3D recycling loop and category symbol embossing",
    }
    return b, mid, kname, ename, meta, materials


# ==============================================================================
# MAIN BATCH EXECUTION & VERIFICATION
# ==============================================================================
BUILDERS = [
    build_globe,
    build_telescope,
    build_microscope,
    build_atomic_model,
    build_flask_set,
    build_bookstand,
    build_solar_exhibit,
    build_recycle_bins,
]

if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    print("=" * 90)
    print("EduWorld Educational Props 8-Piece Set Authoring & Rendering")
    print("=" * 90)

    summary = []
    for fn in BUILDERS:
        builder, mid, kname, ename, meta, mats = fn(OUT_DIR)
        glb_filename = f"ew3d-prop-edu-{mid}-001-v1.glb"
        png_filename = f"ew3d-prop-edu-{mid}-001-v1-preview.png"
        glb_path = os.path.join(OUT_DIR, glb_filename)
        png_path = os.path.join(OUT_DIR, png_filename)

        overlaps = check_coplanar_overlaps(builder, prec=3, verbose=False)

        meta_res, glb_sz = export_glb(builder, glb_path, meta, mats)
        render_preview(builder, png_path)
        png_sz = os.path.getsize(png_path)

        dims = meta_res["nominalDimensionsGameUnits"]
        bbox = meta_res["boundingBoxGameUnits"]

        summary.append({
            "mid": mid,
            "kname": kname,
            "ename": ename,
            "glb": glb_filename,
            "png": png_filename,
            "glb_size": glb_sz,
            "png_size": png_sz,
            "tris": meta_res["triangleCount"],
            "verts": meta_res["vertexCount"],
            "dims": dims,
            "bbox": bbox,
            "mats": len(mats),
            "overlaps": overlaps,
        })

        print(f"[SUCCESS] {kname:<16} | GLB: {glb_filename} ({glb_sz:,} B) | PNG: {png_filename} ({png_sz:,} B) | Tris: {meta_res['triangleCount']} | Dims: {dims['width']} x {dims['depth']} x {dims['height']} | Overlaps: {overlaps}")

    print("\n" + "=" * 90)
    print("Summary Table:")
    print("=" * 90)
    print(f"{'Asset ID':<20} | {'Name':<14} | {'GLB':<32} | {'Tris':<6} | {'Dimensions (WxDxH)':<22} | {'Overlaps'}")
    print("-" * 115)
    for s in summary:
        w_d_h = f"{s['dims']['width']} x {s['dims']['depth']} x {s['dims']['height']}"
        print(f"{s['mid']:<20} | {s['kname']:<14} | {s['glb']:<32} | {s['tris']:<6} | {w_d_h:<22} | {s['overlaps']}")
