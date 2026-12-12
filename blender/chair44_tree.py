"""
chair44_tree.py — a Christmas tree carved from a 3D chair substitution tiling,
with lights set by simulated annealing, built and animated in Blender.

Run headless on the Mac Studio:
    blender -b -P chair44_tree.py -- --out ~/Desktop/chair44 --render
    blender -b -P chair44_tree.py -- --engine cycles --still 120   # one test frame
Or open Blender, Scripting tab, open this file, Run Script (builds the scene only).

Pure-Python parts (tiling, carving, annealing) run without Blender:
    python3 chair44_tree.py --dry-run
"""
import math, random, sys, os, argparse, json

# ----------------------------------------------------------------- config
CFG = dict(
    levels=4,            # substitution depth: 8**levels chairs in the big chair
    axis=(11.5, 11.5),   # tree axis (x, z) in unit cubes
    base_y=3, height=27, # trunk below base_y, cone above
    base_r=10.6, tip_r=0.8, tiers=3.4, tier_cut=0.26,
    trunk_r=2.4,
    seam=0.045,          # inset between different chairs, in cube units
    fps=24, frames=240,  # 10 s seamless loop
    sweeps_per_sec=2.3,  # Metropolis sweeps per second of animation
    t_hot=3.0, t_cold=0.18, hot_frac=0.06, cool_frac=0.55,
    h_lit=1.0, j_lit=1.4, j_same=2.5,   # energy: reward lit, penalise lit
                                        # neighbours, penalise same-colour ones
    lit_target=0.28, lit_lambda=0.02,   # soft global budget on how many are lit
    glow_rate=14.0,      # display smoothing (1/s)
    emission=2.2,
    seed=44,
    bumps=False,         # schematic face pyramids (NOT the published Chair44 rule)
)
LIGHTS = [None, (1.0, 0.23, 0.23), (1.0, 0.78, 0.24), (0.31, 0.66, 1.0), (1.0, 0.95, 0.82)]
Z_UP = True  # tiling uses y-up; Blender is z-up, so we swap on export


# ----------------------------------------------------------------- tiling
def oct_bits(q):
    return (q & 1, (q >> 1) & 1, (q >> 2) & 1)


