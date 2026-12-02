"""
Ondra dealership floor: scene builder for Blender 5.2 (bpy).

Builds the showroom used for the scroll-scrubbed floor tour on apps/site:
polished concrete, walnut slat walls, a glass curtain wall onto the night city,
sodium-amber pendants, three cars, six agent desks staffed by frosted-glass figures,
and the owner's glass office at the end of the aisle.

Run (from the repo root, with assets fetched by fetch_assets.py):
    python design/3d/floor/build_scene.py --assets design/3d/assets --save design/3d/floor/floor.blend
Then render stills or the camera path with render.py.

Coordinates: X across the hall (left is negative), Y along it (the aisle runs towards -Y), Z up. Metres.
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent as agent_mod  # noqa: E402
import cars as cars_mod  # noqa: E402
import sit as sit_mod  # noqa: E402

# ---------------------------------------------------------------- args
argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
ap = argparse.ArgumentParser()
ap.add_argument("--assets", required=True)
ap.add_argument("--save", required=True)
ap.add_argument("--screen", default=None, help="Image for the monitor screens (the Ondra inbox)")
ap.add_argument("--story", choices=["people", "glass"], default="people",
                help="people: Ondra answers at reception and routes to people at their desks (2026-11-28); glass: the earlier walk with a frosted-glass agent at every desk")
ap.add_argument("--reception-screen", default=None, help="Image for the reception monitor (defaults to design/3d/screens/ondra-call.png)")
ap.add_argument("--people", default=None, help="Folder of licensed posed people (.blend, .fbx, .glb/.gltf or .obj), matched to Sales, Service and Owner by file name (see load_scans); omitted, the dressed stand-ins are used")
ap.add_argument("--human", default=None, help="MakeHuman base.obj (defaults to <assets>/human/base.obj)")
ap.add_argument("--cars", default=None, help="Folder of production car .blend files (see cars.py); omit to use the CarConcept stand-in")
ap.add_argument("--car-models", default="urus:black,bmw:silver,mustang:bronze,audi:silver", help="model:paint for each showroom slot, in order")
args = ap.parse_args(argv)
A = os.path.abspath(args.assets)

# ---------------------------------------------------------------- reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col_root = scene.collection

# Brand colours (linear-ish approximations of the sRGB tokens)
AMBER = (1.0, 0.52, 0.16)
AI_BLUE = (0.30, 0.50, 1.0)
VIP_RED = (1.0, 0.06, 0.06)
WARM_WHITE = (1.0, 0.86, 0.72)


# ---------------------------------------------------------------- helpers
def link(obj, collection=None):
    (collection or col_root).objects.link(obj)
    return obj


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links


def bsdf_of(m):
    return m.node_tree.nodes["Principled BSDF"]


def img(path, non_color=False):
    i = bpy.data.images.load(path, check_existing=True)
    if non_color:
        i.colorspace_settings.name = "Non-Color"
    return i


def pbr_material(name, tex_prefix, scale=1.0, tint=(1, 1, 1), rough_range=(0.0, 1.0), coat=0.0, coat_rough=0.05, normal_strength=1.0, flatten=0.0, flatten_to=(0.3, 0.3, 0.3)):
    """Principled material from Poly Haven diffuse / normal / roughness maps, mapped in object space."""
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    ext = "jpg"
    d = n.new("ShaderNodeTexImage")
    d.image = img(f"{A}/tex/{tex_prefix}_diff.{ext}")
    d.projection = "BOX"
    d.projection_blend = 0.2
    l.new(mp.outputs["Vector"], d.inputs["Vector"])
    mix = n.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    # Mix has float, vector and colour sockets all named A/B/Result: pick the colour ones.
    col_a = next(i for i in mix.inputs if i.name == "A" and i.type == "RGBA")
    col_b = next(i for i in mix.inputs if i.name == "B" and i.type == "RGBA")
    col_out = next(o for o in mix.outputs if o.name == "Result" and o.type == "RGBA")
    col_b.default_value = (*tint, 1)
    l.new(d.outputs["Color"], col_a)
    if flatten:
        flat = n.new("ShaderNodeMix")
        flat.data_type = "RGBA"
        flat.inputs["Factor"].default_value = flatten
        fa = next(i for i in flat.inputs if i.name == "A" and i.type == "RGBA")
        fb = next(i for i in flat.inputs if i.name == "B" and i.type == "RGBA")
        fo = next(o for o in flat.outputs if o.name == "Result" and o.type == "RGBA")
        fb.default_value = (*flatten_to, 1)
        l.new(col_out, fa)
        col_out = fo
    l.new(col_out, b.inputs["Base Color"])
    r = n.new("ShaderNodeTexImage")
    r.image = img(f"{A}/tex/{tex_prefix}_rough.{ext}", True)
    r.projection = "BOX"
    r.projection_blend = 0.2
    l.new(mp.outputs["Vector"], r.inputs["Vector"])
    mr = n.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = rough_range[0]
    mr.inputs["To Max"].default_value = rough_range[1]
    l.new(r.outputs["Color"], mr.inputs["Value"])
    l.new(mr.outputs["Result"], b.inputs["Roughness"])
    nt = n.new("ShaderNodeTexImage")
    nt.image = img(f"{A}/tex/{tex_prefix}_nor.{ext}", True)
    nt.projection = "BOX"
    nt.projection_blend = 0.2
    l.new(mp.outputs["Vector"], nt.inputs["Vector"])
    nm = n.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    l.new(nt.outputs["Color"], nm.inputs["Color"])
    l.new(nm.outputs["Normal"], b.inputs["Normal"])
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = coat_rough
    return m


def flat_material(name, color, rough=0.5, metal=0.0, emission=None, strength=0.0):
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def emissive(name, color, strength):
    m, n, l = new_mat(name)
    n.remove(n["Principled BSDF"])
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1)
    e.inputs["Strength"].default_value = strength
    l.new(e.outputs["Emission"], n["Material Output"].inputs["Surface"])
    return m


def glass_material(name, rough=0.02, color=(1, 1, 1)):
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Roughness"].default_value = rough
    b.inputs["IOR"].default_value = 1.45
    return m


def box(name, size, loc, mat, bevel=0.0, rot=(0, 0, 0), collection=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        bm = o.modifiers.new("bevel", "BEVEL")
        bm.width = bevel
        bm.segments = 3
        bm.limit_method = "ANGLE"
    o.data.materials.append(mat)
    if collection:
        for c in o.users_collection:
            c.objects.unlink(o)
        collection.objects.link(o)
    return o


def cylinder(name, r, h, loc, mat, verts=48, rot=(0, 0, 0), open_ends=False):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=loc, rotation=rot, end_fill_type="NOTHING" if open_ends else "NGON")
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return o


def parent_to(children, parent):
    for c in children:
        c.parent = parent


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.location = loc
    e.rotation_euler = rot
    link(e)
    return e


def import_gltf(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, loglevel=50)
    return [o for o in bpy.data.objects if o not in before]


def import_single(path):
    """Import a glTF but keep only the asset nearest the origin: some Poly Haven files ship several variants side by side."""
    objs = import_gltf(path)
    tops = [o for o in objs if o.parent is None]
    if len(tops) > 1:
        keep = min(tops, key=lambda o: Vector((o.location.x, o.location.y)).length)
        for t in tops:
            if t is not keep:
                for c in [t, *t.children_recursive]:
                    if c in objs:
                        objs.remove(c)
                    bpy.data.objects.remove(c, do_unlink=True)
        keep.location = (0, 0, keep.location.z)
    return objs


def group(objs, name, loc, rot_z=0.0, scale=1.0):
    root = empty(name)
    for o in objs:
        if o.parent is None:
            o.parent = root
    root.location = loc
    root.rotation_euler = (0, 0, rot_z)
    root.scale = (scale, scale, scale)
    return root


# ---------------------------------------------------------------- materials
M = {
    "floor": pbr_material("Floor concrete", "concrete_floor_02", scale=0.32, tint=(0.62, 0.62, 0.62), rough_range=(0.12, 0.28), coat=0.55, coat_rough=0.04, normal_strength=0.25, flatten=0.4, flatten_to=(0.12, 0.12, 0.125)),
    "walnut": pbr_material("Walnut", "black_walnut_veneer_01", scale=0.9, tint=(0.36, 0.25, 0.18), rough_range=(0.32, 0.55), normal_strength=0.4),
    "walnut_desk": pbr_material("Walnut desk", "black_walnut_veneer_01", scale=0.7, tint=(0.3, 0.2, 0.145), rough_range=(0.18, 0.35), coat=0.35, coat_rough=0.12, normal_strength=0.3),
    "leather": pbr_material("Leather black", "fabric_leather_02", scale=4.0, tint=(0.12, 0.11, 0.1), rough_range=(0.35, 0.6), normal_strength=0.6, flatten=0.85, flatten_to=(0.022, 0.02, 0.019)),
    "metal_black": flat_material("Metal black", (0.02, 0.02, 0.022), rough=0.32, metal=1.0),
    "metal_brushed": flat_material("Metal brushed", (0.6, 0.6, 0.62), rough=0.28, metal=1.0),
    "panel_dark": flat_material("Panel dark", (0.025, 0.022, 0.02), rough=0.8),
    "ceiling": flat_material("Ceiling", (0.05, 0.05, 0.052), rough=0.9),
    "plastic_black": flat_material("Plastic black", (0.015, 0.015, 0.016), rough=0.45),
    "glass": glass_material("Glass wall", rough=0.01),
    "strip": emissive("Light strip", (1.0, 0.8, 0.6), 5.5),
    "pendant_glow": emissive("Pendant glow", AMBER, 45.0),
    "uplight": emissive("Uplight", (1.0, 0.6, 0.28), 7.0),
    "led_red": emissive("VIP LED", VIP_RED, 40.0),
}

# Monitor screens show the real Ondra inbox.
screen_mat, sn, sl = new_mat("Screen")
sn.remove(sn["Principled BSDF"])
se = sn.new("ShaderNodeEmission")
se.inputs["Strength"].default_value = 0.38
if args.screen and os.path.exists(args.screen):
    st = sn.new("ShaderNodeTexImage")
    st.image = img(os.path.abspath(args.screen))
    sl.new(st.outputs["Color"], se.inputs["Color"])
else:
    se.inputs["Color"].default_value = (0.75, 0.82, 1.0, 1)
sl.new(se.outputs["Emission"], sn["Material Output"].inputs["Surface"])

# The reception monitor shows Ondra on a call: its mark, its voice and the live transcript. Rendered into the scene,
# so it lights the counter and reflects in it.
RECEPTION_SCREEN = args.reception_screen or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "screens", "ondra-call.png")
reception_screen_mat, rn, rl = new_mat("Reception screen")
rn.remove(rn["Principled BSDF"])
re_ = rn.new("ShaderNodeEmission")
re_.inputs["Strength"].default_value = 1.1
if os.path.exists(RECEPTION_SCREEN):
    rt = rn.new("ShaderNodeTexImage")
    rt.image = img(os.path.abspath(RECEPTION_SCREEN))
    rl.new(rt.outputs["Color"], re_.inputs["Color"])
else:
    re_.inputs["Color"].default_value = (0.05, 0.07, 0.14, 1)
rl.new(re_.outputs["Emission"], rn["Material Output"].inputs["Surface"])

# Stand-in people: matte clay, plainly unfinished, until the licensed posed people are bought (see README).
def person_material():
    m, n, l = new_mat("Person stand-in")
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.42, 0.36, 0.31, 1)
    b.inputs["Roughness"].default_value = 0.62
    return m


M["person"] = person_material()
M["trail"] = emissive("Ondra trail", (0.16, 0.3, 1.0), 1.3)  # dim and saturated, so it reads periwinkle, not white
M["phone_lit"] = emissive("Phone button", AI_BLUE, 30.0)


# The agents: frosted glass with a soft AI-blue rim. Unmistakably not people.
def agent_material():
    m, n, l = new_mat("Agent frosted glass")
    out = n["Material Output"]
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.92, 0.95, 1.0, 1)
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.34
    b.inputs["IOR"].default_value = 1.35
    em = n.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*AI_BLUE, 1)
    em.inputs["Strength"].default_value = 2.2
    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    ramp = n.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.55
    ramp.inputs["From Max"].default_value = 1.0
    l.new(lw.outputs["Facing"], ramp.inputs["Value"])
    mix = n.new("ShaderNodeMixShader")
    l.new(ramp.outputs["Result"], mix.inputs["Fac"])
    l.new(b.outputs["BSDF"], mix.inputs[1])
    l.new(em.outputs["Emission"], mix.inputs[2])
    l.new(mix.outputs["Shader"], out.inputs["Surface"])
    # faint cool volume so the figure reads as a solid of glass, not a hollow shell
    vol = n.new("ShaderNodeVolumeAbsorption")
    vol.inputs["Color"].default_value = (0.75, 0.85, 1.0, 1)
    vol.inputs["Density"].default_value = 0.6
    l.new(vol.outputs["Volume"], out.inputs["Volume"])
    return m


M["agent"] = agent_material()

# ---------------------------------------------------------------- world: the night city outside
world = bpy.data.worlds.new("Night")
scene.world = world
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
env = wn.new("ShaderNodeTexEnvironment")
env.image = img(f"{A}/hdri/modern_buildings_night_2k.hdr")
wmap = wn.new("ShaderNodeMapping")
wmap.inputs["Rotation"].default_value = (0, 0, math.radians(110))
wtc = wn.new("ShaderNodeTexCoord")
wl.new(wtc.outputs["Generated"], wmap.inputs["Vector"])
wl.new(wmap.outputs["Vector"], env.inputs["Vector"])
wl.new(env.outputs["Color"], wn["Background"].inputs["Color"])
wn["Background"].inputs["Strength"].default_value = 0.14

# ---------------------------------------------------------------- the hall
HALL_X = 6.4
Y0, Y1 = 3.0, -40.0
H = 5.0
L = Y0 - Y1

floor = box("Floor", (2 * HALL_X + 2, L + 4, 0.1), (0, (Y0 + Y1) / 2, -0.05), M["floor"])
box("Ceiling", (2 * HALL_X + 2, L + 4, 0.1), (0, (Y0 + Y1) / 2, H + 0.05), M["ceiling"])

# Linear light strips in two rows down the aisle
for y in range(0, int(Y1) - 2, -4):
    for x in (-2.6, 2.6):
        box(f"Strip {x} {y}", (0.07, 2.8, 0.03), (x, y - 1.2, H - 0.02), M["strip"])

# Right wall: walnut slats over a dark panel, warm grazing uplight at the base
box("Right panel", (0.1, L, H), (HALL_X + 0.05, (Y0 + Y1) / 2, H / 2), M["panel_dark"])
slat = box("Right slats", (0.05, 0.06, H - 0.2), (HALL_X - 0.04, Y0 - 0.2, H / 2), M["walnut"])
arr = slat.modifiers.new("array", "ARRAY")
arr.relative_offset_displace = (0, -2.2, 0)
arr.count = int(L / 0.132)
box("Right uplight", (0.04, L, 0.04), (HALL_X - 0.12, (Y0 + Y1) / 2, 0.03), M["uplight"])

# Back wall: walnut slats behind the owner's office
box("Back panel", (2 * HALL_X, 0.1, H), (0, Y1 - 0.05, H / 2), M["panel_dark"])
bslat = box("Back slats", (0.06, 0.05, H - 0.2), (-HALL_X + 0.1, Y1 + 0.04, H / 2), M["walnut"])
barr = bslat.modifiers.new("array", "ARRAY")
barr.relative_offset_displace = (2.2, 0, 0)
barr.count = int(2 * HALL_X / 0.132)
box("Back uplight", (2 * HALL_X, 0.04, 0.04), (0, Y1 + 0.12, 0.03), M["uplight"])

# Left wall: glass curtain wall onto the night for the showroom half, slats beyond
GLASS_END = -17.0
glass = box("Curtain wall", (0.03, Y0 - GLASS_END, H), (-HALL_X, (Y0 + GLASS_END) / 2, H / 2), M["glass"])
glass.visible_shadow = False
for y in range(int(Y0), int(GLASS_END) - 1, -3):
    box(f"Mullion {y}", (0.08, 0.08, H), (-HALL_X + 0.02, y, H / 2), M["metal_black"])
box("Left panel", (0.1, GLASS_END - Y1, H), (-HALL_X - 0.05, (GLASS_END + Y1) / 2, H / 2), M["panel_dark"])
lslat = box("Left slats", (0.05, 0.06, H - 0.2), (-HALL_X + 0.04, GLASS_END - 0.2, H / 2), M["walnut"])
larr = lslat.modifiers.new("array", "ARRAY")
larr.relative_offset_displace = (0, -2.2, 0)
larr.count = int((GLASS_END - Y1) / 0.132)
box("Left uplight", (0.04, GLASS_END - Y1, 0.04), (-HALL_X + 0.12, (GLASS_END + Y1) / 2, 0.03), M["uplight"])

# Ground plane outside the glass so the city doesn't float
box("Outside ground", (30, 60, 0.1), (-HALL_X - 15.5, -10, -0.06), flat_material("Asphalt", (0.02, 0.02, 0.022), rough=0.55))


# ---------------------------------------------------------------- pendants
def pendant(x, y, z=3.15, light=True):
    shade = cylinder(f"Pendant {x} {y}", 0.3, 0.36, (x, y, z), M["metal_black"], open_ends=True)
    cylinder(f"Pendant cap {x} {y}", 0.3, 0.01, (x, y, z + 0.175), M["metal_black"])
    sol = shade.modifiers.new("shell", "SOLIDIFY")
    sol.thickness = 0.01
    disk = cylinder(f"Pendant glow {x} {y}", 0.27, 0.01, (x, y, z - 0.17), M["pendant_glow"])
    disk.visible_shadow = False
    cylinder(f"Cable {x} {y}", 0.004, H - z - 0.18, (x, y, (H + z + 0.18) / 2), M["metal_black"], verts=8)
    if light:
        ld = bpy.data.lights.new(f"Pendant spot {x} {y}", "SPOT")
        ld.energy = 300
        ld.color = (1.0, 0.68, 0.38)
        ld.spot_size = math.radians(95)
        ld.spot_blend = 0.8
        ld.shadow_soft_size = 0.22
        lo = bpy.data.objects.new(ld.name, ld)
        lo.location = (x, y, z - 0.2)
        link(lo)


# ---------------------------------------------------------------- furniture
def office_chair(name, loc, rot_z, seat_z=0.47):
    root = empty(name, loc, (0, 0, rot_z))
    parts = []
    for i in range(5):
        a = i / 5 * math.tau
        leg = box(f"{name} leg {i}", (0.035, 0.3, 0.035), (math.sin(a) * 0.15, math.cos(a) * 0.15, 0.07), M["metal_black"], bevel=0.01, rot=(0, 0, -a))
        cas = bpy.ops.mesh.primitive_uv_sphere_add(radius=0.03, location=(math.sin(a) * 0.29, math.cos(a) * 0.29, 0.03))
        c = bpy.context.active_object
        c.data.materials.append(M["plastic_black"])
        parts += [leg, c]
    parts.append(cylinder(f"{name} column", 0.025, seat_z - 0.1, (0, 0, (seat_z - 0.1) / 2 + 0.06), M["metal_brushed"], verts=24))
    seat = box(f"{name} seat", (0.5, 0.48, 0.09), (0, 0, seat_z - 0.045), M["leather"], bevel=0.035)
    sub = seat.modifiers.new("sub", "SUBSURF")
    sub.levels = sub.render_levels = 2
    back = box(f"{name} back", (0.46, 0.07, 0.56), (0, 0.24, 0.84), M["leather"], bevel=0.03, rot=(math.radians(-8), 0, 0))
    bsub = back.modifiers.new("sub", "SUBSURF")
    bsub.levels = bsub.render_levels = 2
    parts += [seat, back, box(f"{name} spine", (0.05, 0.03, 0.4), (0, 0.27, 0.62), M["metal_black"], bevel=0.01, rot=(math.radians(-8), 0, 0))]
    for s in (-1, 1):
        parts.append(box(f"{name} arm {s}", (0.05, 0.3, 0.035), (s * 0.27, 0.0, 0.66), M["plastic_black"], bevel=0.012))
        parts.append(box(f"{name} armpost {s}", (0.03, 0.03, 0.18), (s * 0.27, 0.05, 0.57), M["metal_black"]))
    for p in parts:
        bpy.ops.object.select_all(action="DESELECT")
        p.select_set(True)
        bpy.ops.object.shade_smooth()
    parent_to(parts, root)
    return root


def monitor(name, loc, rot_z, parent=None, screen=None):
    root = empty(name, loc, (0, 0, rot_z))
    bezel = box(f"{name} bezel", (0.64, 0.025, 0.38), (0, 0, 0.36), M["plastic_black"], bevel=0.006)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -0.0135, 0.36), rotation=(math.radians(90), 0, 0))
    scr = bpy.context.active_object
    scr.name = f"{name} screen"
    scr.scale = (0.61, 0.344, 1)
    scr.data.materials.append(screen or screen_mat)
    neck = box(f"{name} neck", (0.05, 0.04, 0.2), (0, 0.04, 0.12), M["metal_brushed"], bevel=0.008)
    foot = box(f"{name} foot", (0.24, 0.18, 0.012), (0, 0.04, 0.006), M["metal_brushed"], bevel=0.004)
    parent_to([bezel, scr, neck, foot], root)
    if parent:
        root.parent = parent
    return root


def desk(name, loc, rot_z, monitors=1):
    """Desk whose working side (where the agent sits) is local -Y; monitors face the agent."""
    root = empty(name, loc, (0, 0, rot_z))
    top = box(f"{name} top", (1.7, 0.8, 0.045), (0, 0, 0.74), M["walnut_desk"], bevel=0.004)
    legs = [box(f"{name} leg {s}", (0.04, 0.72, 0.72), (s * 0.81, 0, 0.36), M["metal_black"], bevel=0.004) for s in (-1, 1)]
    modesty = box(f"{name} modesty", (1.55, 0.02, 0.36), (0, 0.33, 0.52), M["walnut_desk"])
    kb = box(f"{name} keyboard", (0.42, 0.13, 0.015), (0, -0.2, 0.77), M["plastic_black"], bevel=0.004)
    parts = [top, *legs, modesty, kb]
    parent_to(parts, root)
    monitor(f"{name} monitor", (0, 0.14, 0.7625), 0.0, parent=root)
    if monitors == 2:
        monitor(f"{name} monitor 2", (0.66, 0.06, 0.7625), math.radians(-24), parent=root)
    return root


# ---------------------------------------------------------------- the agents
TEMPLATE, HEAD_C, HEAD_R = agent_mod.build_template(args.human or f"{A}/human/base.obj", M["agent"])
SEAT_Z = max(0.42, min(0.5, agent_mod.seat_height(TEMPLATE) - 0.005))


def headset(name, root):
    """Headset sized to the figure's head, parented to the placed agent."""
    c = HEAD_C
    r = HEAD_R
    bpy.ops.mesh.primitive_torus_add(major_radius=r * 1.02, minor_radius=0.008, location=(c.x, c.y + 0.005, c.z + 0.01), rotation=(0, math.radians(90), 0))
    band = bpy.context.active_object
    band.name = f"{name} headset band"
    band.data.materials.append(M["plastic_black"])
    bpy.ops.object.shade_smooth()
    parts = [band]
    for sx in (-1, 1):
        parts.append(cylinder(f"{name} cup {sx}", 0.034, 0.022, (c.x + sx * (r * 0.98), c.y + 0.005, c.z - 0.02), M["plastic_black"], rot=(0, math.radians(90), 0)))
    parts.append(cylinder(f"{name} mic", 0.004, 0.13, (c.x + r * 0.75, c.y - 0.06, c.z - 0.07), M["plastic_black"], verts=8, rot=(math.radians(70), 0, math.radians(-35))))
    parent_to(parts, root)


