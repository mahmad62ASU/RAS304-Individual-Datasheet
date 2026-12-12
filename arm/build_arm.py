"""Generate millimetre CAD and print meshes. Run with CadQuery and trimesh."""

import csv
import math
from pathlib import Path

import cadquery as cq
import trimesh

ROOT = Path(__file__).resolve().parent
Z_PITCH = 111
ROLL_FRONT = 37.5
NOSE_FRONT = 113
TOOL_FACE = 124
HUB_OFFSET = 6.35
CASE_SIZE = 128
CASE_HEIGHT = 39
CASE_POSTS = [(x, y) for x in (-58, 58) for y in (-58, 58)]
ENCODER_POSTS = [(-32, -46), (19, -46), (-46, 46), (46, 46)]
HUB_HOLES = [(HUB_OFFSET, 0), (-HUB_OFFSET, 0), (0, HUB_OFFSET), (0, -HUB_OFFSET)]


def slab(x, y, width, depth, z, height):
    return cq.Workplane("XY", origin=(x, y, z)).rect(width, depth).extrude(height)


def cylinder(x, y, diameter, z, height):
    return cq.Workplane("XY", origin=(x, y, z)).circle(diameter / 2).extrude(height)


def polygon(points, height, z=0):
    return cq.Workplane("XY", origin=(0, 0, z)).polyline(points).close().extrude(height)


def holes(part, points, diameter, start=-1, height=100):
    for x, y in points:
        part = part.cut(cylinder(x, y, diameter, start, height))
    return part


def side_hole(x, y, z, diameter, length):
    """A hole along +X with a 45-degree printable roof."""
    radius = diameter / 2
    offset = radius / math.sqrt(2)
    plane = cq.Plane((x, y, z), xDir=(0, 1, 0), normal=(1, 0, 0))
    return (cq.Workplane(plane).moveTo(-offset, offset)
            .threePointArc((0, -radius), (offset, offset))
            .lineTo(0, 2 * offset).close().extrude(length))


def pitch_side(part, x):
    return part.rotate((0, 0, 0), (1, 1, 1), 120).translate((x, 0, Z_PITCH))


def roll_side(part, y=ROLL_FRONT):
    return part.rotate((0, 0, 0), (1, 0, 0), 90).translate((0, y, Z_PITCH))


def base():
    outline = [(-86, -71), (-70, -90), (70, -90), (86, -71),
               (86, 71), (70, 90), (-70, 90), (-86, 71)]
    part = polygon(outline, 5)
    for x in (-37, 40):
        part = part.union(slab(x, 0, 14, 56, 4.8, 18.2))
        for y in (-16, 16):
            part = part.cut(side_hole(x - 8, y, 14, 3.5, 16))
    for x in (-51, 51):
        for y in (-56, 56):
            part = part.cut(slab(x, y, 40, 35, -1, 8).edges("|Z").fillet(6))
    for y in (-77, 77):
        for x in (-21, 21):
            part = part.cut(slab(x, y, 5, 15, -1, 7))
    return holes(part, [(x, y) for x in (-77, 77) for y in (-57, 57)], 5.4)


def tower(motor_side):
    profile = [(-28, -106), (28, -106), (28, -87), (23, -55), (17, -15),
               (17, 9), (11, 16), (-11, 16), (-17, 9), (-17, -15), (-23, -55), (-28, -87)]
    thickness = 3.5 if motor_side else 6.5
    part = polygon(profile, thickness)
    rib = [(-27, -87), (27, -87), (18, -45), (12, -30),
           (-12, -30), (-18, -45)]
    part = part.union(polygon(rib, 4.2, thickness - 0.2))
    part = holes(part, [(-16, -97), (16, -97)], 4.5)
    part = part.cut(slab(0, -66, 14, 58, -1, 16).edges("|Z").fillet(6))
    if motor_side:
        part = holes(part, [(-8.5, 0), (8.5, 0)], 3.35)
        # Low-profile heads keep the back of the rotating hub clear.
        return holes(holes(part, [(0, 0)], 7.5), [(-8.5, 0), (8.5, 0)], 6.2, 2.1, 2)
    return holes(part, [(0, 0)], 5.4)


