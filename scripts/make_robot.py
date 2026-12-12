"""Write a copy of the Open Duck Mini robot description with different leg proportions.

Usage:  python make_robot.py <source.urdf> <output.urdf> <info.json> [--upper 1.25] [--lower 1.25] [--hip-width 0.0]

  --upper      length of the upper leg (hip to knee) relative to stock
  --lower      length of the lower leg (knee to ankle) relative to stock
  --hip-width  extra sideways distance of each hip from the centre [m]

What it changes, per stretched leg segment:
  * the next joint (knee or ankle) moves further out along the segment;
  * the servo fixed to the far end of the segment moves with it, unchanged;
  * the printed parts (sheets, spacer, cover) are stretched along the segment;
  * mass, centre of mass and inertia are re-estimated (see SERVO_MASS and stretch_inertia).

The mass estimate is an approximation: each segment is treated as one servo of fixed mass plus printed
structure whose mass grows in proportion to its length.

Plain Python, no dependencies, so it runs with any interpreter.
"""

import argparse
import json
import math
import xml.etree.ElementTree as ET

SERVO_MASS = 0.055  # [kg] one STS3215-class servo; does not change when a segment is stretched
SERVO_PARTS = ("wj-wk00", "palonier")  # mesh names that belong to a servo (case and horns)
SEGMENTS = {  # dial -> joints whose child link is the segment to stretch
    "upper": ("left_hip_pitch", "right_hip_pitch"),
    "lower": ("left_knee", "right_knee"),
}
HOME = {"hip_pitch": 0.63, "knee": 1.37}  # [rad] magnitudes of the standing pose, for the spawn height


def vec(text):
    return [float(x) for x in text.split()]


def fmt(v):
    return " ".join(repr(float(x)) for x in v)