# Desk stations. The figure sits on the aisle side and faces the wall; the screens face them, so from the aisle you
# look over their shoulder at the Ondra inbox.
if args.story == "glass":
    STATIONS = [
        # (name, x, y, side, headset, monitors, who): who is "agent", "person" or None (an empty desk, screens on)
        ("Reception", -3.7, -15.0, -1, True, 1, "agent"),
        ("WhatsApp", 3.7, -15.6, 1, False, 2, "agent"),
        ("Bookings", -3.7, -20.0, -1, False, 1, "agent"),
        ("Service", 3.7, -20.6, 1, True, 1, "agent"),
        ("Handoffs", -3.7, -25.0, -1, False, 2, "agent"),
        ("Follow-ups", 3.7, -25.6, 1, False, 1, "agent"),
    ]
else:
    # Ondra answers at the reception counter by the door (no body: a voice on the screen) and routes work to people.
    STATIONS = [
        ("Sales", -3.7, -15.0, -1, False, 2, "person"),  # Daniel: the ready buyer lands here
        ("Desk 2", 3.7, -15.6, 1, False, 1, None),
        ("Desk 3", -3.7, -20.0, -1, False, 1, None),
        ("Service", 3.7, -20.6, 1, False, 1, "person"),  # Maria
        ("Desk 5", -3.7, -25.0, -1, False, 2, None),
        ("Desk 6", 3.7, -25.6, 1, False, 1, None),
    ]