def cradle():
    part = slab(0, 0, 39.4, 35, 0, 3.5).edges("|Z").fillet(2)
    cheek_profile = [(-17, 3), (17, 3), (17, 31), (12, 45),
                     (7, 49), (-7, 49), (-12, 45), (-17, 31)]
    for x in (-19.7, 15):
        plane = cq.Plane((x, 0, 0), xDir=(0, 1, 0), normal=(1, 0, 0))
        part = part.union(cq.Workplane(plane).polyline(cheek_profile).close().extrude(4.7))
    part = holes(part, [(0, -8.5), (0, 8.5)], 4.2, -1, 5)
    part = part.cut(side_hole(-21, 0, ROLL_FRONT, 5.1, 8))
    for y, dz in HUB_HOLES:
        part = part.cut(side_hole(-21, y, ROLL_FRONT + dz, 3.35, 8))
    plane = cq.Plane((11, 0, ROLL_FRONT), xDir=(0, 1, 0), normal=(1, 0, 0))
    # A faceted boss grows from the inside cheek without a horizontal ledge.
    boss = (cq.Workplane(plane).polyline([(-6, -6), (6, -6), (6, 1),
                                        (0, 8), (-6, 1)]).close().extrude(8.7))
    # Grow a rectangular ramp underneath the inboard extension for layer support.
    ramp = cq.Workplane("XZ", origin=(0, 6, 0)).polyline(
        [(15, 27.5), (15, 36), (11, 36), (11, 31.5)]).close().extrude(12)
    part = part.union(boss).union(ramp)
    part = part.cut(side_hole(10, 0, ROLL_FRONT, 4.45, 11))
    for x in (-21, 14):
        for y in (-11, 11):
            part = part.cut(side_hole(x, y, 23, 2.65, 8))
    return part


def pitch_spacer():
    return holes(cylinder(0, 0, 10, 0, 6.4), [(0, 0)], 5.4)


def d_bore(diameter, flat, z, length):
    return cylinder(0, 0, diameter, z, length).intersect(
        slab(0, flat - 5, 10, 10, z, length))


def pitch_drive():
    part = cylinder(0, 0, 24, 0, 6)
    part = part.cut(d_bore(4.2, 1.65, -1, 8).rotate((0, 0, 0), (0, 0, 1), 45))
    part = holes(part, HUB_HOLES, 2.65)
    pilot = side_hole(1.45, 0, 3, 2.65, 12).rotate((0, 0, 0), (0, 0, 1), 135)
    seat = side_hole(8.7, 0, 3, 5.3, 5).rotate((0, 0, 0), (0, 0, 1), 135)
    return part.cut(pilot).cut(seat)


def rotor():
    # Print the tool face down and the D-socket facing up.
    part = slab(0, 0, 36, 24, 0, 5).edges("|Z").fillet(5)
    part = part.union(cylinder(0, 0, 14, 4.8, 5.2))
    part = part.cut(d_bore(4.2, 1.65, 1.8, 10))
    part = holes(part, [(-13, 0), (13, 0)], 2.65)
    return part.cut(side_hole(1.45, 0, 7.25, 2.65, 8).rotate((0, 0, 0), (0, 0, 1), 90))


def tool_blank():
    part = slab(0, 0, 36, 24, 0, 3.6).edges("|Z").fillet(5)
    return holes(part, [(x, 0) for x in (-13, 13)], 3.35)


def pointer():
    stem = cq.Solid.makeCone(7, 2, 34, cq.Vector(0, 0, 3.4))
    return tool_blank().union(stem)


def boom_rail():
    profile = [(5, -15), (12, -19), (37, -21), (65, -17), (94, -13),
               (105, -15), (113, -12), (113, 12), (105, 15), (94, 13),
               (65, 17), (37, 21), (12, 19), (5, 15)]
    part = polygon(profile, 4.5)
    windows = [[(23, -12), (43, -14), (37, 12), (23, 12)],
               [(47, 12), (54, -11), (77, -8), (80, 8)],
               [(86, -7), (97, -6), (99, 6), (86, 7)]]
    for outline in windows:
        part = part.cut(polygon(outline, 7, -1).edges("|Z").fillet(2))
    points = [(14.5, z) for z in (-11, 11)] + [(109.5, z) for z in (-9.5, 9.5)]
    part = holes(part, points, 3.45)
    for x, y in points:
        for z, direction in [(0, 1), (4.5, -1)]:
            seat = cq.Solid.makeCone(3.15, 1.725, 1.425, cq.Vector(x, y, z),
                                     cq.Vector(0, 0, direction))
            part = part.cut(seat)
    return holes(part, [(45, 0), (103, 0)], 2.65)


