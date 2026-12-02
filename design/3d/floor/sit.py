"""
Seat a rigged, standing photoscan (Renderpeople "rigged" A-pose) on the office chair and bake the pose into its mesh.

Works in the seat's own frame: the chair's centre is the origin on the floor, the person faces -Y, the desk is ahead.
Arms and legs are placed with an analytic two-bone solve (hands on the keyboard, feet flat on the floor), the spine and
head lean in a little towards the screen, then the armature is baked away so the result is a plain, static mesh.

The Renderpeople rig comes from 3ds Max: every bone's tail points along +Y whatever the limb does, so the tails are
first re-aimed at each bone's child (the rest pose and the skinning do not change, only Blender's notion of the bone's
direction).
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

# Each bone's tail goes to this child's head (only the bones the pose drives, plus their chains).
CHILD = {
    "spine_01": "spine_02", "spine_02": "spine_03", "spine_03": "neck", "neck": "head", "head": "head_end",
    **{f"{b}_{s}": f"{c}_{s}" for s in "lr" for b, c in (
        ("upperleg", "lowerleg"), ("lowerleg", "foot"), ("foot", "ball"),
        ("upperarm", "lowerarm"), ("lowerarm", "hand"), ("hand", "middle_01"),
        *((f"{f}_0{i}", f"{f}_0{i + 1}" if i < 3 else f"{f}_end") for f in ("thumb", "index", "middle", "ring", "pinky") for i in (1, 2, 3)),
    )},
}

# The seated poses, in metres in the seat frame (person faces -Y, their left is +X). "type" is tuned against
# office_chair() and desk() in build_scene.py: keyboard centre 0.5 m ahead at 0.78 m, desk front edge 0.3 m ahead.
# "phone" is the owner at the executive desk (edge 0.375 m ahead, top 0.77 m, phone 0.57 m ahead on the right):
# the right hand comes down onto the handset while the left rests on the desk.
PELVIS_Y = 0.05        # hip joint a little behind the seat centre: sitting back in the chair
SINK = 0.015           # how far the buttocks press into the cushion
POSES = {
    "type": dict(
        lean=(3, 4, 5),            # forward lean of spine_01..03, degrees
        neck=4, head=8, turn=0,    # neck and head tilt towards the screen; turn: head to the right (+) in degrees
        feet=(0.12, -0.50),        # ankles: half-spread and how far ahead of the seat centre
        # per hand: wrist (x, y), first-guess wrist z, where the fingertip joints settle (z), finger direction, and
        # finger curl per joint in degrees
        hands={"l": ((0.15, -0.37), 0.835, 0.795, (-0.12, -1, -0.10), (8, 14, 12)),
               "r": ((-0.15, -0.37), 0.835, 0.795, (0.12, -1, -0.10), (8, 14, 12))},
    ),
    "phone": dict(
        lean=(5, 6, 7), neck=3, head=10, turn=15,
        feet=(0.14, -0.46),
        hands={"l": ((0.15, -0.44), 0.80, 0.779, (-0.35, -1, -0.05), (10, 18, 14)),  # lying on the desk by its edge
               "r": ((-0.43, -0.50), 0.85, 0.833, (-0.3, -1, -0.07), (6, 12, 10))},   # lying on the handset (top 0.82)
    ),
}


def is_rig(obj):
    return obj.type == "ARMATURE" and all(b in obj.data.bones for b in ("hip", "upperleg_l", "lowerarm_r", "hand_l"))


def _retail(arm):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for b, c in CHILD.items():
        if b in eb and c in eb and (eb[c].head - eb[b].head).length > 1e-4:
            eb[b].tail = eb[c].head
    bpy.ops.object.mode_set(mode="OBJECT")


def _rot4(r3):
    return r3.to_4x4()


class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.inv = arm.matrix_world.inverted()
        self.w3 = arm.matrix_world.to_3x3().normalized()

    def pb(self, n):
        return self.arm.pose.bones[n]

    def upd(self):
        bpy.context.view_layer.update()

    def head(self, n):
        self.upd()
        return self.arm.matrix_world @ self.pb(n).head

    def length(self, a, b):
        bones = self.arm.data.bones
        return (bones[b].head_local - bones[a].head_local).length * self.arm.matrix_world.to_scale()[0]

    def aim(self, n, want_world):
        """Point bone n along a world direction, with the least twist from its rest orientation."""
        self.upd()
        p = self.pb(n)
        rest = p.bone.matrix_local
        rest_dir = (p.bone.tail_local - p.bone.head_local).normalized()
        want = (self.w3.inverted() @ want_world).normalized()
        q = rest_dir.rotation_difference(want)
        p.matrix = Matrix.Translation(p.head.copy()) @ _rot4(q.to_matrix()) @ _rot4(rest.to_3x3())

    def turn(self, n, angle, axis_world):
        """Rotate bone n (and so its children) about a world axis through its head, from where it is now."""
        self.upd()
        p = self.pb(n)
        axis = (self.w3.inverted() @ axis_world).normalized()
        p.matrix = Matrix.Translation(p.head.copy()) @ _rot4(Matrix.Rotation(angle, 3, axis)) @ _rot4(p.matrix.to_3x3())

    def frame(self, n, along_world, across_world, along_rest, across_rest):
        """Orient bone n so its rest (along, across) directions match the given world ones: controls twist too."""
        self.upd()
        p = self.pb(n)

        def basis(a, c):
            a = a.normalized()
            c = (c - a * a.dot(c)).normalized()
            return Matrix((a, c, a.cross(c))).transposed()

        r = basis(self.w3.inverted() @ along_world, self.w3.inverted() @ across_world) @ basis(along_rest, across_rest).inverted()
        p.matrix = Matrix.Translation(p.head.copy()) @ _rot4(r) @ _rot4(p.bone.matrix_local.to_3x3())

    def two_bone(self, upper, lower, end, target, pole):
        """Analytic IK: bend upper/lower so the head of `end` reaches target, the middle joint towards pole."""
        a = self.head(upper)
        l1, l2 = self.length(upper, lower), self.length(lower, end)
        d = target - a
        dist = min(max(d.length, abs(l1 - l2) + 1e-3), (l1 + l2) * 0.995)
        u = d.normalized()
        target = a + u * dist
        cos_a = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
        side = (pole - u * pole.dot(u)).normalized()
        mid = a + u * (l1 * cos_a) + side * (l1 * math.sqrt(max(0.0, 1 - cos_a * cos_a)))
        self.aim(upper, mid - a)
        self.aim(lower, target - self.head(lower))


def _points(objs, test=None):
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        for v in me.vertices:
            p = mw @ v.co
            if test is None or test(p):
                out.append(p)
        ev.to_mesh_clear()
    return out


def _pose(rig, pose):
    """Apply the seated pose. Assumes the rig is already placed with its pelvis over the seat."""
    spec = POSES[pose["name"]]
    for b in rig.arm.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    x, z = Vector((1, 0, 0)), Vector((0, 0, 1))
    for n, deg in zip(("spine_01", "spine_02", "spine_03"), spec["lean"]):
        rig.turn(n, math.radians(deg), x)
    rig.turn("neck", math.radians(spec["neck"]), x)
    rig.turn("head", math.radians(spec["head"]), x)
    if spec["turn"]:
        rig.turn("neck", -math.radians(spec["turn"]) / 2, z)
        rig.turn("head", -math.radians(spec["turn"]) / 2, z)
    for s, sx in (("l", 1), ("r", -1)):
        ankle = Vector((sx * spec["feet"][0], spec["feet"][1], pose["ankle_z"]))
        rig.two_bone(f"upperleg_{s}", f"lowerleg_{s}", f"foot_{s}", ankle, Vector((0, -1, 0.4)))
        # Foot flat on the floor and pointing ahead.
        bones = rig.arm.data.bones
        along = bones[f"ball_{s}"].head_local - bones[f"foot_{s}"].head_local
        across = Vector((1, 0, 0))
        flat = rig.w3 @ along  # as it stands: sole flat on the floor
        rig.frame(f"foot_{s}", Vector((sx * 0.08 * flat.length, flat.y, flat.z)), across, along, across)
        # Arm: elbow down by the side, wrist at its target.
        (wx, wy), _, _, fingers, curl = spec["hands"][s]
        rig.two_bone(f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}", Vector((wx, wy, pose[f"wrist_z_{s}"])),
                     Vector((sx * 0.35, 0.4, -1)))
        # Hand palm down, fingers along `fingers`, thumb towards the middle.
        h = {k: bones[f"{k}_{s}"].head_local for k in ("hand", "middle_01", "index_01", "pinky_01")}
        rig.frame(f"hand_{s}", Vector(fingers), Vector((-sx, 0, 0)),
                  h["middle_01"] - h["hand"], h["index_01"] - h["pinky_01"])
        rig.upd()
        along_w = (rig.head(f"middle_01_{s}") - rig.head(f"hand_{s}")).normalized()
        curl_axis = along_w.cross(Vector((0, 0, -1))).normalized()
        for f in ("index", "middle", "ring", "pinky"):
            for i, deg in enumerate(curl, 1):
                rig.turn(f"{f}_0{i}_{s}", math.radians(deg), curl_axis)
    rig.upd()


def _material(meshes, scan_path):
    """The FBX brings only the colour map. Add the scan's normal and gloss maps when they sit next to it."""
    for o in meshes:
        for slot in o.material_slots:
            m = slot.material
            if not m or not m.use_nodes:
                continue
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            dif = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and "_dif" in n.image.filepath), None)
            if not bsdf or not dif:
                continue
            base = bpy.path.abspath(dif.image.filepath).replace("_dif", "_{}")
            bsdf.inputs["Specular IOR Level"].default_value = 0.35
            if os.path.exists(base.format("norm")) and not bsdf.inputs["Normal"].is_linked:
                t = nt.nodes.new("ShaderNodeTexImage")
                t.image = bpy.data.images.load(base.format("norm"), check_existing=True)
                t.image.colorspace_settings.name = "Non-Color"
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nt.links.new(t.outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            if os.path.exists(base.format("gloss")) and not bsdf.inputs["Roughness"].is_linked:
                t = nt.nodes.new("ShaderNodeTexImage")
                t.image = bpy.data.images.load(base.format("gloss"), check_existing=True)
                t.image.colorspace_settings.name = "Non-Color"
                inv = nt.nodes.new("ShaderNodeMath")
                inv.operation = "SUBTRACT"
                inv.inputs[0].default_value = 1.0
                nt.links.new(t.outputs["Color"], inv.inputs[1])
                rng = nt.nodes.new("ShaderNodeMapRange")  # skin and cloth: keep it from going mirror-glossy
                rng.inputs["To Min"].default_value = 0.35
                rng.inputs["To Max"].default_value = 0.95
                nt.links.new(inv.outputs["Value"], rng.inputs["Value"])
                nt.links.new(rng.outputs["Result"], bsdf.inputs["Roughness"])


def sit(tops, seat_z, scan_path="", pose="type"):
    """Seat the rig found in `tops` and bake it. Returns the new top-level objects (static meshes), placed in the
    seat frame, plus a report dict. Returns None if `tops` holds no Renderpeople-style rig."""
    arm = next((o for o in tops if is_rig(o)), None)
    if arm is None:
        return None
    meshes = [o for o in arm.children_recursive if o.type == "MESH"]
    _material(meshes, scan_path)
    _retail(arm)
    rig = Rig(arm)

    # Pelvis over the seat, then settle: buttocks onto the cushion, shoes onto the floor.
    hip = rig.head("hip")
    arm.location += Vector((0, PELVIS_Y, seat_z + 0.10)) - hip
    spec = POSES[pose]
    pose = {"name": pose, "ankle_z": rig.head("foot_l").z - min(p.z for p in _points(meshes)),  # rest ankle above soles
            **{f"wrist_z_{s}": spec["hands"][s][1] for s in "lr"}}
    for _ in range(3):
        rig.upd()
        rig = Rig(arm)
        _pose(rig, pose)
        seat = _points(meshes, lambda p: abs(p.x) < 0.24 and -0.24 < p.y < 0.22 and p.z > seat_z - 0.2)
        bottom = min(p.z for p in seat)
        arm.location.z += (seat_z - SINK) - bottom
        rig.upd()
        rig = Rig(arm)
        _pose(rig, pose)
        sole = min(p.z for p in _points(meshes, lambda p: p.y < -0.2))
        pose["ankle_z"] -= sole
        rig = Rig(arm)
        _pose(rig, pose)
        for s in "lr":  # fingertips onto the keys, the desk or the handset
            tips = min(rig.head(f"{f}_end_{s}").z for f in ("index", "middle", "ring"))
            pose[f"wrist_z_{s}"] += spec["hands"][s][2] - tips
        rig = Rig(arm)
        _pose(rig, pose)
    pts = _points(meshes)
    seat = _points(meshes, lambda p: abs(p.x) < 0.24 and -0.24 < p.y < 0.22 and p.z > seat_z - 0.2)
    hands = [rig.head(f"middle_end_{s}") for s in "lr"]
    report = dict(
        height=max(p.z for p in pts),
        standing=(arm.data.bones["head_end"].head_local.z * arm.matrix_world.to_scale()[0]),
        seat=min(p.z for p in seat),
        floor=min(p.z for p in pts),
        back=max(p.y for p in seat),
        fingertips=[tuple(round(c, 3) for c in h) for h in hands],
    )

    # Bake: each mesh takes its posed shape, the armature goes.
    dg = bpy.context.evaluated_depsgraph_get()
    baked = []
    for o in meshes:
        mw = o.matrix_world.copy()
        new = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        o.modifiers.clear()
        old = o.data
        o.data = new
        if old.users == 0:
            bpy.data.meshes.remove(old)
        o.parent = None
        o.matrix_world = mw
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        baked.append(o)
    for o in [arm, *[c for c in arm.children_recursive if c not in baked]]:
        bpy.data.objects.remove(o, do_unlink=True)
    return baked, report


def darken_back(tops, amount=0.1):
    """Darken the light back panel of a waistcoat (Eric's satin lining reads as a bare patch from behind the chair).

    Marks the middle of the back of the torso, away from the arms and the collar, on the rest pose, then in the
    shader darkens only the light pixels inside that area, so the dark side panels, the shirt and the weave stay as
    scanned. Call before sit(): it needs the rest pose and the skin weights."""
    arm = next((o for o in tops if is_rig(o)), None)
    if arm is None:
        return 0
    marked = 0
    for o in [c for c in arm.children_recursive if c.type == "MESH"]:
        mw = o.matrix_world
        arm_groups = {g.index for g in o.vertex_groups if g.name.startswith(("upperarm", "lowerarm", "hand", "shoulder"))}
        hip_z = (arm.matrix_world @ arm.pose.bones["hip"].head).z
        neck_z = (arm.matrix_world @ arm.pose.bones["neck"].head).z
        attr = o.data.attributes.get("back_panel") or o.data.attributes.new("back_panel", "FLOAT", "POINT")
        for v in o.data.vertices:
            p = mw @ v.co
            w_arm = sum(g.weight for g in v.groups if g.group in arm_groups)
            on = p.y > -0.02 and abs(p.x) < 0.22 and hip_z - 0.22 < p.z < neck_z + 0.01 and w_arm < 0.6
            attr.data[v.index].value = 1.0 if on else 0.0
            marked += on
        for slot in o.material_slots:
            m = slot.material
            nt = m.node_tree if m and m.use_nodes else None
            bsdf = nt and next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf or not bsdf.inputs["Base Color"].is_linked:
                continue
            src = bsdf.inputs["Base Color"].links[0].from_socket
            area = nt.nodes.new("ShaderNodeAttribute")
            area.attribute_name = "back_panel"
            lum = nt.nodes.new("ShaderNodeRGBToBW")
            nt.links.new(src, lum.inputs["Color"])
            key = nt.nodes.new("ShaderNodeMapRange")  # black cloth (about 0.03) untouched, the panel and its shaded edges fully
            key.inputs["From Min"].default_value = 0.055
            key.inputs["From Max"].default_value = 0.11
            nt.links.new(lum.outputs["Val"], key.inputs["Value"])
            white = nt.nodes.new("ShaderNodeMapRange")  # but never the white shirt collar above it
            white.inputs["From Min"].default_value = 0.62
            white.inputs["From Max"].default_value = 0.5
            nt.links.new(lum.outputs["Val"], white.inputs["Value"])
            cloth = nt.nodes.new("ShaderNodeMath")
            cloth.operation = "MULTIPLY"
            nt.links.new(key.outputs["Result"], cloth.inputs[0])
            nt.links.new(white.outputs["Result"], cloth.inputs[1])
            both = nt.nodes.new("ShaderNodeMath")
            both.operation = "MULTIPLY"
            nt.links.new(area.outputs["Fac"], both.inputs[0])
            nt.links.new(cloth.outputs["Value"], both.inputs[1])
            dark = nt.nodes.new("ShaderNodeMix")
            dark.data_type = "RGBA"
            dark.blend_type = "MULTIPLY"
            dark.inputs["B"].default_value = (amount, amount, amount, 1)
            nt.links.new(both.outputs["Value"], dark.inputs["Factor"])
            nt.links.new(src, dark.inputs["A"])
            nt.links.new(dark.outputs["Result"], bsdf.inputs["Base Color"])
    return marked