PERSON_TEMPLATE = None


def cloth(name, color, rough=0.75, sheen=0.0):
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
    return m


def skin(name, color):
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = 0.5
    b.inputs["Subsurface Weight"].default_value = 0.0  # scatter washed the tone out to white in these renders
    b.inputs["Subsurface Radius"].default_value = (0.9, 0.45, 0.3)
    b.inputs["Subsurface Scale"].default_value = 0.02
    return m


# Interim dressed stand-ins (founder, 2026-11-28): clothes, skin, shoes and hair painted onto the seated body by
# region, so the test renders read as staff at their desks. Not for the site: real people are photoscans (README).
OUTFITS = {
    "Sales": {"top": cloth("Daniel shirt", (0.72, 0.71, 0.69), 0.7, 0.2), "legs": cloth("Daniel trousers", (0.025, 0.027, 0.032)),
              "skin": skin("Daniel skin", (0.24, 0.13, 0.085)), "hair": (0.02, 0.015, 0.012), "long_hair": False},
    "Service": {"top": cloth("Maria polo", (0.012, 0.022, 0.06), 0.8, 0.3), "legs": cloth("Maria trousers", (0.02, 0.02, 0.022)),
                "skin": skin("Maria skin", (0.38, 0.22, 0.15)), "hair": (0.035, 0.022, 0.015), "long_hair": True},
    "Owner": {"top": cloth("Owner jacket", (0.035, 0.035, 0.04), 0.6, 0.15), "legs": cloth("Owner trousers", (0.03, 0.03, 0.034)),
              "skin": skin("Owner skin", (0.11, 0.055, 0.035)), "hair": (0.05, 0.05, 0.05), "long_hair": False},
}
M["shoe"] = cloth("Shoes", (0.012, 0.01, 0.01), 0.35)