def cable_clip():
    part = slab(0, 0, 18, 10, 0, 5).edges("|Z").fillet(2)
    part = part.cut(slab(4, 0, 5.5, 12, 2.3, 4))
    return holes(part, [(-5, 0)], 3.4)


def wrist_motor_block():
    part = slab(0, 0, 39.4, 34, 0, 7).edges("|Z").fillet(2.5)
    part = holes(part, [(0, 0)], 7.5)
    part = holes(part, [(0, 0)], 25.7, 3.5, 5)
    part = holes(part, [(0, -8.5), (0, 8.5)], 3.35)
    part = holes(part, [(0, -8.5), (0, 8.5)], 6.2, -1, 2.4)
    for y in (-9.5, 9.5):
        part = part.cut(side_hole(-20, y, 3.5, 2.7, 7.5))
        part = part.cut(side_hole(12.5, y, 3.5, 2.7, 7.5))
    return part


def shaft_fit_coupon():
    part = slab(0, 0, 35, 13, 0, 5).edges("|Z").fillet(2)
    for x, diameter, flat in [(-11, 4.05, 1.55), (0, 4.2, 1.65), (11, 4.35, 1.75)]:
        part = part.cut(d_bore(diameter, flat, -1, 7).translate((x, 0, 0)))
    return part


def case(encoder=False):
    part = slab(0, 0, CASE_SIZE, CASE_SIZE, 0, CASE_HEIGHT).edges("|Z").fillet(3)
    cavity = slab(0, 0, 123.6, 123.6, 2.4, CASE_HEIGHT).edges("|Z").fillet(2)
    part = part.cut(cavity)
    for x, y in CASE_POSTS:
        # Corner posts touch both side walls.
        part = part.union(slab(x * 1.03448, y * 1.03448, 6, 6, 1, CASE_HEIGHT - 1))
        part = part.union(cylinder(x, y, 9, 1, CASE_HEIGHT - 1))
    part = holes(part, CASE_POSTS, 2.65, CASE_HEIGHT - 9, 12)

    if encoder:
        for x, y in ENCODER_POSTS:
            part = part.union(cylinder(x, y, 7.2, 2.2, 7.8))
        part = holes(part, ENCODER_POSTS, 2.65, 3, 9)
        side_ports = [(-63, -3, 54, 14), (63, 15, 23, 13)]
        end_ports = [(-43, -63, 18, 9), (34.62, -63, 18, 9), (24, 63, 32, 18)]
    else:
        # Float the standoffs on the crossed zip-tie slots to match each PCB.
        for x in range(-48, 49, 16):
            for y in range(-48, 49, 16):
                part = part.cut(slab(x, y, 10, 3.25, -1, 5))
            for y in range(-40, 41, 16):
                part = part.cut(slab(x, y, 3.25, 9, -1, 5))
        side_ports = [(-63, -34, 22, 9), (-63, 24, 30, 12),
                      (63, -34, 22, 9), (63, 24, 30, 12)]
        end_ports = [(x, y, 36, 17) for x in (-25, 25) for y in (-63, 63)]
    for x, y, width, bottom in side_ports:
        part = part.cut(slab(x, y, 8, width, bottom, CASE_HEIGHT - bottom + 1))
    for x, y, width, bottom in end_ports:
        part = part.cut(slab(x, y, width, 8, bottom, CASE_HEIGHT - bottom + 1))
    # Floor ties inside the perimeter unload the plug and give the lead a service loop.
    for x, y in [(-56, -23), (-56, 26), (56, -26), (56, 26), (-29, 56), (-29, -56)]:
        part = part.cut(slab(x, y, 3.25, 9, -1, 5))
    return part