def substitute(levels):
    """3D chair: a 2x2x2 block missing one octant (7 cubes). A chair of size S
    splits into 8 chairs of size S/2: one centred with the same orientation,
    and one in each of the 7 occupied octants with its notch toward the centre."""
    S = 2 ** (levels + 1)
    tiles = [((0, 0, 0), S, (1, 1, 1))]
    for _ in range(levels):
        nxt = []
        for o, s, m in tiles:
            h = s // 2
            nxt.append((tuple(v + h // 2 for v in o), h, m))
            for q in range(8):
                b = oct_bits(q)
                if b == m:
                    continue
                nxt.append((tuple(o[i] + b[i] * h for i in range(3)), h,
                            tuple(1 - x for x in b)))
        tiles = nxt
    return tiles


def cubes_of(o, m):
    return [tuple(o[i] + b[i] for i in range(3))
            for b in map(oct_bits, range(8)) if b != m]


def carve(cfg):
    ax, az = cfg["axis"]
    out = []
    for o, s, m in substitute(cfg["levels"]):
        cs = cubes_of(o, m)
        c = [sum(p[i] for p in cs) / 7 + 0.5 for i in range(3)]
        r = math.hypot(c[0] - ax, c[2] - az)
        kind = None
        if c[1] < cfg["base_y"]:
            if r < cfg["trunk_r"]:
                kind = "trunk"
        else:
            f = (c[1] - cfg["base_y"]) / cfg["height"]
            if f <= 1:
                R = (cfg["base_r"] * (1 - f) + cfg["tip_r"]) * \
                    (1 - cfg["tier_cut"] * ((f * cfg["tiers"]) % 1))
                if r <= R:
                    kind = "leaf"
        if kind:
            out.append(dict(cubes=cs, centroid=c, kind=kind, missing=m))
    return out


DIRS = [(a, s) for a in range(3) for s in (1, -1)]


def faces_for(chair_id, cubes, own, seam):
    """Exposed/seam faces of one chair as quads (4 xyz tuples) + normal.
    Faces are inset along the normal everywhere and tangentially only at edges
    where the neighbouring cube belongs to another chair, so seams show
    between chairs but each chair reads as one solid."""
    quads, exposed = [], []
    for (x, y, z) in cubes:
        c = (x, y, z)
        for a, s in DIRS:
            n = list(c); n[a] += s
            o = own(tuple(n))
            if o == chair_id:
                continue
            if o is None:
                exposed.append((c, a, s))
            u, v = (a + 1) % 3, (a + 2) % 3

            def same(ax, d):
                q = list(c); q[ax] += d
                return own(tuple(q)) == chair_id
            u0 = c[u] + (0 if same(u, -1) else seam)
            u1 = c[u] + 1 - (0 if same(u, 1) else seam)
            w0 = c[v] + (0 if same(v, -1) else seam)
            w1 = c[v] + 1 - (0 if same(v, 1) else seam)
            pl = c[a] + (1 if s > 0 else 0) - s * seam
            cr = [(u0, w0), (u1, w0), (u1, w1), (u0, w1)]
            if s < 0:
                cr.reverse()
            quad = []
            for cu, cv in cr:
                q = [0.0, 0.0, 0.0]; q[a] = pl; q[u] = cu; q[v] = cv
                quad.append(tuple(q))
            quads.append(quad)
    return quads, exposed


# ----------------------------------------------------------------- annealing
def schedule(t, cfg, loop):
    p = (t % loop) / loop
    if p < cfg["hot_frac"]:
        return cfg["t_hot"]
    k = (p - cfg["hot_frac"]) / cfg["cool_frac"]
    return max(cfg["t_cold"], cfg["t_hot"] * (cfg["t_cold"] / cfg["t_hot"]) ** k)


def anneal_frames(nbrs, cfg):
    """Run Metropolis on a 5-state Potts-like model (0 = dark, 1..4 = colours)
    over the surface-chair contact graph. Returns per-frame display glow and
    colour index per light, plus temperature and energy traces."""
    rng = random.Random(cfg["seed"])
    N = len(nbrs)
    H, JL, JS = cfg["h_lit"], cfg["j_lit"], cfg["j_same"]
    st = [rng.randrange(1, 5) if rng.random() < 0.4 else 0 for _ in range(N)]
    cur = [s or 1 for s in st]
    disp = [1.0 if s else 0.0 for s in st]
    fps, F = cfg["fps"], cfg["frames"]
    loop = F / fps
    steps_per_frame = cfg["sweeps_per_sec"] * N / fps

    L = sum(1 for x in st if x)
    tgt, lam = cfg["lit_target"] * N, cfg["lit_lambda"]

    def local(i, s):
        if not s:
            return 0.0
        e = -H
        for j in nbrs[i]:
            sj = st[j]
            if sj:
                e += JL + (JS if sj == s else 0)
        return e

    def energy():
        e = lam * (L - tgt) ** 2
        for i in range(N):
            if st[i]:
                e -= H
                for j in nbrs[i]:
                    if j > i and st[j]:
                        e += JL + (JS if st[j] == st[i] else 0)
        return e

    # warm-up: one full loop so frame 0 continues seamlessly from the last frame
    out = dict(glow=[], color=[], T=[], E=[])
    acc = 0.0
    a = 1 - math.exp(-cfg["glow_rate"] / fps)
    for pass_ in range(2):
        for f in range(F):
            T = schedule(f / fps, cfg, loop)
            acc += steps_per_frame
            k = int(acc); acc -= k
            for _ in range(k):
                i = rng.randrange(N); o = st[i]
                s = rng.randrange(4); s += s >= o
                d = local(i, s) - local(i, o)
                dl = (1 if s else 0) - (1 if o else 0)   # change in lit count
                if dl:
                    d += lam * (2 * (L - tgt) * dl + 1)
                if d <= 0 or rng.random() < math.exp(-d / T):
                    st[i] = s; L += dl
                    if s:
                        cur[i] = s
                    if o and s:
                        disp[i] = 0.15      # colour swap reads as a blink
            for i in range(N):
                disp[i] += ((1.0 if st[i] else 0.0) - disp[i]) * a
            if pass_ == 1:
                out["glow"].append(list(disp))
                out["color"].append(list(cur))
                out["T"].append(T)
                out["E"].append(energy())
    return out


def build_model(cfg):
    chairs = carve(cfg)
    owner = {}
    for i, ch in enumerate(chairs):
        for p in ch["cubes"]:
            owner[p] = i
    own = owner.get
    for i, ch in enumerate(chairs):
        ch["quads"], ch["exposed"] = faces_for(i, ch["cubes"], own, cfg["seam"])
    surf = [i for i, ch in enumerate(chairs) if ch["kind"] == "leaf"
            and any(not (a == 1 and s < 0) for _, a, s in ch["exposed"])]
    sidx = {c: k for k, c in enumerate(surf)}
    nbrs = [set() for _ in surf]
    for i in surf:
        for (x, y, z) in chairs[i]["cubes"]:
            for a, s in DIRS:
                n = [x, y, z]; n[a] += s
                o = own(tuple(n))
                if o is not None and o != i and o in sidx:
                    nbrs[sidx[i]].add(sidx[o])
    return chairs, surf, [sorted(s) for s in nbrs]


# ----------------------------------------------------------------- Blender
def to_blender(p, scale=0.1):
    x, y, z = p
    return (x * scale, -z * scale, y * scale) if Z_UP else (x * scale, y * scale, z * scale)


def build_blender(cfg, chairs, surf, anim, args):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.render.fps = cfg["fps"]
    scn.frame_start, scn.frame_end = 0, cfg["frames"] - 1

    # --- materials
    def node_mat(name):
        m = bpy.data.materials.new(name); m.use_nodes = True
        return m, m.node_tree.nodes, m.node_tree.links

    leaf, nd, ln = node_mat("ChairLeaf")
    bsdf = nd["Principled BSDF"]
    info = nd.new("ShaderNodeObjectInfo")
    ramp = nd.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.010, 0.060, 0.022, 1)
    ramp.color_ramp.elements[1].color = (0.030, 0.150, 0.055, 1)
    ln.new(info.outputs["Random"], ramp.inputs["Fac"])
    ln.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    glow = nd.new("ShaderNodeAttribute"); glow.attribute_type = "OBJECT"
    glow.attribute_name = "glow"
    mul = nd.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = cfg["emission"]
    ln.new(glow.outputs["Fac"], mul.inputs[0])
    emis_col = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    ln.new(info.outputs["Color"], emis_col)
    ln.new(mul.outputs["Value"], bsdf.inputs["Emission Strength"])
    bsdf.inputs["Roughness"].default_value = 0.55

    trunk_m, nd2, _ = node_mat("ChairTrunk")
    nd2["Principled BSDF"].inputs["Base Color"].default_value = (0.09, 0.045, 0.02, 1)

    gold, nd3, _ = node_mat("ChairStar")
    b3 = nd3["Principled BSDF"]
    b3.inputs["Base Color"].default_value = (1.0, 0.7, 0.15, 1)
    b3.inputs["Metallic"].default_value = 1.0
    (b3.inputs.get("Emission Color") or b3.inputs.get("Emission")).default_value = (1.0, 0.75, 0.2, 1)
    b3.inputs["Emission Strength"].default_value = 3.0

    edit = bpy.context.preferences.edit

    def key(ob, path, frame, interp):
        # set interpolation via prefs: works with both legacy and layered (4.4+/5.x) actions
        edit.keyframe_new_interpolation_type = interp
        ob.keyframe_insert(path, frame=frame)

    coll = bpy.data.collections.new("Chair44Tree"); scn.collection.children.link(coll)

    def mesh_obj(name, quad_lists, mat):
        verts, faces, idx = [], [], {}
        for q in quad_lists:
            f = []
            for p in q:
                bp = to_blender(p)
                if bp not in idx:
                    idx[bp] = len(verts); verts.append(bp)
                f.append(idx[bp])
            # Blender swap (y,z)->(−z,y) is a proper rotation, so winding holds
            faces.append(f)
        me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
        ob = bpy.data.objects.new(name, me); ob.data.materials.append(mat)
        coll.objects.link(ob)
        return ob

    # interior + trunk merged; each surface chair its own object (for per-object glow)
    sset = set(surf)
    core = [q for i, ch in enumerate(chairs) if i not in sset and ch["kind"] == "leaf"
            for q in ch["quads"]]
    mesh_obj("TreeCore", core, leaf)["glow"] = 0.0
    mesh_obj("Trunk", [q for ch in chairs if ch["kind"] == "trunk" for q in ch["quads"]], trunk_m)

    lights = []
    for k, i in enumerate(surf):
        ob = mesh_obj(f"Chair_{k:04d}", chairs[i]["quads"], leaf)
        ob["glow"] = 0.0
        lights.append(ob)

    # --- keyframes: only where glow moved enough, constant colour switches
    for k, ob in enumerate(lights):
        last_g, last_c = None, None
        for f in range(cfg["frames"]):
            g = anim["glow"][f][k]; c = anim["color"][f][k]
            if last_g is None or abs(g - last_g) > 0.03 or f == cfg["frames"] - 1:
                ob["glow"] = g; key(ob, '["glow"]', f, "LINEAR"); last_g = g
            if c != last_c:
                ob.color = (*LIGHTS[c], 1.0); key(ob, "color", f, "CONSTANT"); last_c = c

    # --- star: one chair, notch up, slowly spinning
    star_cubes = cubes_of((0, 0, 0), (1, 1, 1))
    sown = {p: 0 for p in star_cubes}
    sq, _ = faces_for(0, star_cubes, sown.get, cfg["seam"])
    sq = [[(x - 0.857, y - 0.857, z - 0.857) for x, y, z in q] for q in sq]
    star = mesh_obj("Star", sq, gold)
    ax, az = cfg["axis"]
    star.location = to_blender((ax, cfg["base_y"] + cfg["height"] + 2.2, az))
    star.scale = (1.5, 1.5, 1.5)
    star.rotation_mode = "XYZ"
    tilt = math.atan(math.sqrt(0.5)) + math.pi
    for f, ang in ((0, 0.0), (cfg["frames"], 2 * math.pi)):
        star.rotation_euler = (tilt, 0, math.pi / 4 + ang)
        key(star, "rotation_euler", f, "LINEAR")

    # --- ground, world, camera on a turntable
    bpy.ops.mesh.primitive_circle_add(vertices=96, radius=2.4, fill_type="NGON",
                                      location=to_blender((ax, -0.02, az)))
    gnd = bpy.context.active_object
    gm, ndg, _ = node_mat("Ground")
    ndg["Principled BSDF"].inputs["Base Color"].default_value = (0.01, 0.018, 0.04, 1)
    gnd.data.materials.append(gm)

    world = bpy.data.worlds.new("Night"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.008, 0.02, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6

    target = to_blender((ax, 15, az))
    pivot = bpy.data.objects.new("CamPivot", None); coll.objects.link(pivot)
    pivot.location = target
    cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 50
    cam = bpy.data.objects.new("Cam", cam_d); coll.objects.link(cam)
    cam.parent = pivot; cam.location = (0, -7.6, 1.0)
    trk = cam.constraints.new("TRACK_TO"); trk.target = pivot
    trk.track_axis = "TRACK_NEGATIVE_Z"; trk.up_axis = "UP_Y"
    scn.camera = cam
    for f, ang in ((0, 0.0), (cfg["frames"], 2 * math.pi)):
        pivot.rotation_euler = (0, 0, ang); key(pivot, "rotation_euler", f, "LINEAR")

    key = bpy.data.lights.new("Key", "AREA"); key.energy = 120; key.size = 3
    kob = bpy.data.objects.new("Key", key); coll.objects.link(kob)
    kob.location = to_blender((ax + 30, 45, az + 25)); kob.constraints.new("TRACK_TO").target = pivot

    # --- render settings: EEVEE + compositor glow (works on 4.2+ EEVEE Next)
    eng = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in \
        bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items.keys() else "BLENDER_EEVEE"
    scn.render.engine = "CYCLES" if args.engine == "cycles" else eng
    if args.engine == "cycles":
        scn.cycles.device = "GPU"
        try:                                            # Apple silicon GPU
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "METAL"; prefs.get_devices()
            for d in prefs.devices:
                d.use = True
        except Exception as e:
            print("Metal unavailable, Cycles on CPU:", e); scn.cycles.device = "CPU"
        scn.cycles.samples = args.samples
    scn.render.resolution_x, scn.render.resolution_y = args.res
    scn.view_settings.view_transform = "Standard"   # keeps the bulbs saturated

    if hasattr(scn, "compositing_node_group"):          # Blender 5.x
        tree = bpy.data.node_groups.new("Glow", "CompositorNodeTree")
        scn.compositing_node_group = tree
    else:                                               # Blender 4.x
        scn.use_nodes = True
        tree = scn.node_tree; tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    if hasattr(glare, "glare_type"):                     # 4.x: properties
        glare.glare_type = "FOG_GLOW"; glare.size = 8; glare.threshold = 0.8
    else:                                               # 5.x: input sockets
        for name, val in (("Type", "Fog Glow"), ("Threshold", 0.8), ("Size", 0.6)):
            if name in glare.inputs:
                try:
                    glare.inputs[name].default_value = val
                except Exception as e:
                    print("glare input", name, e)
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    if hasattr(scn, "compositing_node_group"):
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        go = tree.nodes.new("NodeGroupOutput")
        tree.links.new(glare.outputs["Image"], go.inputs["Image"])
    else:
        comp = tree.nodes.new("CompositorNodeComposite")
        tree.links.new(glare.outputs["Image"], comp.inputs["Image"])

    out = os.path.expanduser(args.out); os.makedirs(out, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "chair44_tree.blend"))
    if args.render:
        scn.render.image_settings.file_format = "FFMPEG"
        scn.render.ffmpeg.format = "MPEG4"; scn.render.ffmpeg.codec = "H264"
        scn.render.ffmpeg.constant_rate_factor = "HIGH"
        scn.render.filepath = os.path.join(out, "chair44_tree_")
        bpy.ops.render.render(animation=True)
    if args.still is not None:
        scn.frame_set(args.still)
        scn.render.image_settings.file_format = "PNG"
        scn.render.filepath = os.path.join(out, f"still_{args.still:04d}.png")
        bpy.ops.render.render(write_still=True)


# ----------------------------------------------------------------- main
def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="~/Desktop/chair44")
    ap.add_argument("--frames", type=int, default=CFG["frames"])
    ap.add_argument("--render", action="store_true", help="render the MP4 loop")
    ap.add_argument("--still", type=int, default=None, help="render one frame to PNG")
    ap.add_argument("--engine", choices=["eevee", "cycles"], default="eevee",
                    help="cycles = Cycles on the Metal GPU")
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--res", type=int, nargs=2, default=[1080, 1350])
    ap.add_argument("--dry-run", action="store_true", help="no Blender; print stats")
    args = ap.parse_args(argv)
    CFG["frames"] = args.frames

    chairs, surf, nbrs = build_model(CFG)
    anim = anneal_frames(nbrs, CFG)
    stats = dict(chairs=len(chairs), surface_lights=len(surf),
                 trunk=sum(c["kind"] == "trunk" for c in chairs),
                 faces=sum(len(c["quads"]) for c in chairs),
                 mean_lit=round(sum(sum(g > 0.5 for g in fr) for fr in anim["glow"]) / len(anim["glow"]), 1),
                 T_range=(round(min(anim["T"]), 2), round(max(anim["T"]), 2)),
                 E_range=(round(min(anim["E"]), 1), round(max(anim["E"]), 1)))
    print(json.dumps(stats))
    if args.dry_run:
        return
    build_blender(CFG, chairs, surf, anim, args)


if __name__ == "__main__":
    main()