def dressed_person(key):
    """A seated stand-in for one person: the body painted by region (head and hands skin, a top, trousers, shoes),
    plus a hair shell. Returns (body template, hair template)."""
    o = OUTFITS[key]
    body, hc, hr = agent_mod.build_template(args.human or f"{A}/human/base.obj", o["top"], name=f"{key} template")
    me = body.data
    me.materials.clear()
    for mat in (o["top"], o["legs"], o["skin"], M["shoe"]):
        me.materials.append(mat)
    # The hands are the front-most part above the lap (seated, the knees reach further forward than the hands).
    y_front = min(p.center.y for p in me.polygons if p.center.z > 0.64)
    for poly in me.polygons:
        c = poly.center
        if (c - hc).length < hr * 1.2 or (abs(c.x - hc.x) < 0.075 and hc.z - hr * 1.9 < c.z < hc.z - hr * 0.8):
            poly.material_index = 2  # face, head and neck
        elif c.y < y_front + 0.13 and c.z > 0.64:
            poly.material_index = 2  # hands, reaching forward
        elif c.z < 0.09:
            poly.material_index = 3  # shoes
        elif c.z < 0.6:
            poly.material_index = 1  # trousers
        else:
            poly.material_index = 0  # shirt, polo or jacket
    # Hair: a shell over the top and back of the head (longer, with a low bun, for Maria).
    hair_mat = cloth(f"{key} hair", o["hair"], 0.6)  # no sheen: it renders near-white under these lights
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=32, ring_count=16, location=(hc.x, hc.y + hr * 0.12, hc.z + hr * 0.28))
    hair = bpy.context.active_object
    hair.name = f"{key} hair template"
    hair.scale = (hr * 1.04, hr * 1.12, hr * (0.85 if o["long_hair"] else 0.72))
    bpy.ops.object.transform_apply(scale=True)
    if o["long_hair"]:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=hr * 0.42, segments=24, ring_count=12, location=(hc.x, hc.y + hr * 1.05, hc.z - hr * 0.35))
        bun = bpy.context.active_object
        bpy.ops.object.select_all(action="DESELECT")
        bun.select_set(True)
        hair.select_set(True)
        bpy.context.view_layer.objects.active = hair
        bpy.ops.object.join()
    bpy.ops.object.shade_smooth()
    hair.data.materials.append(hair_mat)
    hair.hide_render = True
    hair.hide_viewport = True
    return body, hair


