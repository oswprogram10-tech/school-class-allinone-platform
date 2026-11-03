"""Author the 19 educational props requested in chat, with three structural variants.

Run from this workspace with Python 3 + numpy + Pillow. No downloaded models,
images, fonts, or external render services are needed. All previews rasterize
the same triangles written to GLB, using a depth buffer.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from asset_paths import collection

from build_educational_props import MeshBuilder, export_glb, hex_to_lin_rgba

ROOT = Path(__file__).resolve().parents[1]
OUT = collection("educational-props")
TAU = 2 * math.pi

WHITE = "F4EFE2"
PAPER = "FFF8DF"
NAVY = "344B63"
STEEL = "9CABB7"
DARK = "475565"
RUBBER = "38424A"
BRASS = "DAB66C"
WOOD = "C99863"
RED = "E76D60"
BLUE = "549FD0"
CYAN = "71CCCF"
YELLOW = "F3C95D"
GREEN = "80B798"
PURPLE = "AB92C6"
ORANGE = "EBA568"
PALE = "DFE9E9"
SPECTRUM = [RED, ORANGE, YELLOW, GREEN, BLUE, PURPLE]
PALETTES = [
    {"body": CYAN, "accent": ORANGE, "trim": NAVY},
    {"body": GREEN, "accent": YELLOW, "trim": NAVY},
    {"body": BLUE, "accent": RED, "trim": PURPLE},
]

MATERIALS = [
    {"name": "EduPaintWood", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.03, "roughnessFactor": 0.62}},
    {"name": "EduMetal", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.48, "roughnessFactor": 0.34}},
    {"name": "EduLearningDetails", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.02, "roughnessFactor": 0.43}},
    {"name": "EduClearAcrylic", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 0.13], "metallicFactor": 0, "roughnessFactor": 0.16},
        "alphaMode": "BLEND", "doubleSided": True},
]


def vec(p):
    return np.asarray(p, dtype=float)


def norm(p):
    p = vec(p)
    return p / np.linalg.norm(p)


class Model(MeshBuilder):
    """Small, consistently outward-wound primitive authoring vocabulary."""

    def __init__(self, variant):
        super().__init__()
        self.variant = variant
        self.p = PALETTES[variant]
        self.features = []

    def add_tri(self, mat, p0, p1, p2, col):
        p0, p1, p2 = (tuple(float(q) for q in p) for p in (p0, p1, p2))
        cross = np.cross(vec(p1) - p0, vec(p2) - p0)
        length = float(np.linalg.norm(cross))
        if length < 1e-10:
            return
        self.tris.setdefault(mat, []).append((p0, p1, p2, tuple(cross / length), col))

    def face(self, points, color, mat=0, center=None):
        points = [tuple(p) for p in points]
        if center is not None:
            n = np.cross(vec(points[1]) - points[0], vec(points[2]) - points[0])
            if np.dot(n, np.mean(points, axis=0) - vec(center)) < 0:
                points.reverse()
        c = hex_to_lin_rgba(color)
        for i in range(1, len(points) - 1):
            self.add_tri(mat, points[0], points[i], points[i + 1], c)

    def box(self, center, size, color=WHITE, mat=0):
        p, s = vec(center), vec(size) / 2
        assert np.all(s > 0), (center, size)
        self.add_box(mat, *(p - s), *(p + s), hex_to_lin_rgba(color))

    def beam(self, a, b, width, depth=None, color=STEEL, mat=1):
        a, b = vec(a), vec(b)
        d = b - a
        if np.linalg.norm(d) < 1e-8:
            return
        axis = norm(d)
        ref = (0, 0, 1) if abs(axis[2]) < .95 else (0, 1, 0)
        u = norm(np.cross(axis, ref)) * width / 2
        v = norm(np.cross(axis, u)) * (depth or width) / 2
        rings = [[p - u - v, p + u - v, p + u + v, p - u + v] for p in (a, b)]
        center = (a + b) / 2
        self.face(rings[0], color, mat, center)
        self.face(rings[1], color, mat, center)
        for i in range(4):
            j = (i + 1) % 4
            self.face([rings[0][i], rings[1][i], rings[1][j], rings[0][j]], color, mat, center)

    def cyl(self, a, b, r, color=STEEL, mat=1, sides=12, r1=None):
        a, b = vec(a), vec(b)
        if np.linalg.norm(b - a) < 1e-8:
            return
        d = norm(b - a)
        ref = (0, 1, 0) if abs(d[1]) < .95 else (1, 0, 0)
        u, v = norm(np.cross(d, ref)), norm(np.cross(d, np.cross(d, ref)))
        r1 = r if r1 is None else r1
        rings = [[p + radius * (math.cos(TAU * i / sides) * u + math.sin(TAU * i / sides) * v)
                  for i in range(sides)] for p, radius in ((a, r), (b, r1))]
        center = (a + b) / 2
        for i in range(sides):
            j = (i + 1) % sides
            self.face([rings[0][i], rings[0][j], rings[1][j], rings[1][i]], color, mat, center)
        for ring, p, radius in zip(rings, (a, b), (r, r1)):
            if radius > 1e-8:
                for i in range(sides):
                    self.face([p, ring[i], ring[(i + 1) % sides]], color, mat, center)

    def sphere(self, center, r, color=YELLOW, mat=2, rings=7, sides=12):
        center = vec(center)
        grid = [[center + r * vec((math.sin(math.pi * k / rings) * math.cos(TAU * j / sides),
                                    math.cos(math.pi * k / rings),
                                    math.sin(math.pi * k / rings) * math.sin(TAU * j / sides)))
                 for j in range(sides)] for k in range(rings + 1)]
        for k in range(rings):
            for j in range(sides):
                q = (j + 1) % sides
                if k == 0:
                    self.face([grid[k][j], grid[k + 1][j], grid[k + 1][q]], color, mat, center)
                elif k == rings - 1:
                    self.face([grid[k][j], grid[k + 1][j], grid[k][q]], color, mat, center)
                else:
                    self.face([grid[k][j], grid[k + 1][j], grid[k + 1][q], grid[k][q]], color, mat, center)

    def line(self, points, radius=.009, color=RED, mat=2, sides=7):
        points = [vec(p) for p in points]
        points = [p for i, p in enumerate(points) if i == 0 or np.linalg.norm(p - points[i - 1]) > 1e-8]
        if len(points) < 2:
            return
        # Continuous tube: shared cross-sections avoid redundant interior caps
        # and keep colored cables/coils connected at every bend.
        rings, previous_u = [], None
        for i, p in enumerate(points):
            tangent = norm(points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)])
            if previous_u is not None:
                u = previous_u - tangent * np.dot(previous_u, tangent)
            else:
                ref = (0, 1, 0) if abs(tangent[1]) < .95 else (1, 0, 0)
                u = np.cross(tangent, ref)
            if np.linalg.norm(u) < 1e-6:
                u = np.cross(tangent, (0, 0, 1) if abs(tangent[2]) < .95 else (1, 0, 0))
            u = norm(u)
            v = norm(np.cross(tangent, u))
            previous_u = u
            rings.append([p + radius * (math.cos(TAU * j / sides) * u + math.sin(TAU * j / sides) * v) for j in range(sides)])
        for i in range(len(points) - 1):
            center = (points[i] + points[i + 1]) / 2
            for j in range(sides):
                k = (j + 1) % sides
                self.face([rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j]], color, mat, center)
        for i in (0, len(points) - 1):
            center = points[1] if i == 0 else points[-2]
            for j in range(sides):
                self.face([points[i], rings[i][j], rings[i][(j + 1) % sides]], color, mat, center)

    def ring(self, center, radius, tube=.012, color=BRASS, axis="z", start=0, end=TAU, segments=32):
        points = []
        for t in np.linspace(start, end, segments + 1):
            xy = (radius * math.cos(t), radius * math.sin(t))
            q = (xy[0], xy[1], 0) if axis == "z" else (xy[0], 0, xy[1])
            points.append(vec(center) + q)
        self.line(points, tube, color, 1)

    def polygon_z(self, xy, z0, z1, color, mat=0):
        """Extrude a star-convex XY polygon; cap each sector, never cap its concave hull."""
        cxy = np.mean(xy, axis=0)
        center = (cxy[0], cxy[1], (z0 + z1) / 2)
        for i, p in enumerate(xy):
            q = xy[(i + 1) % len(xy)]
            self.face([(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)], color, mat, center)
            for z in (z0, z1):
                self.face([(cxy[0], cxy[1], z), (p[0], p[1], z), (q[0], q[1], z)], color, mat, center)

    def prism_y(self, xz, y0, y1, color=PALE, mat=3):
        center2 = np.mean(xz, axis=0)
        center = (center2[0], (y0 + y1) / 2, center2[1])
        for i, p in enumerate(xz):
            q = xz[(i + 1) % len(xz)]
            self.face([(p[0], y0, p[1]), (q[0], y0, q[1]), (q[0], y1, q[1]), (p[0], y1, p[1])], color, mat, center)
        for y in (y0, y1):
            self.face([(p[0], y, p[1]) for p in xz], color, mat, center)
            self.line([(p[0], y, p[1]) for p in xz] + [(xz[0][0], y, xz[0][1])], .005, PALE, 2)
        for p in xz:
            self.cyl((p[0], y0, p[1]), (p[0], y1, p[1]), .005, WHITE, 2, 6)

    def gear(self, x, y, z, pitch_radius, teeth, color, phase=0):
        # Addendum and dedendum are small enough for neighboring teeth to interleave.
        xy = []
        for i in range(teeth * 4):
            r = pitch_radius + (.012 if i % 4 in (1, 2) else -.018)
            a = TAU * i / (teeth * 4) + phase
            xy.append((x + r * math.cos(a), y + r * math.sin(a)))
        self.polygon_z(xy, z - .025, z + .025, color, 1)
        self.cyl((x, y, z - .048), (x, y, z + .045), pitch_radius * .24, BRASS, 1)
        self.cyl((x, y, z + .046), (x, y, z + .053), pitch_radius * .09, DARK, 1)

    def arrow(self, a, b, color=YELLOW, r=.012):
        a, b = vec(a), vec(b)
        d = norm(b - a)
        self.cyl(a, b - d * .045, r, color, 2, 7)
        self.cyl(b - d * .065, b, r * 2.8, color, 2, 8, r1=0)

    def feet(self, width, depth, height=.055):
        for x in (-width / 2 + .055, width / 2 - .055):
            for z in (-depth / 2 + .055, depth / 2 - .055):
                self.box((x, height / 2, z), (.085, height, .085), RUBBER)

    def table(self, width=1, depth=.58, y=.62, color=None):
        color = color or self.p["body"]
        self.feet(width, depth)
        for x in (-width / 2 + .055, width / 2 - .055):
            for z in (-depth / 2 + .055, depth / 2 - .055):
                self.box((x, (y - .03 + .04) / 2, z), (.045, y - .07, .045), NAVY, 1)
        self.box((0, y, 0), (width, .065, depth), color)
        self.box((0, y + .039, 0), (width - .025, .012, depth - .025), PAPER)
        return y + .045

    def wheel(self, x, y, z, r, color=None):
        self.cyl((x, y, z - .03), (x, y, z + .03), r, color or self.p["body"], 1, 20)
        self.ring((x, y, z + .033), r * .78, .01, WHITE)
        self.cyl((x, y, z - .045), (x, y, z + .046), r * .22, BRASS, 1)

    def dial(self, x, y, z, r=.07):
        self.cyl((x, y, z), (x, y, z + .02), r, NAVY, 0, 20)
        self.cyl((x, y, z + .021), (x, y, z + .024), r * .86, PAPER, 2, 20)
        self.line([(x, y, z + .027), (x + r * .45, y + r * .5, z + .027)], .005, RED)

    def button(self, x, y, z, color=RED):
        self.cyl((x, y, z), (x, y + .015, z), .024, color, 2)

    def fit(self, dims):
        pts = np.array([p for ts in self.tris.values() for t in ts for p in t[:3]])
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        # Uniform rescaling preserves physical construction; variants are bounded
        # by their nominal envelope instead of stretching spherical components.
        target = vec((dims[0], dims[2], dims[1]))
        scale = float(np.min(target / (hi - lo)))
        shift = vec(((lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2))
        self.tris = {k: [(*(tuple((vec(p) - shift) * scale) for p in t[:3]), t[3], t[4])
                         for t in ts] for k, ts in self.tris.items()}


def lever(m, v):
    y = m.table(1.1, .58, .46, WOOD if v == 0 else None)
    if v == 0:
        pivot, ends = (0, y + .35, 0), [(-.46, y + .45, 0), (.46, y + .25, 0)]
        m.polygon_z([(-.12, y), (.12, y), (0, y + .37)], -.095, .095, m.p["body"])
    elif v == 1:
        m.box((0, y + .020, 0), (.94, .04, .14), STEEL, 1)
        pivot, ends = (-.13, y + .31, 0), [(-.44, y + .31, 0), (.47, y + .31, 0)]
        m.box((-.13, y + .16, 0), (.13, .29, .17), m.p["body"])
        for x in np.linspace(-.39, .4, 9):
            m.box((x, y + .049, .052), (.008, .007, .028), NAVY, 2)
    else:
        pivot = (0, y + .27, 0)
        ends = [(-.38, y + .43, 0), (.38, y + .08, 0)]
        m.box((0, y + .13, -.045), (.075, .26, .1), m.p["body"])
        m.beam(ends[0], pivot, .05, .10, WOOD, 0)
        m.beam(pivot, ends[1], .05, .10, WOOD, 0)
    if v < 2:
        m.beam(*ends, .055, .12, m.p["accent"], 0)
    m.cyl((pivot[0], pivot[1], -.14), (pivot[0], pivot[1], .14), .035, BRASS)
    for i, p in enumerate(ends):
        p = vec(p)
        if v == 2 and i == 1:
            m.arrow(p + (0, .17, .12), p + (0, .015, .12), RED)
            continue
        bottom = p - (0, .16, 0)
        m.line([p, bottom], .008, NAVY)
        m.cyl(bottom - (0, .045, 0), bottom + (0, .005, 0), .065, BLUE if i == 0 else RED, 2)
    m.features = ["center fulcrum and tilted beam", "sliding fulcrum with unequal arms", "angled bell-crank lever"][v:v + 1]


def pulley(m, v):
    y = m.table(.9, .62, .27)
    top = 1.38
    for x in (-.36, .36):
        m.box((x, (top + y) / 2, -.11), (.055, top - y, .065), m.p["body"])
    m.box((0, top, -.11), (.84, .06, .09), WOOD if v == 0 else NAVY)
    if v == 0:
        cx, cy, r = 0, top - .18, .13
        m.beam((cx, cy, -.13), (cx, top, -.13), .035)
        m.wheel(cx, cy, 0, r)
        rope = [(-r, .67, .043), (-r, cy, .043)]
        rope += [(r * math.cos(t), cy + r * math.sin(t), .043) for t in np.linspace(math.pi, 0, 21)]
        rope += [(r, .86, .043)]
        m.line(rope, .009, ORANGE)
        m.cyl((-r, .52, .043), (-r, .68, .043), .075, BLUE, 2)
        m.box((r, .84, .043), (.11, .025, .045), BRASS, 1)
    elif v == 1:
        r, ty, by = .115, 1.19, .74
        m.beam((r, ty, -.13), (r, top, -.13), .035)
        m.wheel(r, ty, 0, r)
        m.wheel(-.115, by, 0, r, m.p["accent"])
        rope = [(-2 * r, top - .04, .043), (-2 * r, by, .043)]
        rope += [(-r + r * math.cos(t), by + r * math.sin(t), .043) for t in np.linspace(math.pi, TAU, 21)]
        rope += [(0, ty, .043)]
        rope += [(r + r * math.cos(t), ty + r * math.sin(t), .043) for t in np.linspace(math.pi, 0, 21)]
        m.line(rope + [(2 * r, .59, .043)], .009, ORANGE)
        m.line([(-r, by - .04, 0), (-r, .55, 0)], .015, STEEL, 1)
        m.cyl((-r, .42, 0), (-r, .56, 0), .095, BLUE, 2)
        m.box((2 * r, .57, .043), (.1, .024, .05), BRASS, 1)
    else:
        r, cy = .105, 1.18
        for x in (-.22, .22):
            m.beam((x, cy, -.13), (x, top, -.13), .035)
            m.wheel(x, cy, 0, r)
        rope = [(-.325, .64, .043)]
        rope += [(-.22 + r * math.cos(t), cy + r * math.sin(t), .043) for t in np.linspace(math.pi, math.pi / 2, 11)]
        rope += [(.22, cy + r, .043)]
        rope += [(.22 + r * math.cos(t), cy + r * math.sin(t), .043) for t in np.linspace(math.pi / 2, 0, 11)]
        rope += [(.325, .76, .043)]
        m.line(rope, .009, YELLOW)
        m.box((-.325, .57, .043), (.12, .14, .13), BLUE, 2)
        m.box((.325, .69, .043), (.1, .14, .12), RED, 2)
    m.features = [["fixed single pulley", "single suspended load"], ["moving block and upper sheave", "continuous tackle rope"], ["two fixed pulleys", "paired counterweights"]][v]


def inclinedplane(m, v):
    y = m.table(1.2, .65, .20)
    lanes = 2 if v == 1 else 1
    for j in range(lanes):
        z = (j - (lanes - 1) / 2) * .26
        a, b = (-.47, y + .04, z), (.43, y + (.35 if v != 2 else .49), z)
        m.beam(a, b, .045, .24 if lanes == 1 else .20, WOOD if j == 0 else m.p["body"], 0)
        for dz in (-.115, .115) if lanes == 1 else (-.095, .095):
            m.beam(vec(a) + (0, .022, dz), vec(b) + (0, .022, dz), .018, .016, m.p["accent"], 0)
        m.beam((.43, y, z), b, .045, .16, STEEL, 1)
        t = .7 if j == 0 else .43
        pos = vec(a) * (1 - t) + vec(b) * t + (0, .075, 0)
        m.sphere(pos, .057, RED if j == 0 else BLUE)
        if j == 1:
            for t in np.linspace(.15, .85, 11):
                q = vec(a) * (1 - t) + vec(b) * t + (0, .032, 0)
                m.beam(q + (0, 0, -.07), q + (0, 0, .07), .007, .008, NAVY, 2)
    m.box((-.49, y + .055, 0), (.07, .08, .54), m.p["body"])
    if v == 2:
        m.ring((-.44, y + .035, .17), .75, .012, BRASS, start=0, end=.63, segments=20)
        m.line([(.16, y + .03, .17), (.16, y + .35, .17)], .016, STEEL, 1)
    m.features = [["single timber track and catcher"], ["two friction comparison lanes"], ["steeper adjustable ramp and angle arc"]][v]


def pendulum(m, v):
    top = 1.44
    m.feet(1.0, .55)
    for z in (-.22, .22):
        m.box((0, .075, z), (.94, .05, .08), m.p["body"])
        for x in (-.4, .4):
            m.beam((x, .1, z), (x, top, z), .045, color=NAVY)
        m.beam((-.44, top, z), (.44, top, z), .045, color=WOOD if v == 0 else m.p["body"], mat=0)
    if v < 2:
        count = 3 if v == 0 else 7
        for i, x in enumerate(np.linspace(-.3, .3, count)):
            length = .58 + i * (.17 if v == 0 else .055)
            angle = (i - count / 2) * (.06 if v == 0 else .09)
            bob = (x + math.sin(angle) * length, top - math.cos(angle) * length, 0)
            for z in (-.2, .2):
                m.line([(x, top, z), bob], .007, STEEL, 1)
            m.sphere(bob, .063 if v == 0 else .043, SPECTRUM[i % 6])
    else:
        pivot, elbow, bob = (0, top, 0), (-.2, .92, 0), (.12, .46, 0)
        m.beam(pivot, elbow, .04, .05, CYAN, 0)
        m.beam(elbow, bob, .04, .05, ORANGE, 0)
        for p in (pivot, elbow, bob):
            m.cyl(vec(p) - (0, 0, .04), vec(p) + (0, 0, .04), .05, BRASS)
        m.sphere(bob, .08, RED)
    m.features = [["three pendulum lengths"], ["seven-bob pendulum-wave array"], ["articulated double pendulum"]][v]


def newtonscradle(m, v):
    m.box((0, .055, 0), (.9, .11, .48), WOOD if v == 1 else m.p["body"])
    top = .72
    for z in (-.17, .17):
        if v == 1:
            for x in (-.4, .4):
                m.beam((x, .11, z * 1.1), (x * .8, top, z), .035, color=WOOD, mat=0)
        else:
            for x in (-.36, .36):
                m.cyl((x, .11, z), (x, top, z), .022, STEEL)
        m.cyl((-.39, top, z), (.39, top, z), .022, BRASS if v == 2 else STEEL)
    count, r = (7, .043) if v == 1 else (5, .055)
    length = .40
    for i in range(count):
        x = (i - (count - 1) / 2) * 2.015 * r
        angle = .64 if v == 2 and i == count - 1 else 0
        bob = (x + math.sin(angle) * length, top - math.cos(angle) * length, 0)
        for z in (-.17, .17):
            m.line([(x, top, z), bob], .0045, NAVY)
        m.sphere(bob, r, BRASS if v == 2 else STEEL, 1)
    m.features = [["five steel bobs on rectangular frame"], ["seven smaller bobs on timber A-frame"], ["five brass bobs with end ball raised"]][v]


def magneticfield(m, v):
    y = m.table(.95, .62, .40)
    if v == 0:
        for x, c in ((-.16, RED), (.16, BLUE)):
            m.box((x, y + .19, -.02), (.09, .28, .12), c, 2)
        m.box((0, y + .040, -.02), (.32, .08, .12), STEEL, 1)
        for r in (.11, .17, .23):
            pts = [(r * math.cos(t), y + .33 + .55 * r * math.sin(t), .055) for t in np.linspace(0, math.pi, 24)]
            m.line(pts, .006, BRASS, 1)
        for x in (-.16, .16):
            m.box((x, y + .334, -.02), (.096, .028, .126), WHITE, 2)
    elif v == 1:
        m.box((0, y + .025, 0), (.58, .05, .20), PAPER)
        m.box((-.13, y + .10, 0), (.26, .12, .14), RED, 2)
        m.box((.13, y + .10, 0), (.26, .12, .14), BLUE, 2)
        for x, z in ((-.31, .15), (0, .21), (.31, .15), (-.31, -.18), (.31, -.18)):
            m.cyl((x, y + .01, z), (x, y + .043, z), .047, BRASS)
            m.arrow((x - .028, y + .047, z), (x + .028, y + .047, z), RED, .004)
        for z, c in ((-.1, BRASS), (.11, YELLOW)):
            m.line([(-.28, y + .15, z), (-.37, y + .27, z), (0, y + .33, z), (.37, y + .27, z), (.28, y + .15, z)], .006, c)
    else:
        m.cyl((-.31, y + .21, 0), (.24, y + .21, 0), .055, STEEL)
        pts = [(x, y + .21 + .095 * math.sin(t), .095 * math.cos(t)) for x, t in zip(np.linspace(-.25, .18, 201), np.linspace(0, TAU * 11, 201))]
        m.line(pts, .009, ORANGE, 1)
        for x in (-.24, .18):
            m.box((x, y + .07, 0), (.06, .14, .16), m.p["body"])
        m.box((.31, y + .08, .16), (.17, .16, .16), WHITE)
        m.dial(.31, y + .09, .244, .052)
        m.line([(-.25, y + .21, .095), (-.32, y + .02, .22), (.25, y + .02, .22), (.25, y + .12, .16)], .009, RED)
    m.features = [["horseshoe magnet and raised field lines"], ["bar magnet and compass array"], ["copper electromagnet and power supply"]][v]


def circuitboard(m, v):
    y = m.table(1.0, .65, .42)
    battery = (-.30, y + .09, -.13)
    m.box(battery, (.24, .18, .14), m.p["body"])
    for x, c in ((-.39, RED), (-.21, NAVY)):
        m.cyl((x, y + .16, -.13), (x, y + .19, -.13), .018, c, 2)
    lamps = [(.22, -.12)] if v == 0 else [(.10, -.16), (.31, .10)]
    if v == 2:
        lamps = []
        m.box((.22, y + .10, -.05), (.2, .20, .15), WHITE)
        m.cyl((.22, y + .15, -.05), (.22, y + .26, -.05), .027, STEEL)
        m.cyl((.22, y + .25, -.05), (.22, y + .285, -.05), .046, YELLOW, 2)
        for t in (0, TAU / 3, TAU * 2 / 3):
            a = (.22 + .04 * math.cos(t), y + .27, -.05 + .04 * math.sin(t))
            b = (.22 + .16 * math.cos(t + .3), y + .27, -.05 + .16 * math.sin(t + .3))
            m.beam(a, b, .035, .015, YELLOW, 2)
    for x, z in lamps:
        m.cyl((x, y, z), (x, y + .07, z), .06, BRASS)
        m.sphere((x, y + .135, z), .065, PAPER)
    m.box((-.13, y + .025, .17), (.2, .05, .12), NAVY)
    m.beam((-.20, y + .06, .17), (-.07, y + .06, .17), .018, .03, BRASS, 1)
    m.sphere((-.07, y + .06, .17), .023, RED)
    # Explicitly closed series path, or two branches sharing battery terminals.
    m.line([(-.39, y + .19, -.13), (-.44, y + .035, -.13), (-.44, y + .035, .17), (-.20, y + .06, .17)], .009, RED)
    targets = lamps if lamps else [(.22, -.05)]
    for x, z in targets:
        m.line([(-.07, y + .06, .17), (-.015, y + .035, .24), (x - .055, y + .035, .24), (x - .055, y + .035, z)], .009, RED)
        m.line([(x + .055, y + .035, z), (x + .055, y + .035, -.25), (-.21, y + .035, -.25), (-.21, y + .19, -.13)], .009, NAVY)
    m.features = [["closed single-lamp series circuit"], ["two lamp parallel branches"], ["battery-powered fan and knife switch"]][v]


def prismoptics(m, v):
    y = m.table(1.05, .62, .44)
    m.box((-.43, y + .12, 0), (.14, .24, .16), NAVY)
    m.cyl((-.37, y + .14, 0), (-.30, y + .14, 0), .04, BRASS)
    m.line([(-.31, y + .14, 0), (-.12, y + .14, 0)], .017, PAPER)
    if v < 2:
        m.prism_y([(-.15, -.12), (.07, -.12), (-.04, .14)], y + .002, y + .29, CYAN)
        for i, c in enumerate(SPECTRUM):
            dest = (.40 if v == 0 else .32, y + .14, -.13 + i * .052)
            m.line([(.045, y + .14, 0), dest], .008, c)
        if v == 1:
            m.prism_y([(.21, .14), (.43, .14), (.32, -.14)], y + .002, y + .29, CYAN)
            m.line([(.32, y + .14, 0), (.49, y + .14, 0)], .014, PAPER)
        else:
            m.box((.45, y + .17, 0), (.035, .34, .42), WHITE)
            for i, c in enumerate(SPECTRUM):
                for sx in (.428, .472):
                    m.box((sx, y + .15, -.13 + i * .052), (.012, .23, .04), c, 2)
    else:
        m.box((0, y + .14, 0), (.16, .28, .19), m.p["body"])
        m.box((-.087, y + .14, 0), (.008, .11, .013), PAPER, 2)
        m.box((.38, y + .14, 0), (.045, .28, .46), WHITE)
        for i, c in enumerate(SPECTRUM):
            z = -.17 + i * .068
            m.line([(.09, y + .14, 0), (.35, y + .14, z)], .008, c)
            for sx in (.355, .405):
                m.box((sx, y + .14, z), (.008, .19, .047), c, 2)
    m.features = [["single prism with separated spectrum"], ["two prisms for dispersion and recombination"], ["slit spectroscope with spectrum screen"]][v]


def wavestation(m, v):
    y = m.table(1.2, .57, .40)
    if v == 0:
        for x in np.linspace(-.49, .49, 19):
            h = .10 + .15 * (1 + math.sin(x * 8))
            m.cyl((x, y, 0), (x, y + h, 0), .009, STEEL)
            m.beam((x, y + h, -.16), (x, y + h, .16), .015, .018, m.p["body"], 0)
            for z in (-.16, .16):
                m.sphere((x, y + h, z), .021, ORANGE)
        m.line([(x, y + .10 + .15 * (1 + math.sin(x * 8)), 0) for x in np.linspace(-.49, .49, 50)], .008, NAVY)
    elif v == 1:
        for x in (-.5, .5):
            m.box((x, y + .12, 0), (.045, .24, .18), m.p["body"])
        pts = []
        for t in np.linspace(0, TAU * 14, 337):
            u = t / (TAU * 14)
            x = -.48 + .96 * (u + .045 * math.sin(TAU * u * 2))
            pts.append((x, y + .15 + .075 * math.cos(t), .075 * math.sin(t)))
        m.line(pts, .007, BRASS, 1)
        m.arrow((-.4, y + .31, 0), (-.12, y + .31, 0), RED)
    else:
        for z, c, phase in ((-.14, CYAN, 0), (.14, RED, math.pi)):
            pts = [(x, y + .19 + .12 * math.sin(x * 11 + phase), z) for x in np.linspace(-.49, .49, 55)]
            m.line(pts, .013, c)
            for x in (-.49, 0, .49):
                h = y + .19 + .12 * math.sin(x * 11 + phase)
                m.cyl((x, y, z), (x, h, z), .009, STEEL)
        m.arrow((-.36, y + .4, -.14), (-.1, y + .4, -.14), CYAN)
        m.arrow((.36, y + .4, .14), (.1, y + .4, .14), RED)
    m.features = [["nineteen rods forming a transverse wave"], ["variable-spacing longitudinal coil"], ["opposed wave traces and direction arrows"]][v]


def soundvibration(m, v):
    y = m.table(.95, .58, .37)
    if v == 0:
        for i, x in enumerate(np.linspace(-.34, .34, 6)):
            h = .48 - i * .055
            m.cyl((x, y + .045, -.06), (x, y + h, -.06), .036, SPECTRUM[i], 1)
            m.cyl((x, y + h + .001, -.06), (x, y + h + .004, -.06), .024, DARK)
        m.box((0, y + .035, -.06), (.84, .07, .16), WOOD)
        m.beam((-.28, y + .05, .17), (.24, y + .05, .17), .018, color=WOOD, mat=0)
        m.sphere((.26, y + .05, .17), .043, YELLOW)
    elif v == 1:
        m.cyl((0, y, 0), (0, y + .12, 0), .15, m.p["body"], 0, 20)
        m.box((0, y + .14, 0), (.57, .025, .40), STEEL, 1)
        for x in np.linspace(-.22, .22, 15):
            for z in (-abs(x) * .65, abs(x) * .65):
                m.sphere((x, y + .165, z), .009, YELLOW, 2, 4, 6)
        m.box((.33, y + .065, .1), (.15, .13, .17), m.p["body"])
        m.dial(.33, y + .07, .19, .045)
        m.line([(.05, y + .06, 0), (.2, y + .025, .1), (.26, y + .06, .1)], .009, NAVY)
    else:
        for i, x in enumerate((-.22, .22)):
            m.box((x, y + .07, 0), (.30, .14, .25), WOOD)
            h = .34 + i * .12
            m.cyl((x, y + .14, 0), (x, y + .23, 0), .015, STEEL)
            m.box((x, y + .245, 0), (.14, .04, .03), STEEL, 1)
            for dx in (-.055, .055):
                m.box((x + dx, y + .24 + h / 2, 0), (.028, h, .03), STEEL, 1)
            m.box((x, y + .07, .129), (.12, .045, .008), DARK, 2)
    m.features = [["six graduated resonant pipes"], ["Chladni plate with nodal sand pattern"], ["paired tuning forks and resonator boxes"]][v]


def geartrain(m, v):
    y = m.table(1.05, .58, .36, WOOD if v == 0 else None)
    # An open steel support frame leaves the teeth and output shaft visible.
    for x in (-.43, .43):
        m.beam((x, y, -.09), (x, y + .54, -.09), .035, color=NAVY)
    m.beam((-.43, y + .39, -.09), (.43, y + .39, -.09), .045, color=NAVY)
    if v < 2:
        gears = [(-.24, .19, 12, CYAN), (.08, .13, 8, YELLOW), (.34, .13, 8, RED)] if v == 0 else [(-.29, .13, 8, GREEN), (-.03, .13, 8, YELLOW), (.32, .22, 14, BLUE)]
        for i, (x, r, teeth, c) in enumerate(gears):
            m.cyl((x, y + .34, -.12), (x, y + .34, .09), .024, STEEL)
            # Neighboring gears have complementary tooth phase at the contact line.
            phase = (math.pi / teeth if i % 2 else 0)
            m.gear(x, y + .34, .04, r, teeth, c, phase)
        x, r, _, _ = gears[-1]
        m.beam((x, y + .34, .13), (x, y + .34 + r * .7, .13), .02, .022, BRASS, 1)
        m.cyl((x, y + .34 + r * .7, .13), (x, y + .34 + r * .7, .2), .018, RED, 2)
    else:
        gy, r = y + .35, .17
        m.gear(0, gy, .04, r, 12, m.p["accent"])
        m.box((0, gy - r - .033, .04), (.83, .048, .055), STEEL, 1)
        for x in np.linspace(-.38, .38, 17):
            m.box((x, gy - r - .003, .04), (.022, .019, .055), BRASS, 1)
        for x in (-.40, .40):
            m.box((x, y + .10, -.01), (.075, .13, .17), NAVY)
        m.arrow((-.32, y + .07, .20), (.25, y + .07, .20), RED)
    m.features = [["three-gear reduction train and crank"], ["fourteen-tooth output gear on open frame"], ["rack-and-pinion linear output"]][v]


def bridgetest(m, v):
    # End piers are the actual bridge support, not a floating bridge on a slab.
    for x in (-.59, .59):
        m.box((x, .055, 0), (.23, .11, .47), m.p["body"])
        for z in (-.17, .17):
            m.box((x, .31, z), (.09, .43, .09), NAVY, 1)
        m.box((x, .55, 0), (.25, .08, .45), WOOD)
    deck = .61
    m.box((0, deck, 0), (1.28, .075, .36), WHITE)
    if v == 0:
        for z in (-.18, .18):
            m.beam((-.55, deck + .02, z), (.55, deck + .02, z), .027, color=NAVY)
            m.beam((-.55, deck + .31, z), (.55, deck + .31, z), .027, color=m.p["body"], mat=0)
            xs = np.linspace(-.55, .55, 7)
            for i, (x0, x1) in enumerate(zip(xs, xs[1:])):
                m.beam((x0, deck + (.03 if i % 2 == 0 else .31), z), (x1, deck + (.31 if i % 2 == 0 else .03), z), .023, color=m.p["accent"], mat=0)
            for x in (-.55, .55):
                m.beam((x, deck + .02, z), (x, deck + .31, z), .027, color=NAVY)
    elif v == 1:
        for z in (-.17, .17):
            pts = [(x, deck - .32 + .29 * math.sqrt(max(0, 1 - (x / .57) ** 2)), z) for x in np.linspace(-.57, .57, 25)]
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, .045, .047, m.p["body"], 0)
            for x in np.linspace(-.5, .5, 7):
                bottom = deck - .32 + .29 * math.sqrt(max(0, 1 - (x / .57) ** 2))
                m.beam((x, bottom, z), (x, deck - .04, z), .023, color=BRASS)
    else:
        for z in (-.17, .17):
            for x in (-.43, .43):
                m.beam((x, deck, z), (x, deck + .4, z), .035, color=m.p["body"], mat=0)
            xs = np.linspace(-.61, .61, 45)
            pts = [(x, deck + .17 + .23 * (min(abs(x), .43) / .43) ** 2, z) for x in xs]
            m.line(pts, .009, BRASS, 1)
            for x in np.linspace(-.38, .38, 7):
                high = deck + .17 + .23 * (x / .43) ** 2
                m.line([(x, deck + .04, z), (x, high, z)], .006, STEEL, 1)
    m.line([(0, deck - .04, 0), (0, .33, 0)], .011, STEEL, 1)
    m.cyl((0, .20, 0), (0, .34, 0), .075, RED, 2)
    m.features = [["Warren truss and hanging test weight"], ["arched support ribs and load hanger"], ["suspension towers and cable hangers"]][v]


def hydraulic_piston(m, a, b, radius=.031):
    a, b = vec(a), vec(b)
    mid = a * .43 + b * .57
    m.cyl(a, mid, radius, CYAN, 1)
    m.cyl(mid - (b - a) * .025, b, radius * .5, STEEL, 1)
    for p in (a, b):
        m.cyl(p - (0, 0, .035), p + (0, 0, .035), radius * .8, BRASS, 1)


def claw(m, wrist, spread=.10, color=STEEL, axis="down"):
    x, y, z = wrist
    for sign in (-1, 1):
        a = (x + sign * .035, y, z)
        b = (x + sign * spread, y - .07, z)
        c = (x + sign * spread * .6, y - .145, z)
        m.beam(a, b, .025, .04, color, 1)
        m.beam(b, c, .025, .04, color, 1)
        m.box((c[0], c[1], c[2]), (.035, .04, .05), RUBBER)


def hydraulicarm(m, v):
    y = m.table(1.15, .76, .28, WOOD if v == 2 else None)
    m.box((-.29, y + .07, .13), (.22, .14, .21), m.p["body"])
    m.dial(-.29, y + .08, .24, .055)
    m.cyl((-.29, y + .14, .13), (-.29, y + .19, .13), .029, BRASS)
    base = (-.19, y + .12, -.1)
    m.cyl((base[0], y, base[2]), base, .14, NAVY)
    configurations = [((-.05, y + .59, -.1), (.37, y + .48, -.1)),
                      ((-.30, y + .62, -.1), (.30, y + .72, -.1)),
                      ((.08, y + .56, -.1), (.43, y + .30, -.1))]
    elbow, wrist = configurations[v]
    for z in (-.16, -.04):
        a = (base[0], base[1], z)
        e = (elbow[0], elbow[1], z)
        w = (wrist[0], wrist[1], z)
        m.beam(a, e, .06, .035, m.p["body"], 0)
        m.beam(e, w, .052, .035, m.p["accent"], 0)
    for p in (base, elbow, wrist):
        m.cyl(vec(p) - (0, 0, .1), vec(p) + (0, 0, .1), .045, BRASS)
    hydraulic_piston(m, vec(base) + (-.12, -.03, .12), vec(elbow) + (-.04, -.07, .12))
    hydraulic_piston(m, vec(base) * .3 + vec(elbow) * .7 + (0, 0, .13), vec(wrist) * .65 + vec(elbow) * .35 + (0, .01, .13))
    m.line([(-.25, y + .12, .18), (-.2, y + .08, .22), vec(base) + (0, .03, .15), vec(elbow) + (0, .02, .15), vec(wrist) + (0, .01, .1)], .01, NAVY)
    claw(m, wrist, .12 if v == 1 else .09)
    if v == 2:
        for x in (-.35, -.18):
            m.cyl((x, y + .03, .27), (x, y + .17, .27), .029, PALE, 2)
            m.cyl((x, y + .17, .27), (x, y + .27, .27), .011, STEEL)
            m.box((x, y + .275, .27), (.09, .018, .035), ORANGE)
    else:
        m.cyl((-.29, y + .14, .13), (-.38, y + .26, .13), .013, STEEL)
        m.sphere((-.38, y + .26, .13), .03, RED)
    m.features = [["compact hydraulic gripper and hand pump"], ["long-reach twin boom and wide claw"], ["timber syringe-controlled teaching arm"]][v]


def printer_spool(m, x, y, z, axis="z"):
    if axis == "z":
        m.cyl((x, y, z - .05), (x, y, z + .05), .105, m.p["accent"], 2, 20)
        for dz in (-.055, .055):
            m.cyl((x, y, z + dz - .006), (x, y, z + dz + .006), .12, NAVY, 0, 20)
        m.cyl((x, y, z - .07), (x, y, z + .07), .032, STEEL)


def printer3d(m, v):
    m.box((0, .07, 0), (.72, .14, .64), m.p["body"])
    m.feet(.7, .62, .025)
    m.box((0, .165, 0), (.48, .035, .43), DARK)
    m.box((0, .188, 0), (.44, .01, .39), STEEL, 1)
    # An unfinished educational print clearly separates the bed and nozzle.
    m.cyl((0, .195, 0), (0, .29, 0), .08, m.p["accent"], 2, 8)
    m.cyl((0, .29, 0), (0, .34, 0), .06, m.p["accent"], 2, 8, r1=.045)
    if v < 2:
        for x in (-.29, .29):
            for z in (-.24, .24):
                m.beam((x, .14, z), (x, .87, z), .045, color=NAVY)
        for z in (-.24, .24):
            m.beam((-.31, .87, z), (.31, .87, z), .045, color=m.p["body"], mat=0)
        for x in (-.29, .29):
            m.beam((x, .87, -.26), (x, .87, .26), .045, color=m.p["body"], mat=0)
        for z in (-.09, .05):
            m.cyl((-.28, .49, z), (.28, .49, z), .011, STEEL)
        m.box((0, .48, -.02), (.13, .12, .16), NAVY)
        m.cyl((0, .36, 0), (0, .43, 0), .015, BRASS, 1, 8, r1=.031)
        if v == 1:
            m.box((0, .52, -.254), (.52, .66, .016), WHITE)
            for x in (-.28, .28):
                m.box((x, .53, 0), (.006, .63, .43), PALE, 3)
            m.box((.28, .5, .19), (.025, .17, .025), BRASS, 1)
        else:
            m.box((-.285, .37, -.16), (.055, .45, .055), m.p["accent"])
        printer_spool(m, .19, 1.02, -.13)
        m.beam((.19, .87, -.13), (.19, 1.02, -.13), .026, color=STEEL)
        m.line([(.19, 1.02, -.07), (.04, .97, .02), (0, .72, .02), (0, .54, .02)], .005, m.p["accent"])
    else:
        for t in (0, TAU / 3, TAU * 2 / 3):
            x, z = .29 * math.cos(t), .29 * math.sin(t)
            m.beam((x, .15, z), (x, 1.02, z), .045, color=NAVY)
            carriage = (x, .70 + .06 * math.cos(t), z)
            m.box(carriage, (.075, .10, .075), m.p["accent"])
            for dz in (-.022, .022):
                m.cyl(vec(carriage) + (0, 0, dz), (.025 * math.cos(t), .43, .025 * math.sin(t) + dz), .008, STEEL)
        for i in range(3):
            t, q = TAU * i / 3, TAU * (i + 1) / 3
            m.beam((.29 * math.cos(t), 1.02, .29 * math.sin(t)), (.29 * math.cos(q), 1.02, .29 * math.sin(q)), .045, color=m.p["body"], mat=0)
        m.cyl((0, .36, 0), (0, .45, 0), .027, BRASS)
        printer_spool(m, 0, 1.13, -.05)
        m.line([(0, 1.07, -.05), (.05, .85, .03), (0, .45, 0)], .005, m.p["accent"])
    m.box((.20, .082, .326), (.21, .08, .02), NAVY)
    m.box((.18, .09, .339), (.12, .037, .006), CYAN, 2)
    m.features = [["open Cartesian printer", "top filament spool"], ["enclosed printer with clear side panels", "visible bed and nozzle"], ["triangular delta frame", "three paired effector rods"]][v]


def fan_x(m, x, y, z, r, color=WHITE, blades=5):
    for i in range(blades):
        t = i * TAU / blades
        m.beam((x, y + .025 * math.cos(t), z + .025 * math.sin(t)),
               (x + .012, y + r * math.cos(t + .3), z + r * math.sin(t + .3)), .045, .014, color, 2)
    m.cyl((x - .035, y, z), (x + .035, y, z), r * .25, BRASS)


def windtunnel(m, v):
    y = m.table(1.35, .72, .36)
    cy = y + .25
    # Transparent panels are separate material, leaving the cream wing readable.
    for x in (-.53, .53):
        for z in (-.24, .24):
            m.box((x, cy, z), (.04, .50, .04), m.p["body"])
        for yy in (cy - .21, cy + .21):
            m.box((x, yy, 0), (.055, .035, .51), m.p["body"])
    for z in (-.24, .24):
        for yy in (cy - .21, cy + .21):
            m.beam((-.53, yy, z), (.53, yy, z), .025, color=NAVY)
    if v < 2:
        m.box((0, cy, -.24), (1.02, .40, .006), PALE, 3)
        m.box((0, cy + .22, 0), (1.02, .006, .45), PALE, 3)
        if v == 1:
            m.box((0, cy, .24), (1.02, .40, .006), PALE, 3)
    m.cyl((-.56, cy, 0), (-.51, cy, 0), .19, DARK, 0, 24)
    m.beam((-.55, y, 0), (-.55, cy, 0), .045, color=NAVY)
    fan_x(m, -.485, cy, 0, .16, WHITE, 5 if v == 0 else 7)
    # Airfoil polygon extrudes across the tunnel; asymmetric top means visible camber.
    xy = [(-.18, cy), (-.14, cy + .045), (-.05, cy + .06), (.13, cy + .01), (.18, cy), (-.05, cy - .015)]
    m.polygon_z(xy, -.16, .16, PAPER, 2)
    m.cyl((0, y, 0), (0, cy - .01, 0), .018, STEEL)
    for z in (-.14, .14):
        m.arrow((-.34, cy + .13, z), (.35, cy + .13, z), CYAN, .007)
    m.box((.38, y + .04, .30), (.23, .075, .12), WHITE)
    m.dial(.38, y + .07, .365, .052)
    if v == 1:
        m.line([(-.52, y + .02, -.32), (-.52, y + .52, -.32), (.52, y + .52, -.32), (.52, y + .02, -.32)], .045, m.p["body"], 0)
    if v == 2:
        # Second wing section displays a changed angle of attack on a separate post.
        xy2 = [(-.15, y + .055), (-.11, y + .105), (.02, y + .16), (.15, y + .17), (.11, y + .13)]
        m.polygon_z(xy2, .28, .39, m.p["accent"], 2)
        m.cyl((0, y, .33), (0, y + .10, .33), .012, STEEL)
    m.features = [["open-front wind tunnel and cambered wing"], ["clear observation box and return duct"], ["cutaway tunnel and second angle-of-attack sample"]][v]


def small_building(m, x, y, z, height, brace, color, isolated=False):
    width, depth = .25, .24
    if isolated:
        for dx in (-.095, .095):
            for dz in (-.09, .09):
                for yy in (y + .014, y + .031, y + .048):
                    m.cyl((x + dx, yy, z + dz), (x + dx, yy + .008, z + dz), .026, RUBBER, 0)
        y += .06
    floors = 3 if height > .45 else 2
    for i in range(floors + 1):
        yy = y + height * i / floors
        m.box((x, yy, z), (width + .035, .026, depth + .035), WHITE if i < floors else color)
    for dx in (-width / 2, width / 2):
        for dz in (-depth / 2, depth / 2):
            m.beam((x + dx, y, z + dz), (x + dx, y + height, z + dz), .022, color=color, mat=0)
    if brace:
        for i in range(floors):
            a, b = y + height * i / floors, y + height * (i + 1) / floors
            for dz in (-depth / 2, depth / 2):
                m.beam((x - width / 2, a, z + dz), (x + width / 2, b, z + dz), .014, color=BRASS)
                m.beam((x + width / 2, a, z + dz + .006), (x - width / 2, b, z + dz + .006), .014, color=BRASS)


def shaketable(m, v):
    y = m.table(1.15, .78, .30)
    for x in (-.45, .45):
        for z in (-.25, .25):
            pts = [(x + .025 * math.cos(t), y + .012 + .075 * t / (TAU * 3), z + .025 * math.sin(t)) for t in np.linspace(0, TAU * 3, 37)]
            m.line(pts, .005, STEEL, 1)
    m.box((0, y + .11, 0), (1.02, .045, .64), m.p["body"])
    for x, braced, col in ((-.26, False, RED), (.26, True, CYAN)):
        height = .48 if v != 1 else (.42 if x < 0 else .60)
        small_building(m, x, y + .148, -.045, height, braced, col, isolated=(v == 2 and x > 0))
    m.box((.35, y + .025, .32), (.25, .08, .13), WHITE)
    m.dial(.35, y + .045, .391, .052)
    m.arrow((-.17, y + .03, .32), (.13, y + .03, .32), YELLOW, .009)
    if v == 1:
        for x, h in ((-.26, .42), (.26, .60)):
            m.box((x, y + .148 + h + .028, -.045), (.32, .026, .30), m.p["accent"])
    m.features = [["unbraced versus X-braced equal towers"], ["low versus tall structural specimens"], ["base-isolated tower with stacked rubber bearings"]][v]


def waterwheel(m, v):
    # The trough belongs to the hydraulic demonstration and receives the flow.
    m.box((0, .035, 0), (1.35, .07, .66), m.p["body"])
    for z in (-.30, .30):
        m.box((0, .11, z), (1.35, .11, .045), WHITE)
    for x in (-.655, .655):
        m.box((x, .11, 0), (.045, .11, .62), WHITE)
    m.box((0, .081, 0), (1.27, .015, .55), CYAN, 2)
    cx, cy, r = (-.16, .43, .27) if v != 1 else (-.12, .39, .23)
    zs = (-.105, .105) if v == 2 else (0,)
    for z in zs:
        m.cyl((cx, cy, z - .025), (cx, cy, z + .025), r * .64, WOOD, 0, 20)
        for t in np.linspace(0, TAU, 12, endpoint=False):
            inner = (cx + r * .2 * math.cos(t), cy + r * .2 * math.sin(t), z)
            outer = (cx + r * math.cos(t), cy + r * math.sin(t), z)
            m.beam(inner, outer, .024, .075, WOOD if v == 0 else m.p["accent"], 0)
            tip = (cx + (r + .025) * math.cos(t + .12), cy + (r + .025) * math.sin(t + .12), z)
            m.beam(outer, tip, .04, .13 if v != 2 else .07, m.p["body"], 0)
    m.cyl((cx, cy, -.29), (cx, cy, .29), .025, STEEL)
    for z in (-.25, .25):
        m.beam((cx - .14, .14, z), (cx, cy, z), .035, color=NAVY)
        m.beam((cx + .14, .14, z), (cx, cy, z), .035, color=NAVY)
    flumey = .84 if v != 1 else .25
    fx = cx - .21 if v != 1 else cx - .32
    m.box((fx - .10, flumey, 0), (.33, .045, .16), WOOD)
    for z in (-.085, .085):
        m.box((fx - .10, flumey + .05, z), (.33, .10, .025), WOOD)
    m.box((fx - .11, flumey + .03, 0), (.31, .014, .13), CYAN, 2)
    m.beam((fx - .20, .07, -.16), (fx - .20, flumey, -.16), .035, color=NAVY)
    m.beam((fx - .20, flumey, -.16), (fx - .20, flumey, 0), .035, color=NAVY)
    flowend = cy + r * .65 if v != 1 else .16
    m.beam((fx + .045, flumey + .02, 0), (cx - r * .7, flowend, 0), .025, .08, CYAN, 2)
    m.box((.35, .11, .10), (.15, .08, .18), NAVY)
    m.box((.35, .26, .10), (.20, .25, .23), m.p["body"])
    m.wheel(cx, cy, .29, .078, NAVY)
    m.wheel(.35, .31, .29, .046, NAVY)
    m.line([(cx, cy + .078, .29), (.35, .356, .29), (.35, .264, .29), (cx, cy - .078, .29), (cx, cy + .078, .29)], .009, RUBBER)
    m.cyl((.35, .38, .10), (.35, .44, .10), .029, BRASS)
    m.sphere((.35, .48, .10), .044, PAPER)
    m.features = [["overshot bucket wheel and raised flume"], ["low-flow undershot paddle wheel"], ["twin narrow wheels and belt-driven generator"]][v]


def robotarm(m, v):
    y = m.table(1.12, .80, .24)
    base = (-.22, y + .16, -.08)
    m.cyl((base[0], y, base[2]), base, .145, NAVY, 0, 16)
    configs = [((-.20, y + .60, -.08), (.23, y + .71, -.08), (.36, y + .48, -.08)),
               ((-.39, y + .48, -.08), (.10, y + .48, -.08), (.33, y + .34, -.08)),
               ((-.11, y + .70, -.08), (.34, y + .56, -.08), (.25, y + .34, -.08))]
    elbow, upper, wrist = configs[v]
    joints = [base, elbow, upper, wrist]
    for i, (a, b) in enumerate(zip(joints, joints[1:])):
        m.beam(a, b, .085 if i == 0 else .065, .10 if v != 1 else .07, m.p["body"] if i != 1 else WHITE, 0)
        if v == 1 and i < 2:
            offset = vec((0, .07, 0))
            m.beam(vec(a) + offset, vec(b) + offset, .027, .04, m.p["accent"], 0)
            for p in (a, b):
                m.beam(p, vec(p) + offset, .025, color=BRASS)
    for i, p in enumerate(joints):
        p = vec(p)
        m.cyl(p - (0, 0, .09), p + (0, 0, .09), .065 if i < 2 else .045, NAVY, 0, 16)
        m.cyl(p + (0, 0, .091), p + (0, 0, .105), .035, m.p["accent"], 2, 12)
    if v < 2:
        claw(m, wrist, .10, STEEL)
    else:
        for t in (0, TAU / 3, TAU * 2 / 3):
            a = vec(wrist) + (.035 * math.cos(t), -.03, .035 * math.sin(t))
            b = vec(wrist) + (.085 * math.cos(t), -.10, .085 * math.sin(t))
            c = vec(wrist) + (.055 * math.cos(t), -.17, .055 * math.sin(t))
            m.beam(a, b, .024, color=STEEL)
            m.beam(b, c, .024, color=STEEL)
    m.box((.3, y + .06, .25), (.27, .12, .18), NAVY)
    for i, c in enumerate((GREEN, YELLOW, RED)):
        m.button(.22 + i * .075, y + .125, .25, c)
    m.box((.31, y + .075, -.08), (.08, .15, .08), m.p["accent"], 2)
    m.line([vec(p) + (0, .02, -.105) for p in joints], .009, NAVY)
    m.features = [["three-link industrial arm and two-finger gripper"], ["desktop parallel-link teaching arm"], ["tall multi-axis arm with three-jaw gripper"]][v]


MAZE_PATHS = [
    [(0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (3, 2), (4, 2), (4, 3)],
    [(0, 3), (0, 2), (1, 2), (1, 1), (2, 1), (3, 1), (3, 2), (4, 2), (4, 3)],
    [(0, 1), (1, 1), (2, 1), (2, 2), (3, 2), (3, 1), (4, 1), (4, 0)],
]


def codingmaze(m, v):
    # This is an educational tabletop robot, sized to fit one board cell.
    m.box((0, .045, 0), (1.50, .09, 1.2), WOOD if v == 0 else m.p["body"])
    path = MAZE_PATHS[v]
    def cell(i, j):
        return (-.48 + i * .24, .098, -.36 + j * .24)
    for i in range(5):
        for j in range(4):
            x, y, z = cell(i, j)
            c = PALE if (i, j) not in path else (YELLOW if v == 1 else PAPER)
            m.box((x, y, z), (.226, .015, .226), c, 2)
    for a, b in zip(path, path[1:]):
        p, q = vec(cell(*a)), vec(cell(*b))
        m.arrow(p + (0, .022, 0), p * .3 + q * .7 + (0, .022, 0), m.p["trim"], .007)
    # Maze walls occupy the border of unvisited cells, never the path center.
    walls = [[(1, 1), (3, 0), (3, 3)], [(0, 1), (2, 2), (4, 0)], [(1, 2), (2, 0), (4, 2)]][v]
    for i, j in walls:
        x, y, z = cell(i, j)
        m.box((x, y + .055, z), (.17, .10, .035), m.p["accent"])
    x, y, z = cell(*path[0])
    m.box((x, y + .073, z), (.15, .10, .13), m.p["body"])
    for dx in (-.077, .077):
        m.cyl((x + dx - .012, y + .038, z), (x + dx + .012, y + .038, z), .035, RUBBER, 0)
    for dx in (-.038, .038):
        m.cyl((x + dx, y + .09, z + .064), (x + dx, y + .09, z + .077), .018, WHITE, 2)
        m.cyl((x + dx, y + .09, z + .078), (x + dx, y + .09, z + .082), .008, NAVY, 2)
    ex, _, ez = cell(*path[-1])
    m.cyl((ex, .11, ez), (ex, .33, ez), .008, BRASS)
    m.box((ex + .04, .285, ez), (.08, .06, .009), GREEN, 2)
    for i in range(5):
        x = -.44 + i * .22
        m.box((x, .099, .52), (.17, .018, .10), m.p["accent"])
        a = (x - .04, .113, .52)
        b = (x + .04, .113, .52)
        m.arrow(a, b, WHITE, .005)
    m.features = [["single-turn introductory path", "wheeled coding bot"], ["zigzag route with repeated turns", "yellow path tiles"], ["branching grid challenge", "goal flag and command tokens"]][v]


# The numbering is the preceding 64-item chat table, not the original eight props.
# Bounds below are an envelope (width, depth, height), applied UNIFORMLY.
CATALOG = [
    (1, "lever", "지렛대·받침점 실험대", "Lever and Fulcrum", (1.1, .55, .8), lever,
     ["중앙 받침점·기울어진 지렛대", "이동 받침점·비대칭 지렛대", "방향 전환 꺾임 지렛대"]),
    (2, "pulley", "도르래 프레임", "Pulley Frame", (.85, .7, 1.65), pulley,
     ["단일 고정 도르래", "고정·이동 복합 도르래", "이중 고정 도르래·맞추"]),
    (3, "inclinedplane", "경사면·구슬 굴리기 실험대", "Inclined Plane", (1.2, .65, .55), inclinedplane,
     ["단일 목재 경사 트랙", "이중 마찰 비교 트랙", "각도 조절 급경사 트랙"]),
    (4, "pendulum", "길이가 다른 진자 전시대", "Pendulum Exhibit", (1.0, .55, 1.6), pendulum,
     ["길이 비교 3구 진자", "파동 배열 7구 진자", "관절식 이중 진자"]),
    (5, "newtonscradle", "뉴턴의 요람", "Newton's Cradle", (.9, .48, .75), newtonscradle,
     ["금속 사각 프레임·5구", "목재 A형 프레임·7구", "황동 5구·끝 구슬 당김"]),
    (6, "magneticfield", "자석·자기장 관찰대", "Magnetic Field Exhibit", (.95, .62, .85), magneticfield,
     ["말굽자석·자기장 곡선", "막대자석·나침반 배열", "구리 코일 전자석"]),
    (7, "circuitboard", "전기 회로 학습 보드", "Circuit Learning Board", (1.0, .65, .75), circuitboard,
     ["단일 전구 폐회로", "두 전구 병렬회로", "스위치·모터 팬 회로"]),
    (8, "prismoptics", "프리즘·빛 분광 전시대", "Prism Spectrum Exhibit", (1.05, .62, 1.1), prismoptics,
     ["단일 프리즘·스펙트럼", "이중 프리즘·재결합", "슬릿 분광 장치"]),
    (9, "wavestation", "파동·용수철 시연대", "Wave Demonstrator", (1.2, .57, .95), wavestation,
     ["막대 배열 횡파", "압축 간격 종파 코일", "마주 오는 파형 비교"]),
    (10, "soundvibration", "소리 진동 관찰 장치", "Sound and Vibration", (.95, .58, 1.15), soundvibration,
     ["길이가 다른 공명관", "진동판·마디 무늬", "소리굽쇠·공명 상자"]),
    (11, "geartrain", "맞물린 기어 전시대", "Gear Train Exhibit", (1.05, .58, 1.15), geartrain,
     ["3단 기어·회전 손잡이", "대형 출력 기어 감속기", "랙 앤 피니언 직선 운동"]),
    (12, "bridgetest", "교량 하중 시험 모형", "Bridge Load Test", (1.5, .65, 1.0), bridgetest,
     ["삼각 트러스 교량", "아치 지지 교량", "케이블 현수 교량"]),
    (13, "hydraulicarm", "유압식 집게 팔 모형", "Hydraulic Gripper Arm", (1.15, .76, 1.2), hydraulicarm,
     ["소형 펌프 구동 집게", "긴 붐·넓은 집게", "주사기 제어 교육용 팔"]),
    (14, "printer3d", "3D 프린터", "3D Printer", (.85, .78, 1.2), printer3d,
     ["개방형 직교 프린터", "투명 측면 밀폐 프린터", "삼각 기둥 델타 프린터"]),
    (15, "windtunnel", "소형 풍동·날개 시험대", "Wing Wind Tunnel", (1.35, .8, 1.1), windtunnel,
     ["전면 개방 관찰 풍동", "투명 관찰창·순환 덕트", "절개 풍동·받음각 비교"]),
    (16, "shaketable", "내진 구조 흔들림 시험대", "Seismic Shake Table", (1.2, .85, 1.1), shaketable,
     ["가새 유무 쌍둥이 구조", "낮은 구조·높은 구조", "면진 받침 비교 구조"]),
    (17, "waterwheel", "물레방아 발전 모형", "Waterwheel Generator", (1.2, .75, 1.1), waterwheel,
     ["높은 수로·상부 급수", "낮은 수로·하부 급수", "이중 수차·벨트 발전기"]),
    (18, "robotarm", "로봇 팔 조작 전시대", "Robotic Arm Exhibit", (1.12, .8, 1.35), robotarm,
     ["산업용 관절 팔·2지 집게", "탁상 평행 링크 로봇", "다축 로봇·3지 집게"]),
    (19, "codingmaze", "바닥형 코딩 미로·로봇", "Coding Robot Maze", (1.5, 1.2, .35), codingmaze,
     ["기초 단방향 미로", "반복 회전 지그재그 미로", "분기 선택 격자 미로"]),
]


def render(m, path, width=1024, yaw=-35, pitch=27):
    """Rasterize GLB triangles with per-fragment depth; no painter-order occlusion."""
    ss = 1.25
    size = int(width * ss)
    bg = (242, 239, 231)
    image = Image.new("RGB", (size, size), bg)
    points = np.array([p for ts in m.tris.values() for t in ts for p in t[:3]])
    lo, hi = points.min(axis=0), points.max(axis=0)
    a, b = math.radians(yaw), math.radians(pitch)
    right = np.array([math.cos(a), 0, math.sin(a)])
    up = np.array([math.sin(a) * math.sin(b), math.cos(b), -math.cos(a) * math.sin(b)])
    camera = np.cross(right, up)
    rotation = np.array([right, up, camera])
    proj = points @ rotation.T
    low, high = proj.min(axis=0), proj.max(axis=0)
    scale = size * .82 / max(high[0] - low[0], high[1] - low[1])
    mid = (high + low) / 2
    def project(p):
        q = vec(p) @ rotation.T
        return np.array([(q[0] - mid[0]) * scale + size / 2,
                         -(q[1] - mid[1]) * scale + size * .49, q[2]])
    ground = project((0, 0, 0))
    shadow = Image.new("RGBA", image.size)
    d = ImageDraw.Draw(shadow)
    rx, ry = max(.12, (hi[0] - lo[0]) * .47) * scale, max(.05, (hi[2] - lo[2]) * .12) * scale
    d.ellipse((ground[0] - rx, ground[1] - ry, ground[0] + rx, ground[1] + ry), fill=(85, 90, 90, 50))
    shadow = shadow.filter(ImageFilter.GaussianBlur(size * .018))
    image.paste(shadow, (0, 0), shadow)
    pixels = np.array(image, dtype=float)
    depth = np.full((size, size), -np.inf)
    light = norm((-.4, .8, .6))
    transparent = []
    for mat, tris in m.tris.items():
        for tri in tris:
            if mat == 3:
                transparent.append(tri)
                continue
            _raster_triangle(tri, mat, pixels, depth, project, camera, light)
    transparent.sort(key=lambda t: float(np.mean(t[:3], axis=0) @ camera))
    for tri in transparent:
        _raster_triangle(tri, 3, pixels, depth, project, camera, light)
    Image.fromarray(np.uint8(np.clip(pixels, 0, 255))).resize((width, width), Image.Resampling.LANCZOS).save(path)


def _raster_triangle(tri, mat, pixels, depth, project, camera, light):
    p0, p1, p2, normal, color = tri
    normal = vec(normal)
    if np.dot(normal, camera) <= 0 and mat != 3:
        return
    q = np.array([project(p) for p in (p0, p1, p2)])
    n = pixels.shape[0]
    x0, y0 = np.maximum(0, np.floor(q[:, :2].min(axis=0))).astype(int)
    x1, y1 = np.minimum(n - 1, np.ceil(q[:, :2].max(axis=0))).astype(int)
    if x1 < x0 or y1 < y0:
        return
    x, y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5)
    den = (q[1, 1] - q[2, 1]) * (q[0, 0] - q[2, 0]) + (q[2, 0] - q[1, 0]) * (q[0, 1] - q[2, 1])
    if abs(den) < 1e-10:
        return
    w0 = ((q[1, 1] - q[2, 1]) * (x - q[2, 0]) + (q[2, 0] - q[1, 0]) * (y - q[2, 1])) / den
    w1 = ((q[2, 1] - q[0, 1]) * (x - q[2, 0]) + (q[0, 0] - q[2, 0]) * (y - q[2, 1])) / den
    w2 = 1 - w0 - w1
    z = w0 * q[0, 2] + w1 * q[1, 2] + w2 * q[2, 2]
    db = depth[y0:y1 + 1, x0:x1 + 1]
    mask = (w0 >= 0) & (w1 >= 0) & (w2 >= 0) & (z >= db - 1e-9)
    lit = .71 + .29 * abs(normal[1]) + .29 * max(0, float(normal @ light))
    linear = np.clip(vec(color[:3]) * lit, 0, 1)
    rgb = np.where(linear <= .0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - .055) * 255
    dest = pixels[y0:y1 + 1, x0:x1 + 1]
    if mat == 3:
        dest[mask] = dest[mask] * .87 + rgb * .13
    else:
        dest[mask] = rgb
        db[mask] = z[mask]


def add_metadata(path, additions):
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + length])
    for meta in (doc["asset"]["extras"], doc["meshes"][0]["extras"]):
        meta.update(additions)
    doc["asset"]["generator"] = "EduWorld Educational Expansion 01-19 / 3 Variants"
    payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload += b" " * (-len(payload) % 4)
    tail = data[20 + length:]
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(payload) + len(tail)) + struct.pack("<I4s", len(payload), b"JSON") + payload + tail)
    return doc["asset"]["extras"]


def validate_glb(path):
    """Read the exported binary, including normals, colors, and index ranges."""
    raw = path.read_bytes()
    magic, version, total = struct.unpack_from("<4sII", raw)
    assert (magic, version, total) == (b"glTF", 2, len(raw)), path.name
    jl, jt = struct.unpack_from("<I4s", raw, 12)
    assert jt == b"JSON" and jl % 4 == 0
    doc = json.loads(raw[20:20 + jl])
    bl, bt = struct.unpack_from("<I4s", raw, 20 + jl)
    assert bt == b"BIN\0" and bl == doc["buffers"][0]["byteLength"]
    binary = raw[28 + jl:]
    assert len(binary) == bl
    assert all("uri" not in b for b in doc["buffers"])
    assert "images" not in doc and "extensionsRequired" not in doc
    def read(index):
        acc = doc["accessors"][index]
        bv = doc["bufferViews"][acc["bufferView"]]
        comps = {"VEC3": 3, "VEC4": 4, "SCALAR": 1}[acc["type"]]
        dtype = {5126: "<f4", 5123: "<u2"}[acc["componentType"]]
        offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        array = np.frombuffer(binary, dtype=dtype, count=acc["count"] * comps, offset=offset).reshape((-1, comps))
        assert array.nbytes <= bv["byteLength"]
        return array
    positions = []
    triangles = 0
    for primitive in doc["meshes"][0]["primitives"]:
        a = primitive["attributes"]
        p, normals, colors = read(a["POSITION"]), read(a["NORMAL"]), read(a["COLOR_0"])
        indices = read(primitive["indices"]).reshape(-1)
        assert np.isfinite(p).all() and np.isfinite(normals).all() and np.isfinite(colors).all()
        assert indices.max() < len(p) and len(indices) % 3 == 0
        assert (colors >= 0).all() and (colors <= 1).all()
        assert np.allclose(np.linalg.norm(normals, axis=1), 1, atol=2e-5)
        tri = p[indices].reshape(-1, 3, 3)
        cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        area = np.linalg.norm(cross, axis=1)
        assert (area > 1e-10).all(), (path.name, "degenerate triangle")
        assert (np.sum(cross * normals[indices[::3]], axis=1) > 0).all()
        triangles += len(tri)
        positions.append(p)
    p = np.concatenate(positions)
    lo, hi = p.min(axis=0), p.max(axis=0)
    meta = doc["asset"]["extras"]
    assert abs(lo[1]) < 1e-6 and abs(lo[0] + hi[0]) < 1e-6 and abs(lo[2] + hi[2]) < 1e-6
    assert meta["units"] == "EduWorld game units" and meta["metersPerGameUnit"] is None
    assert meta["triangleCount"] == triangles
    assert np.allclose(lo, meta["boundingBoxGameUnits"]["min"], atol=5.1e-5)
    assert np.allclose(hi, meta["boundingBoxGameUnits"]["max"], atol=5.1e-5)
    envelope = vec(meta["requestedEnvelopeGameUnitsXYZ"])
    assert ((hi - lo) <= envelope + 1e-5).all()
    return {"glbStructure": "pass", "boundsAndGrounding": "pass", "normalsAndIndices": "pass", "unitMetadata": "pass"}


def font(size):
    candidates = [Path("C:/Windows/Fonts/malgun.ttf"), Path("C:/Windows/Fonts/arial.ttf")]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default(size=size)


def make_sheets(rows):
    sheets = []
    # Three numbered groups: every one of the 57 assets is visible in a sheet.
    for start, end in ((1, 7), (8, 13), (14, 19)):
        cell, rh, header = 390, 350, 80
        sheet = Image.new("RGB", (cell * 3, header + (end - start + 1) * rh), "#f7f4ed")
        draw = ImageDraw.Draw(sheet)
        draw.text((25, 17), f"EduWorld 교육용 소품 {start:02d}–{end:02d} · 각 3종", font=font(29), fill="#344b63")
        for row in rows:
            if not start <= row["ideaNumber"] <= end:
                continue
            x = (row["variant"] - 1) * cell
            y = header + (row["ideaNumber"] - start) * rh
            thumb = Image.open(OUT / row["preview"]).convert("RGB").resize((300, 300), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (x + 45, y))
            draw.text((x + 18, y + 296), f'{row["ideaNumber"]:02d} / {row["variant"]:03d}  {row["koreanName"]}', font=font(16), fill="#344b63")
            draw.text((x + 18, y + 322), row["variationName"], font=font(15), fill="#596d78")
        name = f"educational-props-expansion-overview-{start:02d}-{end:02d}.jpg"
        sheet.save(OUT / name, quality=92)
        sheets.append(name)
    # Compact master contact sheet is useful for a quick overview in the chat.
    w, h = 240, 235
    master = Image.new("RGB", (w * 6, 65 + h * 10), "#f7f4ed")
    d = ImageDraw.Draw(master)
    d.text((25, 14), "EduWorld 교육용 소품 확장 · 19종 × 3 = 57 GLB", font=font(28), fill="#344b63")
    for i, row in enumerate(rows):
        x, y = (i % 6) * w, 65 + (i // 6) * h
        master.paste(Image.open(OUT / row["preview"]).resize((210, 210), Image.Resampling.LANCZOS), (x + 15, y))
        d.text((x + 12, y + 208), f'{row["ideaNumber"]:02d}-{row["variant"]:03d} {row["koreanName"]}', font=font(12), fill="#344b63")
    name = "educational-props-expansion-overview-all.jpg"
    master.save(OUT / name, quality=92)
    return sheets + [name]


def write_catalog(rows, sheets):
    manifest = {
        "collection": "EduWorld educational props expansion 01-19",
        "ideaNumbers": "1–19 from the 64-item recommendation table",
        "basePropCountBeforeExpansion": 8,
        "newPropCount": 57,
        "variantsPerIdea": 3,
        "unitSystem": "EduWorld game units; no meter conversion",
        "axes": {"up": "+Y", "front": "+Z", "origin": "bottom center"},
        "modelType": "static meshes; teaching diagrams, not physical simulations",
        "style": "bright low-poly; ivory surfaces; pastel paint; restrained wood and metal accents",
        "scalePolicy": "uniformly fit to each requested envelope; exact sizes are per asset",
        "source": "work/build_educational_expansion.py",
        "overviews": sheets,
        "assets": rows,
    }
    (OUT / "educational-props-expansion-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "educational-props-expansion-catalog.csv").open("w", encoding="utf-8-sig", newline="") as file:
        columns = ["ideaNumber", "variant", "koreanName", "variationName", "glb", "preview", "width", "depth", "height", "triangles", "bytes"]
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({**{k: row[k] for k in columns if k in row}, **row["dimensionsGameUnits"]})
    lines = [
        "# EduWorld 교육용 소품 확장: 1~19번 × 3종",
        "", "채팅에서 제안한 64종 표의 **1~19번**을 각각 세 가지 구조로 만든 **신규 GLB 57개**입니다.",
        "기존 교육용 소품 8종과 합치면 이 폴더의 교육용 GLB는 65개입니다.",
        "", "- 파일: `ew3d-prop-edu-{종류}-{001|002|003}-v1.glb`",
        "- 미리보기: 동일 파일명 뒤 `-preview.png`, 1024 × 1024",
        "- 단위: 게임 단위 수치 그대로. 메타데이터 `metersPerGameUnit: null`.",
        "- 좌표: +Y 위, +Z 앞, 바닥 중앙 (0, 0, 0). 외부 텍스처·모델 파일 의존성 없음.",
        "- 스타일: 밝은 저폴리곤, 아이보리 실험면, 파스텔 도장, 목재·금속 강조.",
        "- 바리에이션은 색 외에 기구 구조·부품 배치·전시 내용을 변경.",
        "- 일반 부품은 불투명이며, 프린터·광학·풍동의 일부 아크릴만 별도 BLEND 재질.",
        "- 모든 GLB는 정적 메시입니다. 모터·물·빛·파동 표시는 원리를 설명하는 조형이며 애니메이션이나 시뮬레이션은 포함하지 않습니다.",
        "- 미리보기는 내보낸 것과 동일한 메시를 깊이 버퍼로 그린 이미지입니다. 실제 게임 조명에서 재질 느낌은 달라질 수 있습니다.",
        "- 생성 소스: `../../work/build_educational_expansion.py` (Python + NumPy + Pillow).",
        "", "## 19종의 구조 바리에이션", "",
        "| 표 번호 | 소품 | 001 | 002 | 003 |", "|---:|---|---|---|---|",
    ]
    for number, slug, name, english, dims, fn, labels in CATALOG:
        lines.append(f"| {number} | {name} | {labels[0]} | {labels[1]} | {labels[2]} |")
    lines += ["", "## 전체 파일 및 실제 치수", "", "치수는 가로 × 깊이 × 높이이며, 구·기어가 찌그러지지 않도록 균일 배율로 제작했습니다.", "",
              "| 번호·변형 | GLB | 실제 치수 | 삼각형 |", "|---|---|---|---:|"]
    for row in rows:
        ds = row["dimensionsGameUnits"]
        lines.append(f'| {row["ideaNumber"]:02d}·{row["variant"]:03d} | [{row["glb"]}]({row["glb"]}) | {ds["width"]:.3f} × {ds["depth"]:.3f} × {ds["height"]:.3f} | {row["triangles"]:,} |')
    lines += ["", "## 검사 결과", "", "57개 GLB를 파일에서 다시 읽어 다음 항목을 확인했습니다.", "",
              "- GLB 헤더·JSON·BIN 길이 및 외부 리소스 없는 독립 파일 구조",
              "- 유한한 정점·색상 값, 정상 범위 인덱스, 단위 길이 노멀, 삼각형 winding 일치",
              "- 면적 0인 삼각형 없음, 바닥 Y=0, X/Z 중심 정렬, 요청 크기 범위 준수",
              "- 게임 단위 및 미터 환산 없음 메타데이터, 19종별 3개 파일과 서로 다른 메시 해시",
              "- 57개 개별 미리보기와 전체 비교 시트 생성", "",
              "3가지 바리에이션의 명칭과 구성은 전시 설명용이며, 물리 실험의 정량 결과를 보장하는 시뮬레이션이 아닙니다.",
              "", "## 비교 시트", ""]
    for sheet in sheets:
        lines.append(f"![{sheet}]({sheet})")
    (OUT / "educational-props-expansion-01-19.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    # File:// works: inline data and sibling thumbnails; no network imports.
    html = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EduWorld 교육용 소품 57종</title><style>
body{font-family:Malgun Gothic,system-ui;margin:0;background:#f6f3eb;color:#344b63}header{padding:28px 5vw;background:#fffaf0;border-bottom:1px solid #dfdfd2}h1{font-size:26px}p{line-height:1.6}input,select{padding:12px;border:1px solid #c5d2d0;border-radius:8px;background:white;color:#344b63;margin:5px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;padding:25px 5vw}article{background:white;border-radius:14px;overflow:hidden;border:1px solid #e0e3da}img{width:100%;display:block}section{padding:0 17px 18px}h2{font-size:17px;margin:8px 0}small{color:#657983}a{color:#21737e}button{cursor:pointer}</style>
<header><h1>EduWorld 교육용 소품 · 19종 × 3가지</h1><p>구조가 다른 57개 GLB. 기존 건물에 맞춘 게임 단위, 바닥 중앙 피벗, 정적 저폴리곤 메시.</p>
<input id="q" placeholder="소품명·변형 검색" aria-label="소품 검색"><select id="group" aria-label="종류"><option value="all">전체 57개</option><option value="physics">물리 1–10번</option><option value="engineering">공학 11–19번</option></select><span id="count"></span></header><main id="grid"></main>
<script>const assets=__DATA__;function show(){const q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#group').value;const rows=assets.filter(a=>(a.koreanName+' '+a.variationName+' '+a.glb).toLowerCase().includes(q)&&(g==='all'||(g==='physics'?a.ideaNumber<=10:a.ideaNumber>10)));document.querySelector('#count').textContent=rows.length+'개';document.querySelector('#grid').innerHTML=rows.map(a=>`<article><img loading="lazy" src="${a.preview}" alt="${a.koreanName} ${a.variationName}"><section><small>${String(a.ideaNumber).padStart(2,'0')} · ${String(a.variant).padStart(3,'0')}</small><h2>${a.koreanName}</h2><p>${a.variationName}</p><p><small>${a.dimensionsGameUnits.width.toFixed(3)} × ${a.dimensionsGameUnits.depth.toFixed(3)} × ${a.dimensionsGameUnits.height.toFixed(3)} 게임 단위 · ${a.triangles.toLocaleString()} tris</small></p><a href="${a.glb}" download>GLB 파일</a> · <a href="${a.preview}" target="_blank">큰 미리보기</a></section></article>`).join('')}document.querySelector('#q').oninput=show;document.querySelector('#group').onchange=show;show();</script></html>'''
    (OUT / "educational-props-expansion-gallery.html").write_text(html.replace("__DATA__", json.dumps(rows, ensure_ascii=False)), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ideas", nargs="*", type=int, help="Regenerate selected idea numbers only (no full catalog rewrite)")
    parser.add_argument("--no-previews", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    rows = []
    for number, slug, name, english, envelope, fn, labels in CATALOG:
        if args.ideas and number not in args.ideas:
            continue
        for v in range(3):
            m = Model(v)
            fn(m, v)
            m.fit(envelope)
            asset_id = f"ew3d-prop-edu-{slug}-{v + 1:03d}"
            glb = f"{asset_id}-v1.glb"
            png = f"{asset_id}-v1-preview.png"
            metadata = {"assetId": asset_id, "koreanName": f"{name} — {labels[v]}",
                        "englishName": f"{english}, variant {v + 1}", "category": f"prop.education.{slug}",
                        "colorTreatment": "linear vertex colors; bright ivory learning surfaces, pastel enamel, restrained metal; separated surface details"}
            used = max(m.tris) + 1
            export_glb(m, str(OUT / glb), metadata, MATERIALS[:used])
            additions = {"recommendationTableNumber": number, "variant": v + 1,
                         "variantName": labels[v], "structuralFeatures": m.features,
                         "requestedEnvelopeGameUnitsXYZ": [envelope[0], envelope[2], envelope[1]],
                         "animation": "none; static educational exhibit", "scaleMethod": "uniform scale to envelope",
                         "previewRenderer": "depth-buffer triangle rasterizer; same mesh as GLB"}
            meta = add_metadata(OUT / glb, additions)
            validation = validate_glb(OUT / glb)
            if not args.no_previews:
                render(m, OUT / png)
            mesh_hash = hashlib.sha256(b"".join(np.array([p for t in m.tris[k] for p in t[:3]], dtype="<f4").tobytes() for k in sorted(m.tris))).hexdigest()
            row = {"ideaNumber": number, "slug": slug, "variant": v + 1, "koreanName": name,
                   "variationName": labels[v], "assetId": asset_id, "glb": glb, "preview": png,
                   "dimensionsGameUnits": meta["nominalDimensionsGameUnits"], "triangles": meta["triangleCount"],
                   "bytes": (OUT / glb).stat().st_size, "meshSHA256": mesh_hash,
                   "features": m.features, "validation": validation}
            rows.append(row)
            print(f"{number:02d}-{v + 1:03d} {slug:16s} {row['triangles']:5d} tris | GLB + preview ready", flush=True)
    for number in set(r["ideaNumber"] for r in rows):
        group = [r for r in rows if r["ideaNumber"] == number]
        assert len(group) == 3 and len({r["meshSHA256"] for r in group}) == 3, number
    if not args.ideas:
        assert len(rows) == 57
        sheets = make_sheets(rows) if not args.no_previews else []
        write_catalog(rows, sheets)
        print(f"COMPLETE: {len(rows)} GLB, {len(rows)} previews; total triangles {sum(r['triangles'] for r in rows):,}", flush=True)
    else:
        print(f"Regenerated {len(rows)} models. Run the full command to refresh catalog data.", flush=True)


if __name__ == "__main__":
    main()