def case_lid():
    part = slab(0, 0, CASE_SIZE, CASE_SIZE, 0, 2.4).edges("|Z").fillet(3)
    part = holes(part, CASE_POSTS, 3.35)
    for x in (-34, -24, 24, 34):
        for y in (-30, 0, 30):
            part = part.cut(slab(x, y, 3.6, 19, -1, 5).edges("|Z").fillet(1.5))
    return part


def board_saddle():
    part = slab(0, 0, 20, 10, 0, 2.4).edges("|Z").fillet(1.8)
    part = part.union(cylinder(0, 0, 8, 2.2, 7.8))
    return holes(holes(part, [(-6, 0), (6, 0)], 2.65, -1, 5), [(0, 0)], 2.65, 3, 9)


def case_link():
    part = slab(0, 0, 26, 9, 0, 2.4).edges("|Z").fillet(2)
    return holes(part, [(-8, 0), (8, 0)], 3.35)


def coupon():
    part = slab(0, 0, 30, 16, 0, 3.5).edges("|Z").fillet(2)
    part = holes(holes(part, [(0, 0)], 7.5), [(-8.5, 0), (8.5, 0)], 3.35)
    return holes(part, [(-8.5, 0), (8.5, 0)], 6.2, 2.1, 2)


def assembly(parts):
    colors = {"base": "#2d3949", "arm": "#317d91", "tool": "#e9a852",
              "box": "#36495f", "lid": "#699291", "metal": "#aeb9cc"}
    result = cq.Assembly(name="Team103")

    def add(model, name, group):
        color = colors[group].lstrip("#")
        rgb = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        result.add(model, name=name, color=cq.Color(*rgb))

    add(parts["01_base"], "Base", "base")
    add(pitch_side(parts["02_pitch_motor_tower"], -30), "Pitch tower", "base")
    add(pitch_side(parts["03_pitch_bearing_tower"], 26.5), "Bearing tower", "base")
    add(roll_side(parts["04_roll_cradle"]), "Roll motor cradle", "arm")
    add(pitch_side(parts["05_pitch_spacer"], 19.7), "Pivot spacer", "metal")
    add(pitch_side(parts["15_boom_rail"], -24.2), "Left truss rail", "arm")
    add(pitch_side(parts["15_boom_rail"], 19.7), "Right truss rail", "arm")
    add(roll_side(parts["16_wrist_motor_block"], NOSE_FRONT), "Wrist motor plate", "base")
    add(roll_side(parts["06_roll_tool_receiver"], TOOL_FACE), "Tool receiver", "tool")
    add(roll_side(parts["07_demo_pointer"], TOOL_FACE).rotate(
        (0, TOOL_FACE, Z_PITCH), (1, TOOL_FACE, Z_PITCH), 180),
        "Demo pointer", "tool")
    add(pitch_side(cylinder(0, 0, 25, -54, 54), -30), "E-S pitch envelope", "metal")
    add(roll_side(cylinder(0, 0, 25, 0, 54), 109.5), "E-S roll envelope", "metal")
    add(pitch_side(parts["18_printed_pitch_hub"], -25.7), "Printed pitch hub", "arm")
    add(pitch_side(cylinder(0, 0, 5, 0, 25), 8), "M5 pitch bolt envelope", "metal")
    for index, (x, y) in enumerate([(182, -66), (314, -66), (182, 66), (314, 66)], 1):
        bay = parts["08_encoder_case"] if index == 1 else parts["09_universal_case"]
        add(bay.translate((x, y, 0)), f"Bay {index}", "box")
        add(parts["10_vented_lid"].translate((x, y, CASE_HEIGHT)), f"Lid {index}", "lid")
    for index, (x, y) in enumerate([(248, y) for y in (-124, 124)], 1):
        add(parts["12_enclosure_link"].translate((x, y, 41.4)), f"X link {index}", "arm")
    for index, (x, y) in enumerate([(x, 0) for x in (124, 372)], 1):
        link = parts["12_enclosure_link"].rotate((0, 0, 0), (0, 0, 1), 90)
        add(link.translate((x, y, 41.4)), f"Y link {index}", "arm")
    return result