def place_person(key, name, loc, rot_z):
    if key in SCANS:
        return place_scan(key, name, loc, rot_z)
    body, hair = PEOPLE[key]
    fig = agent_mod.place(body, f"{name} person", loc, rot_z)
    h = bpy.data.objects.new(f"{name} hair", hair.data)
    h.location, h.rotation_euler = loc, (0, 0, rot_z)
    bpy.context.scene.collection.objects.link(h)
    return fig


# --- licensed photoscanned people (founder, 2026-11-28: "we need the models to look like real humans") ---------
# Each file in --people is matched to a seat by its name: daniel or sales, maria or service, owner or boss. Files that
# match nothing fill the remaining seats in alphabetical order. A people.json in the folder fine-tunes any of them:
#   {"Sales": {"file": "rp_dennis_posed_012.fbx", "rot": 180, "dx": 0, "dy": 0.05, "dz": -0.02, "scale": 1.0}}
# rot turns the person in degrees (scans face -Y by default, the stand-ins' front); dx/dy/dz move them in metres in
# their own frame (dy forward is towards the desk); scale only if the scan imports at the wrong size.
# "file" may be a path inside the folder (Renderpeople ships each person in its own folder with a tex/ beside it).
# A rigged, standing scan (Renderpeople "rigged", A-pose) is posed sitting at the keyboard by sit.py and baked.
# "darken_back": 0.1 darkens a light waistcoat back to that fraction of its brightness (sit.darken_back).
SCAN_KEYS = {"Sales": ("daniel", "sales"), "Service": ("maria", "service"), "Owner": ("owner", "boss")}
# How a rigged scan is seated at each seat (sit.POSES; "pose" in people.json overrides), and the seat's cushion height.
SCAN_POSE = {"Sales": "type", "Service": "type", "Owner": "phone"}
OWNER_SEAT_Z = 0.5
SCAN_EXT = (".blend", ".fbx", ".glb", ".gltf", ".obj")


def import_scan(path):
    """Import one scan file and return its new top-level objects (meshes, armatures, empties)."""
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is not None and o.type in {"MESH", "ARMATURE", "EMPTY", "CURVE"}:
                bpy.context.scene.collection.objects.link(o)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.wm.obj_import(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:  # scans sometimes ship with their own camera and lights: the scene has its own
        if o.type in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(o, do_unlink=True)
    return [o for o in bpy.data.objects if o not in before and o.parent is None]


def load_scans(folder):
    """Each seat's scan as a root empty, standing at the origin, feet on the floor, facing -Y. Hidden until placed."""
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(SCAN_EXT) and not f.startswith("."))
    tune = {}
    if os.path.exists(os.path.join(folder, "people.json")):
        import json
        tune = json.load(open(os.path.join(folder, "people.json")))
    chosen = {k: tune[k]["file"] for k in SCAN_KEYS if k in tune and "file" in tune[k]}
    for k, words in SCAN_KEYS.items():
        if k not in chosen:
            hit = [f for f in files if any(w in f.lower() for w in words) and f not in chosen.values()]
            if hit:
                chosen[k] = hit[0]
    rest = [f for f in files if f not in chosen.values()]
    for k in SCAN_KEYS:
        if k not in chosen and rest:
            chosen[k] = rest.pop(0)
    scans = {}
    for k, f in chosen.items():
        tops = import_scan(os.path.join(folder, f))
        t = tune.get(k, {})
        if t.get("darken_back"):
            print(f"[people] {k}: darkened the back panel ({sit_mod.darken_back(tops, float(t['darken_back']))} vertices)")
        seat_z = OWNER_SEAT_Z if k == "Owner" else SEAT_Z
        pose = t.get("pose", SCAN_POSE[k])
        seated = sit_mod.sit(tops, seat_z, os.path.join(folder, f), pose)  # a rigged, standing scan: pose it on the chair
        if seated:
            tops, rep = seated
            root = empty(f"{k} scan")
            for o in tops:
                o.parent = root
            sc = float(t.get("scale", 1.0))
            root.scale = (sc, sc, sc)
            root["tune"] = [math.radians(float(t.get("rot", 0))), float(t.get("dx", 0)), float(t.get("dy", 0)), float(t.get("dz", 0))]
            for o in [root, *root.children_recursive]:
                o.hide_render = o.hide_viewport = True
            print(f"[people] {k}: {f}, rigged: posed seated ({pose}). {rep['standing']:.2f} m standing, {rep['height']:.2f} m seated, "
                  f"seat contact {rep['seat']:.3f} m (cushion top {seat_z:.3f}), soles {rep['floor']:.3f} m, scale {sc:.3f}")
            scans[k] = root
            continue
        root = empty(f"{k} scan")
        for o in tops:
            o.parent = root
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in root.children_recursive if o.type == "MESH" for c in o.bound_box]
        if not pts:
            print(f"[people] {f}: no meshes, skipped")
            continue
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        sc = float(t.get("scale", 1.0))
        height = (hi.z - lo.z) * sc
        if not 0.9 < height < 2.1:  # a seated person is about 1.2 to 1.4 m tall; anything else imported in the wrong units
            print(f"[people] {f}: {height:.2f} m tall as imported, rescaled to a seated 1.3 m (set scale in people.json to override)")
            sc *= 1.3 / max(hi.z - lo.z, 1e-6)
        for o in tops:  # centre the footprint on the origin and stand them on the floor, then scale and turn
            o.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
        root.scale = (sc, sc, sc)
        root["tune"] = [math.radians(float(t.get("rot", 0))), float(t.get("dx", 0)), float(t.get("dy", 0)), float(t.get("dz", 0))]
        for o in [root, *root.children_recursive]:
            o.hide_render = o.hide_viewport = True
        print(f"[people] {k}: {f}, {height:.2f} m, scale {sc:.3f}")
        scans[k] = root
    return scans