def rot(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_vec(a, v):
    return [sum(a[i][k] * v[k] for k in range(3)) for i in range(3)]


def transpose(a):
    return [[a[j][i] for j in range(3)] for i in range(3)]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def add_scaled(v, a, k):
    return [v[i] + k * a[i] for i in range(3)]


def stretch_inertia(inertia, axis, s, mass_ratio):
    """Inertia of a body stretched by ``s`` along ``axis`` (affine stretch of its mass), times ``mass_ratio``."""
    full = [
        [inertia["ixx"], inertia["ixy"], inertia["ixz"]],
        [inertia["ixy"], inertia["iyy"], inertia["iyz"]],
        [inertia["ixz"], inertia["iyz"], inertia["izz"]],
    ]
    trace = full[0][0] + full[1][1] + full[2][2]
    cov = [[(trace / 2 if i == j else 0.0) - full[i][j] for j in range(3)] for i in range(3)]
    st = [[(1.0 if i == j else 0.0) + (s - 1) * axis[i] * axis[j] for j in range(3)] for i in range(3)]
    cov = mat_mul(mat_mul(st, cov), st)
    trace = cov[0][0] + cov[1][1] + cov[2][2]
    new = [[((trace if i == j else 0.0) - cov[i][j]) * mass_ratio for j in range(3)] for i in range(3)]
    return {"ixx": new[0][0], "ixy": new[0][1], "ixz": new[0][2], "iyy": new[1][1], "iyz": new[1][2], "izz": new[2][2]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("output")
    ap.add_argument("info")
    ap.add_argument("--upper", type=float, default=1.0)
    ap.add_argument("--lower", type=float, default=1.0)
    ap.add_argument("--hip-width", type=float, default=0.0)
    args = ap.parse_args()

    tree = ET.parse(args.source)
    robot = tree.getroot()
    links = {link.get("name"): link for link in robot.findall("link")}
    joints = {j.get("name"): j for j in robot.findall("joint")}
    by_child = {j.find("child").get("link"): j for j in robot.findall("joint")}
    by_parent = {}
    for j in robot.findall("joint"):
        by_parent.setdefault(j.find("parent").get("link"), []).append(j)

    def world_rot(link_name):
        """Orientation of a link frame in the body frame, with every joint at zero (legs straight down)."""
        if link_name not in by_child:
            return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        j = by_child[link_name]
        return mat_mul(world_rot(j.find("parent").get("link")), rot(*vec(j.find("origin").get("rpy", "0 0 0"))))

    info = {"upper": args.upper, "lower": args.lower, "hip_width": args.hip_width, "segments": {}}
    lengths = {}
    for dial, joint_names in SEGMENTS.items():
        s = getattr(args, dial)
        for jn in joint_names:
            link_name = joints[jn].find("child").get("link")
            link = links[link_name]
            axis = mat_vec(transpose(world_rot(link_name)), [0.0, 0.0, -1.0])  # "down the leg" in the link frame
            children = [c for c in by_parent.get(link_name, []) if c.get("type") != "fixed"]
            assert len(children) == 1, f"{link_name}: expected one moving child joint"
            child_origin = children[0].find("origin")
            length = dot(vec(child_origin.get("xyz")), axis)
            lengths[dial] = length
            extra = (s - 1.0) * length
            inertial = link.find("inertial")
            mass = float(inertial.find("mass").get("value"))
            info["segments"][jn] = {"link": link_name, "length": length, "new_length": length * s, "mass": mass}
            if s == 1.0:
                info["segments"][jn]["new_mass"] = mass
                continue

            # 1) the next joint moves out
            child_origin.set("xyz", fmt(add_scaled(vec(child_origin.get("xyz")), axis, extra)))

            # 2) shapes: the far-end servo moves, printed parts stretch about the near joint
            for kind in ("visual", "collision"):
                for el in link.findall(kind):
                    mesh = el.find("geometry/mesh")
                    origin = el.find("origin")
                    xyz = vec(origin.get("xyz"))
                    if any(tag in mesh.get("filename").lower() for tag in SERVO_PARTS):
                        origin.set("xyz", fmt(add_scaled(xyz, axis, extra)))
                        continue
                    origin.set("xyz", fmt(add_scaled(xyz, axis, (s - 1.0) * dot(xyz, axis))))
                    local = mat_vec(transpose(rot(*vec(origin.get("rpy", "0 0 0")))), axis)  # axis in mesh frame
                    k = max(range(3), key=lambda i: abs(local[i]))
                    assert abs(abs(local[k]) - 1.0) < 1e-6, f"{mesh.get('filename')}: not aligned with the leg"
                    scale = vec(mesh.get("scale", "1 1 1"))
                    scale[k] *= s
                    mesh.set("scale", fmt(scale))

            # 3) mass, centre of mass, inertia
            assert vec(inertial.find("origin").get("rpy", "0 0 0")) == [0.0, 0.0, 0.0]
            com = vec(inertial.find("origin").get("xyz"))
            t = dot(com, axis)
            structure = mass - SERVO_MASS
            assert structure > 0, f"{link_name}: lighter than one servo"
            t_servo = 0.8 * length
            t_structure = (mass * t - SERVO_MASS * t_servo) / structure
            new_mass = SERVO_MASS + s * structure
            new_t = (SERVO_MASS * (t_servo + extra) + s * structure * s * t_structure) / new_mass
            inertial.find("mass").set("value", repr(new_mass))
            inertial.find("origin").set("xyz", fmt(add_scaled(com, axis, new_t - t)))
            old = {k: float(v) for k, v in inertial.find("inertia").attrib.items()}
            for k, v in stretch_inertia(old, axis, s, new_mass / mass).items():
                inertial.find("inertia").set(k, repr(v))
            info["segments"][jn]["new_mass"] = new_mass

    if args.hip_width:
        for jn in ("left_hip_yaw", "right_hip_yaw"):
            origin = joints[jn].find("origin")
            xyz = vec(origin.get("xyz"))
            xyz[1] += math.copysign(args.hip_width, xyz[1])
            origin.set("xyz", fmt(xyz))

    # Standing height: how much higher the hips sit in the standing pose than on the stock robot.
    shin_tilt = HOME["knee"] - HOME["hip_pitch"]
    rise = (args.upper - 1.0) * lengths["upper"] * math.cos(HOME["hip_pitch"])
    rise += (args.lower - 1.0) * lengths["lower"] * math.cos(shin_tilt)
    info["spawn_height"] = round(0.16 + rise, 4)  # [m] stock spawn height is 0.16
    info["mass"] = sum(float(link.find("inertial/mass").get("value")) for link in robot.findall("link"))

    tree.write(args.output, encoding="utf-8", xml_declaration=True)
    with open(args.info, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