def check_motion(parts):
    stationary = [
        parts["01_base"], pitch_side(parts["02_pitch_motor_tower"], -30),
        pitch_side(parts["03_pitch_bearing_tower"], 26.5),
        pitch_side(cylinder(0, 0, 25, -54, 54), -30),
    ]
    pitch_axis = ((0, 0, Z_PITCH), (1, 0, Z_PITCH))
    roll_axis = ((0, 0, Z_PITCH), (0, 1, Z_PITCH))
    moving = [
        roll_side(parts["04_roll_cradle"]), roll_side(cylinder(0, 0, 25, 0, 54), 109.5),
        pitch_side(parts["18_printed_pitch_hub"], -25.7),
    ]
    moving.extend([pitch_side(parts["15_boom_rail"], x) for x in (-24.2, 19.7)])
    moving.append(roll_side(parts["16_wrist_motor_block"], NOSE_FRONT))
    rotor_envelope = roll_side(cylinder(0, 0, 44, 0, 10), TOOL_FACE)
    pointer_envelope = roll_side(cylinder(0, 0, 44, 0, 38), TOOL_FACE + 38)
    moving.extend([rotor_envelope, pointer_envelope])
    for angle in range(-15, 76, 5):
        for moving_part in moving:
            pose = moving_part.rotate(*pitch_axis, angle)
            for fixed_part in stationary:
                assert pose.intersect(fixed_part).val().Volume() < 0.05, ("pitch", angle)

    rotor_part = roll_side(parts["06_roll_tool_receiver"], TOOL_FACE)
    arm = moving[5]
    for angle in range(-45, 46, 5):
        assert rotor_part.rotate(*roll_axis, angle).intersect(arm).val().Volume() < 0.05
    print("Sampled pitch -15 to +75 and roll -45 to +45 degrees in 5 degree steps.", flush=True)


def main():
    specifications = {
        "01_base": (base(), 1), "02_pitch_motor_tower": (tower(True), 1),
        "03_pitch_bearing_tower": (tower(False), 1), "04_roll_cradle": (cradle(), 1),
        "05_pitch_spacer": (pitch_spacer(), 1), "06_roll_tool_receiver": (rotor(), 1),
        "07_demo_pointer": (pointer(), 1), "08_encoder_case": (case(True), 1),
        "09_universal_case": (case(), 3), "10_vented_lid": (case_lid(), 4),
        "11_universal_board_saddle": (board_saddle(), 12),
        "12_enclosure_link": (case_link(), 4), "13_motor_fit_coupon": (coupon(), 1),
        "14_blank_tool_template": (tool_blank(), 0),
        "15_boom_rail": (boom_rail(), 2), "16_wrist_motor_block": (wrist_motor_block(), 1),
        "17_shaft_fit_coupon": (shaft_fit_coupon(), 1),
        "18_printed_pitch_hub": (pitch_drive(), 1),
        "19_rail_cable_clip": (cable_clip(), 2),
    }
    parts = {name: item[0] for name, item in specifications.items()}
    for folder in ("STL", "STEP"):
        (ROOT / folder).mkdir(exist_ok=True)
    with (ROOT / "Print-manifest.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(["Part", "Qty", "X mm", "Y mm", "Z mm", "Solid PLA g each", "Mesh"])
        for name, (part, quantity) in specifications.items():
            assert len(part.solids().vals()) == 1 and part.val().isValid(), name
            mesh_path = ROOT / "STL" / f"{name}.stl"
            cq.exporters.export(part, str(mesh_path), tolerance=0.055, angularTolerance=0.12)
            cq.exporters.export(part, str(ROOT / "STEP" / f"{name}.step"))
            mesh = trimesh.load_mesh(mesh_path)
            assert mesh.is_watertight and mesh.is_winding_consistent, name
            assert mesh.volume > 0 and abs(mesh.bounds[0, 2]) < 0.01, name
            dims = [round(value, 2) for value in mesh.extents]
            grams = round(part.val().Volume() * 0.00124, 1)
            writer.writerow([name, quantity, *dims, grams, "Watertight"])
            print(name, quantity, dims, grams, flush=True)
    check_motion(parts)
    assembly(parts).export(str(ROOT / "Team103-assembly.step"))


if __name__ == "__main__":
    main()