def place_scan(key, name, loc, rot_z):
    """Move the seat's scan into place (each scan is used once, so it is moved rather than copied)."""
    root = SCANS[key]
    rot, dx, dy, dz = root["tune"]
    turn = rot_z + rot
    # dy forward: the figures' front is -Y, so forward is -Y turned by the seat's rotation
    off = Vector((dx, -dy, 0))
    off.rotate(Euler((0, 0, rot_z)))
    root.location = Vector(loc) + off + Vector((0, 0, dz))
    root.rotation_euler = (0, 0, turn)
    root.name = f"{name} person"
    for o in [root, *root.children_recursive]:
        o.hide_render = o.hide_viewport = False
    return root


PEOPLE, SCANS = {}, {}
if args.story == "people":
    if args.people:
        SCANS = load_scans(os.path.expanduser(args.people))
    PEOPLE = {k: dressed_person(k) for k in OUTFITS if k not in SCANS}  # a stand-in only where no scan was found
for name, x, y, side, has_headset, mons, who in STATIONS:
    face_wall = math.radians(-90) if side < 0 else math.radians(90)  # turns the figure's -Y towards the wall
    desk(f"{name} desk", (x, y, 0), face_wall + math.pi, monitors=mons)
    seat = Vector((x - side * 0.7, y, 0))
    office_chair(f"{name} chair", seat, face_wall, seat_z=SEAT_Z)
    if who == "agent":
        fig = agent_mod.place(TEMPLATE, f"{name} agent", seat, face_wall)
        if has_headset:
            headset(name, fig)
    elif who == "person":
        place_person(name, name, seat, face_wall)
    pendant(x - side * 0.6, y, light=True)

if args.story == "people":
    # The reception counter just inside the door. Nobody behind it: Ondra answers on the monitor facing the aisle.
    # It faces the door, so the first shot looks past Ondra's screen into the dark showroom, not at the glass wall.
    RX, RY = -2.2, -1.2
    box("Reception counter", (2.4, 0.7, 1.06), (RX, RY - 0.1, 0.53), M["walnut_desk"], bevel=0.01)
    box("Reception counter top", (2.5, 0.8, 0.04), (RX, RY - 0.1, 1.08), M["walnut_desk"], bevel=0.006)
    box("Reception kick", (2.3, 0.62, 0.08), (RX, RY - 0.1, 0.04), M["metal_black"])
    monitor("Reception monitor", (RX, RY + 0.12, 1.1), math.radians(180), screen=reception_screen_mat)
    box("Reception phone", (0.2, 0.16, 0.05), (RX + 0.62, RY + 0.1, 1.125), M["plastic_black"], bevel=0.01)
    box("Reception phone light", (0.022, 0.022, 0.01), (RX + 0.68, RY + 0.16, 1.152), M["phone_lit"])
    pendant(RX, RY, z=3.0, light=True)

# Customer chairs across each desk, empty: waiting for buyers.
def furniture(mid, name, loc, rot_z, scale=1.0):
    return group(import_single(f"{A}/models/{mid}/{mid}.gltf"), name, loc, rot_z, scale)


for name, x, y, side, _h, _m, _who in STATIONS:
    for k, dy in enumerate((-0.42, 0.42)):
        furniture("modern_arm_chair_01", f"{name} visitor {k}", (x + side * 1.05, y + dy, 0), math.radians(90 if side < 0 else -90))

# Lounges along the walls between the desk pairs
for (x, y, rz) in [(-5.75, -17.6, 90), (5.75, -18.1, -90), (-5.75, -22.6, 90), (5.75, -23.1, -90)]:
    furniture("sofa_02", f"Sofa {x} {y}", (x, y, 0), math.radians(rz))
    furniture("modern_coffee_table_01", f"Table {x} {y}", (x + (0.95 if x < 0 else -0.95), y, 0), 0.0)

# Showroom pendants over the cars
CAR_SLOTS = [((-4.3, -5.2), math.radians(-150)), ((4.4, -3.8), math.radians(148)), ((4.1, -10.2), math.radians(-158)), ((-4.0, -10.8), math.radians(-28))]
N_CARS = len(args.car_models.split(",")) if args.cars else 3
for ((x, y), _) in CAR_SLOTS[:N_CARS]:
    pendant(x, y, z=3.0)

# ---------------------------------------------------------------- the cars (stand-ins unless --cars; see README)
PAINTS = {"black": (0.008, 0.008, 0.009), "silver": (0.55, 0.56, 0.58), "bronze": (0.16, 0.085, 0.045)}


def production_car(name, loc, rot_z, paint, model):
    root, objs = cars_mod.load(model, name, args.cars, paint)
    root.location = (*loc[:2], 0)
    root.rotation_euler = (0, 0, rot_z)
    bpy.context.view_layer.update()
    # Ground on the tyres: lowest real tyre vertex sits on the floor.
    root.location.z -= cars_mod.tyre_zmin(objs, cars_mod.SPECS[model]["tyres"])
    return root


def car(name, loc, rot_z, paint):
    objs = import_gltf(f"{A}/models/CarConcept.glb")
    for o in list(objs):
        if o.name.startswith("License Plate") or "Emblem" in o.name or (o.type == "MESH" and not any(sl.material for sl in o.material_slots)):
            bpy.data.objects.remove(o, do_unlink=True)
            objs.remove(o)
    for o in objs:
        if o.type == "MESH":
            for slot in o.material_slots:
                mt = slot.material
                if mt and mt.name.startswith("Paint"):
                    nm = mt.copy()
                    nm.name = f"{name} paint"
                    b = nm.node_tree.nodes.get("Principled BSDF")
                    if b:
                        for lk in list(b.inputs["Base Color"].links):
                            nm.node_tree.links.remove(lk)
                        b.inputs["Base Color"].default_value = (*PAINTS[paint], 1)
                        b.inputs["Metallic"].default_value = 0.85 if paint != "black" else 0.6
                        b.inputs["Roughness"].default_value = 0.32
                        b.inputs["Coat Weight"].default_value = 1.0
                        b.inputs["Coat Roughness"].default_value = 0.03
                    slot.material = nm
    root = group(objs, name, loc, rot_z, scale=1.1)
    bpy.context.view_layer.update()
    # Ground on the tyres only: the model also carries a shadow plane below the wheels.
    tyres = [o for o in objs if o.type == "MESH" and any(sl.material and sl.material.name.startswith("Tire") for sl in o.material_slots)]
    # Use real vertices: bounding-box corners of round, rotated tyres sit below the rubber.
    zmin = min((o.matrix_world @ v.co).z for o in tyres for v in o.data.vertices)
    root.location.z -= zmin
    return root


