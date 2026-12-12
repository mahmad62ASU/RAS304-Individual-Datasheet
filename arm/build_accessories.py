"""Generate optional PLA tools and enclosure bridge stands."""

import csv
from pathlib import Path

import cadquery as cq
import trimesh

from build_arm import ROOT, holes, polygon, side_hole, slab, tool_blank


def loop_hook():
    profile = [(-9, 3), (0, 3), (0, 23), (5, 29), (8, 29),
               (8, 21), (15, 21), (15, 31), (9, 38), (0, 38),
               (-9, 26)]
    plane = cq.Plane((-5, 0, 0), xDir=(0, 1, 0), normal=(1, 0, 0))
    hook = cq.Workplane(plane).polyline(profile).close().extrude(10)
    return tool_blank().union(hook)


def foam_paddle():
    # The blade tapers toward its free end and rests against the tool plate.
    plane = cq.Plane((-9, 0, 0), xDir=(0, 1, 0), normal=(1, 0, 0))
    outline = [(-11.5, 3.3), (0, 3.3), (-8, 12), (-9, 35), (-11.5, 38)]
    blade = cq.Workplane(plane).polyline(outline).close().extrude(18)
    return tool_blank().union(blade)


def marker_holder():
    socket = slab(0, 0, 16, 19, 3.3, 24.7).edges("|Z").fillet(3)
    body = tool_blank().union(socket)
    body = holes(body, [(0, 0)], 10.3, 5, 25)
    retainer = side_hole(4.6, 0, 19, 2.65, 5)
    return body.cut(retainer)


def enclosure_stand():
    # Lower foot runs the length of the bay. The ribbed ends carry the base screws.
    part = slab(0, 0, 22, 154, 0, 4.8).edges("|Z").fillet(3)
    part = part.union(slab(0, 0, 9, 142, 4.6, 44.4))
    for y in (-57, 57):
        part = part.union(slab(0, y, 17, 24, 4.6, 44.4).edges("|Z").fillet(2))
    part = holes(part, [(0, -57), (0, 57)], 4.35, 31, 21)
    part = part.cut(slab(0, 0, 30, 78, 7, 50).edges("|X").fillet(4))
    return holes(part, [(0, -74), (0, 74)], 4.5, -1, 7)


def main():
    parts = {
        "20_loop_hook": (loop_hook(), 1),
        "21_foam_paddle": (foam_paddle(), 1),
        "22_marker_holder": (marker_holder(), 1),
        "23_enclosure_stand": (enclosure_stand(), 2),
    }
    with (ROOT / "Optional-print-manifest.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Part", "Qty", "X mm", "Y mm", "Z mm", "Solid PLA g each", "Mesh"])
        for name, (part, qty) in parts.items():
            assert part.val().isValid() and len(part.solids().vals()) == 1, name
            filename = ROOT / "STL" / (name + ".stl")
            cq.exporters.export(part, str(filename), tolerance=.06, angularTolerance=.12)
            cq.exporters.export(part, str(ROOT / "STEP" / (name + ".step")))
            mesh = trimesh.load_mesh(filename)
            assert mesh.is_watertight and mesh.is_winding_consistent, name
            writer.writerow([name, qty, *[round(float(v), 2) for v in mesh.extents],
                             round(part.val().Volume() * .00124, 1), "Watertight"])


if __name__ == "__main__":
    main()