if args.cars:
    for i, entry in enumerate(args.car_models.split(",")):
        model, paint = entry.split(":")
        (x, y), rz = CAR_SLOTS[i]
        production_car(f"Car {i} {model}", (x, y, 0), rz, paint, model)
else:
    car("Car black", (-4.3, -5.2, 0), math.radians(-150), "black")
    car("Car silver", (4.4, -3.8, 0), math.radians(148), "silver")
    car("Car bronze", (4.1, -10.2, 0), math.radians(-158), "bronze")

# ---------------------------------------------------------------- plants
for i, (mid, x, y, sc) in enumerate(
    [("pachira_aquatica_01", -5.9, -12.4, 1.0), ("potted_plant_02", 5.95, -12.8, 1.6), ("calathea_orbifolia_01", -5.95, -27.6, 1.6), ("potted_plant_02", 5.95, -27.9, 1.6), ("pachira_aquatica_01", -5.8, 1.2, 1.0)]
):
    objs = import_single(f"{A}/models/{mid}/{mid}.gltf")
    group(objs, f"Plant {i}", (x, y, 0), rot_z=i * 1.3, scale=sc)

# ---------------------------------------------------------------- the owner's office (no agent: VIPs reach you)
OY = -34.5
ow = 5.2
od = 4.2
for (sx, sy, lx, ly) in [(ow, 0.03, 0, OY + od / 2), (0.03, od, -ow / 2, OY), (0.03, od, ow / 2, OY)]:
    g = box(f"Office glass {lx} {ly}", (sx, sy, 3.0), (lx, ly, 1.5), M["glass"])
    g.visible_shadow = False
box("Office header", (ow + 0.1, od + 0.1, 0.08), (0, OY, 3.04), M["metal_black"])
box("Office door frame", (0.06, 0.06, 3.0), (0.9, OY + od / 2, 1.5), M["metal_black"])
# The owner sits on the far side of the desk, facing it and the door (2026-11-28: the chair used to face the back
# wall). The desk is solid towards the door and open on the owner's side for their knees; the phone sits near the
# owner's edge, on their right, where a seated hand reaches it.
PHONE = (0.45, -0.28)  # desk-local x, y
OWNER_SEAT = Vector((0, OY - 0.4 - 0.85, 0))
exec_desk = empty("Owner desk", (0, OY - 0.4, 0))
dparts = [
    box("Owner desk top", (2.1, 0.95, 0.06), (0, 0, 0.74), M["walnut_desk"], bevel=0.006),
    # Solid towards the door, open underneath on the owner's side for their knees.
    box("Owner desk body", (2.0, 0.42, 0.7), (0, 0.19, 0.36), M["walnut_desk"], bevel=0.006),
    box("Owner laptop", (0.34, 0.24, 0.012), (-0.15, 0.05, 0.776), M["metal_brushed"], bevel=0.004),
    box("Owner phone", (0.2, 0.16, 0.05), (PHONE[0], PHONE[1], 0.795), M["plastic_black"], bevel=0.01),
]
led = box("Owner phone LED", (0.026, 0.026, 0.012), (PHONE[0] - 0.04, PHONE[1] + 0.075, 0.822), M["led_red"])
dparts.append(led)
parent_to(dparts, exec_desk)
office_chair("Owner chair", OWNER_SEAT, math.pi, seat_z=OWNER_SEAT_Z)
if args.story == "people":
    place_person("Owner", "Owner", OWNER_SEAT, math.pi)  # you, at your desk, reaching for the phone
lamp = import_gltf(f"{A}/models/desk_lamp_arm_01/desk_lamp_arm_01.gltf")
group(lamp, "Owner lamp", (-0.8, OY - 0.4, 0.77), rot_z=math.radians(160), scale=1.0)
for o in lamp:
    if o.type == "MESH":
        for slot in o.material_slots:
            slot.material = M["metal_black"]
lamp_light = bpy.data.lights.new("Owner lamp light", "POINT")
lamp_light.energy = 35
lamp_light.color = (1.0, 0.7, 0.4)
lamp_light.shadow_soft_size = 0.05
llo = bpy.data.objects.new("Owner lamp light", lamp_light)
llo.location = (-0.62, OY - 0.35, 1.18)
link(llo)
pendant(0, OY + 0.6, z=3.0, light=False)
office_fill = bpy.data.lights.new("Office fill", "AREA")
office_fill.energy = 18
office_fill.color = (1.0, 0.86, 0.72)
office_fill.size = 2.5
ofo = bpy.data.objects.new("Office fill", office_fill)
ofo.location = (0, OY, 2.95)
link(ofo)
red_glow = bpy.data.lights.new("VIP LED glow", "POINT")
red_glow.energy = 1.5
red_glow.color = (1.0, 0.1, 0.1)
red_glow.shadow_soft_size = 0.01
rgo = bpy.data.objects.new("VIP LED glow", red_glow)
rgo.location = (0.58, OY - 0.4 + 0.155, 0.85)
link(rgo)

# ---------------------------------------------------------------- cameras
def look_at(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def camera(name, loc, target, lens, focus=None, fstop=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_end = 120
    if focus is not None:
        cd.dof.use_dof = True
        cd.dof.focus_distance = focus
        cd.dof.aperture_fstop = fstop or 2.8
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    link(co)
    look_at(co, target)
    return co


camera("CAM establishing", (0.2, 3.0, 1.62), (0.0, -24.0, 1.2), 27)
camera("CAM desk", (-1.35, -13.55, 1.52), (-3.85, -15.05, 1.0), 36, focus=2.1, fstop=3.2)
camera("CAM office", (-0.35, -29.2, 1.5), (0.05, -34.9, 0.95), 35, focus=5.4, fstop=4.0)
scene.camera = bpy.data.objects["CAM establishing"]

# ---------------------------------------------------------------- the walk (one continuous camera path)
# Frame: (camera position, look-at point). Bezier keys give eased, motivated moves.
if args.story == "glass":
    # Walks in from the entrance, turns to each pair of desks, ends at the owner's office door.
    WALK = [
        (1, (0.0, 3.2, 1.62), (0.0, -24.0, 1.2)),
        (32, (0.15, -5.5, 1.6), (0.0, -20.0, 1.2)),
        (56, (0.55, -12.2, 1.58), (-3.5, -15.6, 1.05)),  # Reception, on the left
        (74, (-0.35, -14.6, 1.58), (3.6, -16.4, 1.05)),  # WhatsApp, on the right
        (92, (0.45, -17.4, 1.58), (-3.5, -20.6, 1.05)),  # Bookings
        (108, (-0.35, -19.8, 1.58), (3.6, -21.4, 1.05)),  # Service
        (124, (0.4, -22.6, 1.58), (-3.5, -25.6, 1.05)),  # Handoffs
        (138, (-0.3, -24.6, 1.58), (3.6, -26.4, 1.05)),  # Follow-ups
        (164, (0.05, -27.9, 1.56), (0.05, -34.9, 0.98)),  # the owner's office
        (180, (0.05, -29.0, 1.55), (0.05, -34.9, 0.95)),
    ]
else:
    # Opens close on Ondra answering at reception, pulls back into the room, then follows Ondra's trail: the ready
    # buyer to Daniel in sales, the service question to Maria, and the VIP's call to your office.
    WALK = [
        (1, (RX + 0.05, RY + 1.3, 1.5), (RX, RY + 0.12, 1.45)),  # Ondra on the reception screen
        (14, (RX + 0.35, RY + 1.75, 1.53), (RX - 0.1, RY, 1.4)),
        (34, (0.6, 1.9, 1.62), (-2.0, -6.0, 1.15)),  # pull back: the counter, the floor, the trail starting
        (54, (0.15, -5.5, 1.6), (-0.6, -16.0, 0.9)),
        (76, (0.55, -12.4, 1.58), (-3.0, -15.1, 0.7)),  # Sales: Daniel
        (92, (0.1, -16.4, 1.6), (0.6, -24.0, 1.15)),
        (108, (-0.4, -18.3, 1.58), (3.0, -20.7, 0.7)),  # Service: Maria
        (130, (0.0, -23.5, 1.6), (0.0, -34.5, 1.05)),
        (164, (0.05, -27.9, 1.56), (0.05, -34.9, 0.98)),  # your office
        (180, (0.05, -29.0, 1.55), (0.05, -34.9, 0.95)),
    ]

    # Ondra's trail: thin periwinkle lines on the floor from reception to each person, drawn ahead of the camera, so
    # you watch the work being routed. One line per destination; they share the aisle, so they read as one route
    # that branches. A small ring lights up where each one arrives. The product's signature (Ondra-blue provenance),
    # built into the room, not drawn on top.
    SPINE = [(RX + 1.3, RY - 0.1), (-0.4, -2.4), (0.0, -4.4)]
    ROUTES = [
        # (name, points after the spine, frame it starts drawing, frame it arrives)
        ("to Daniel", [(0.0, -12.0), (-1.6, -14.4), (-2.5, -15.0)], 20, 60),
        ("to Maria", [(0.0, -12.0), (0.0, -17.6), (1.5, -20.1), (2.5, -20.6)], 52, 96),
        ("to your office", [(0.0, -12.0), (0.0, -31.4), (0.9, -32.6), (0.5, -33.7)], 88, 140),
    ]

    def route_curve(name, pts, f0, f1):
        cd = bpy.data.curves.new(f"Ondra trail {name}", "CURVE")
        cd.dimensions = "3D"
        cd.bevel_depth = 0.016  # a 3 cm light line: thinner disappears at the far desks
        cd.bevel_resolution = 2
        cd.bevel_factor_mapping_end = "SPLINE"
        sp = cd.splines.new("NURBS")
        sp.points.add(len(pts) - 1)
        for k, (x, y) in enumerate(pts):
            sp.points[k].co = (x, y, 0.012, 1)
        sp.order_u = 3
        sp.use_endpoint_u = True
        sp.resolution_u = 24
        ob = bpy.data.objects.new(f"Ondra trail {name}", cd)
        cd.materials.append(M["trail"])
        link(ob)
        for f, v in [(1, 0.0), (f0, 0.0), (f1, 1.0)]:
            cd.bevel_factor_end = v
            cd.keyframe_insert("bevel_factor_end", frame=f)
        # The arrival ring, on the floor where the line ends.
        ex, ey = pts[-1]
        bpy.ops.mesh.primitive_torus_add(major_radius=0.26, minor_radius=0.006, location=(ex, ey, 0.008))
        ring = bpy.context.active_object
        ring.name = f"Ondra arrival {name}"
        ring.data.materials.append(M["trail"])
        for f, sc in [(1, 0.001), (f1 - 1, 0.001), (f1 + 6, 1.0)]:
            ring.scale = (sc, sc, sc)
            ring.keyframe_insert("scale", frame=f)

    for name, pts, f0, f1 in ROUTES:
        route_curve(name, SPINE + pts, f0, f1)

walk_target = empty("Walk target", WALK[0][2])
wcd = bpy.data.cameras.new("CAM walk")
wcd.lens = 28
wcd.sensor_width = 36
wcd.clip_end = 120
walk_cam = bpy.data.objects.new("CAM walk", wcd)
link(walk_cam)
tt = walk_cam.constraints.new("TRACK_TO")
tt.target = walk_target
tt.track_axis = "TRACK_NEGATIVE_Z"
tt.up_axis = "UP_Y"
for f, loc, tgt in WALK:
    walk_cam.location = loc
    walk_cam.keyframe_insert("location", frame=f)
    walk_target.location = tgt
    walk_target.keyframe_insert("location", frame=f)
# New keys default to Bezier with auto-clamped handles: eased moves, no overshoot.
scene.frame_start = 1
scene.frame_end = WALK[-1][0]

# Label anchors: points above each figure's head (and the VIP phone) that the web player pins labels to.
ANCHORS = {}
if args.story == "glass":
    for name, x, y, side, _h, _m, _who in STATIONS:
        ANCHORS[name] = (x - side * 0.7, y, 1.62)
else:
    ANCHORS["Ondra"] = (RX, RY + 0.12, 1.86)  # above the reception screen
    for name, x, y, side, _h, _m, who in STATIONS:
        if who == "person":
            ANCHORS[name] = (x - side * 0.7, y, 1.62)
ANCHORS["Your office"] = (PHONE[0] - 0.04, OY - 0.4 + PHONE[1] + 0.075, 1.05)
scene["ondra_anchors"] = {k: list(v) for k, v in ANCHORS.items()}

for o in bpy.data.objects:
    if o.type == "LIGHT":
        o.visible_camera = False
        o.visible_glossy = False  # no hot dots reflected in the glass walls
        o.visible_transmission = False  # ...or seen through them

# ---------------------------------------------------------------- render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "CPU"
cy.samples = 128
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.02
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces = 8
cy.transmission_bounces = 8
cy.volume_bounces = 1
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.sample_clamp_indirect = 8.0
cy.blur_glossy = 0.6
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.6
scene.render.image_settings.file_format = "PNG"

os.makedirs(os.path.dirname(os.path.abspath(args.save)), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save))
print("saved", args.save)
