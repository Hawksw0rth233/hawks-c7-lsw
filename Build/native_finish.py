"""Regrade the C7 artwork with original-game material and wear references."""

import argparse
from collections import defaultdict
import copy
from functools import lru_cache
import hashlib

import cv2
from PIL import Image

from native_prefabs import BASE, ROOT, DONORS, ITEMS, UnityPy, json, np, ptrfid, ptrid


CATALOG = json.loads((BASE / "Windows.json").read_text(encoding="utf-8-sig"))
INPUT = ROOT / "Unity/Assets/Input"
M4_ASSETS = "assets/content/weapons/m4a1/client_assets.bundle"
M4_GUARD = "assets/content/items/mods/handguards/handguard_ar15_colt_m4_length_std.bundle"


def prefab(part):
    return ITEMS[DONORS[part]]["_props"]["Prefab"]["path"]


# Unmarked reference regions used for coating and highlight statistics.
DONOR = {
    "receiver": (M4_ASSETS, "weapon_colt_m4a1_556x45_LOD0", (.43, .32, .54, .36)),
    "bolt": (M4_ASSETS, "weapon_colt_m4a1_556x45_bolt_LOD0", (.74, .07, .87, .20)),
    "upper": (prefab("upper"), "reciever_ar15_colt_m4a1_std_LOD0", (.29, .09, .63, .14)),
    "barrel": (prefab("barrel"), "barrel_ar15_457mm_LOD0", (.44, .30, .88, .41)),
    "guard_polymer": (M4_GUARD, "handguard_ar15_colt_m4_length_std_LOD0", (.34, .22, .375, .32)),
    "guard_metal": (prefab("handguard"), "handguard_ar15_alexander_arms_mk10_rifle_lenght_LOD0", (.054, .19, .094, .33)),
    "tube": (prefab("tube"), "stock_ar15_colt_stock_tube_A2_LOD0", (.18, .49, .76, .68)),
    "front": (prefab("front"), "gas_block_ar15_colt_m4_front_sight_gas_block_std_LOD0", (.093, .24, .165, .42)),
    "rear": (prefab("rear"), "sight_rear_all_kac_folding_micro_sight_LOD0", (.54, .30, .60, .38)),
    "bipod": (prefab("bipod"), "bipod_m60_usord_m60e4_std_LOD0", (.54, .53, .70, .65)),
    "clamp": (prefab("clamp"), "mount_all_kac_mws_bipod_adapter_LOD0", (.18, .275, .43, .36)),
    "grip_polymer": (prefab("handle"), "foregrip_all_bcm_mod_3_LOD0", (.26, .23, .61, .34)),
}

FINISH = {
    "lower": "receiver", "trigger": "receiver", "selector": "receiver", "release": "receiver",
    "bolt_catch": "receiver", "bolt": "bolt", "upper": "upper", "barrel": "barrel",
    "tube": "tube", "front": "front", "front_post": "front", "rear_base": "rear", "rear_up": "rear",
    "rear_down": "rear", "bipod": "bipod", "bipod_left": "bipod", "bipod_right": "bipod",
    "clamp": "clamp", "handguard": "guard_metal", "handle": "clamp", "foregrip": "guard_metal",
}
TYPE7_BUNDLE = BASE.parents[2] / (
    "SPT_Runtime/user/mods/WTT-ContentBackport/bundles/assets/content/items/mods/"
    "stocks/stock_ar15_colt_m16a1_type_7.bundle"
)
TYPE7_SURFACES = {"c7_lsw_handguard_polymer__guard_polymer", "c7_lsw_handle_polymer__grip_polymer"}
METAL_REPLACEMENTS = {
    "c7_lsw_handguard__barrel": ("barrel", (.433, .165, .947, .44), .184),
    "c7_lsw_furniture__bipod": ("bipod", (.257, .406, .349, .449), .116),
}
HANDLE_POLYMER = "c7_lsw_handle_polymer__grip_polymer"
BIPOD_MATERIAL = "c7_lsw_furniture__bipod"
COATING_TONE = {
    "receiver": 29, "upper": 32, "bolt": 39, "barrel": 35, "tube": 35,
    "guard_polymer": 34, "guard_metal": 32, "front": 34, "rear": 33,
    "bipod": 42, "clamp": 28, "grip_polymer": 28,
}
# Separate reference zones for real paint abrasion from the vanilla atlases.
# The rectangles stay inside the metal or polymer surface, away from stamps.
WEAR_REGIONS = {
    "receiver": (.094, .514, .31, .591),
    "upper": (.21, .103, .62, .153),
    "bolt": (.70, .025, .935, .235),
    "barrel": (.45, .152, .96, .485),
    "tube": (.15, .49, .91, .87),
    "guard_polymer": (.151, .232, .216, .299),
    "guard_metal": (.046, .19, .117, .41),
    "front": (.119, .228, .169, .573),
    "rear": (.22, .08, .52, .143),
    "bipod": (.04, .27, .187, .66),
    "clamp": (.035, .283, .438, .361),
    "grip_polymer": (.29, .23, .65, .36),
}


def material_name(part, source):
    finish = FINISH[part]
    if source.endswith("_polymer"):
        finish = "guard_polymer" if part == "handguard" else "grip_polymer"
    elif part == "handguard" and source == "c7_lsw_receiver":
        finish = "upper"
    return f"{source}__{finish}"


def pointer(file_id, path_id):
    return {"m_FileID": file_id, "m_PathID": path_id}


@lru_cache
def bundle(path):
    return UnityPy.load(str(BASE / path))


def texture_object(owner, ref, source):
    if not ptrfid(ref):
        return owner.assets_file.objects[ptrid(ref)]
    cab = owner.assets_file.externals[ptrfid(ref) - 1].path.rsplit("/", 1)[-1].lower()
    for dep in CATALOG[source]["Dependencies"]:
        if not (BASE / dep).is_file():
            continue
        for archive in bundle(dep).files.values():
            for name, asset in getattr(archive, "files", {}).items():
                if name.lower() == cab:
                    return asset.objects[ptrid(ref)]
    raise ValueError(f"Cannot resolve {source}: {cab}")


def donor_sample(finish):
    path, name, crop = DONOR[finish]
    owner = next(o for o in bundle(path).objects if o.type.name == "Material" and o.peek_name() == name)
    original = owner.read_typetree()
    slots = dict(original["m_SavedProperties"]["m_TexEnvs"])
    samples = []
    for key in ("_MainTex", "_SpecMap"):
        ref = slots[key]["m_Texture"]
        if not ptrid(ref):
            samples.append(np.full((64, 64, 4), 255, np.uint8))
            continue
        source = texture_object(owner, ref, path).read().image.convert("RGBA")
        rect = tuple(round(fraction * source.size[i % 2]) for i, fraction in enumerate(crop))
        samples.append(np.asarray(source.crop(rect).resize((128, 128), Image.Resampling.BILINEAR)))
    return owner, original, samples


def donor_wear(owner, finish):
    source, _, _ = DONOR[finish]
    slots = dict(owner.read_typetree()["m_SavedProperties"]["m_TexEnvs"])
    diffuse = texture_object(owner, slots["_MainTex"]["m_Texture"], source).read().image
    rect = tuple(round(f * diffuse.size[i % 2]) for i, f in enumerate(WEAR_REGIONS[finish]))
    crop = diffuse.crop(rect).convert("L")
    samples = np.asarray(crop, dtype=np.float32)
    # Separate the bright abrasion signal from underlying paint tone and
    # broad lighting baked into the donor image.
    local = cv2.GaussianBlur(samples, (0, 0), 3.4)
    difference = samples - local
    noise = np.clip(np.percentile(np.abs(difference), 70), 1.5, 4.0)
    wear = np.maximum(difference - noise, 0)
    # Avoid wrapping source UV edges into recognizable repeated lines.
    y, x = np.indices(wear.shape)
    rows, cols = wear.shape
    border = np.minimum(np.minimum(x, cols - 1 - x), np.minimum(y, rows - 1 - y))
    wear *= np.clip(border / max(2, min(rows, cols) * .16), 0, 1)
    top = max(9.0, float(np.percentile(wear, 99.5)))
    return crop, np.clip(wear / top, 0, 1).astype(np.float32)


def surface_groups():
    groups = {}
    frames = json.loads((ROOT / "Work/mesh_frames.json").read_text())
    for part, inverse_frame in frames.items():
        mesh = json.loads((INPUT / f"{part}.json").read_text())
        frame = np.linalg.inv(inverse_frame)
        vertices = np.asarray(mesh["vertices"], np.float32).reshape(-1, 3)
        world = vertices @ frame[:3, :3].T + frame[:3, 3]
        normals = np.asarray(mesh["normals"], np.float32).reshape(-1, 3) @ np.linalg.inv(frame[:3, :3])
        uv = np.asarray(mesh["uvs"], np.float32).reshape(-1, 2)
        for surface in mesh["surfaces"]:
            key = material_name(part, surface["material"])
            index = np.asarray(surface["indices"]).reshape(-1, 3)
            groups.setdefault(key, []).append((uv[index], world[index], normals[index]))
    return groups


def transfer_texture(surfaces, texture, size, span=.096, smooth=False, projection=None):
    coverage = np.zeros((size, size), bool)
    field = np.zeros((size, size, 3), np.float32)
    normal = np.zeros_like(field)
    for uvs, faces, normals in surfaces:
        for tri, world, orientation in zip(uvs * [size, -size] + [0, size], faces, normals):
            edge, across = tri[1:] - tri[0]
            area = edge[0] * across[1] - edge[1] * across[0]
            if abs(area) < 1e-6:
                continue
            lo = np.maximum(np.floor(tri.min(0)).astype(int), 0)
            hi = np.minimum(np.ceil(tri.max(0)).astype(int), size - 1)
            if np.any(lo > hi):
                continue
            y, x = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
            dy, dx = y + .5 - tri[0, 1], x + .5 - tri[0, 0]
            u = (dx * across[1] - dy * across[0]) / area
            v = (edge[0] * dy - edge[1] * dx) / area
            inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.000001)
            if not inside.any():
                continue
            iy, ix = y[inside], x[inside]
            coverage[iy, ix] = True
            if projection is None:
                if smooth:
                    normal[iy, ix] = (orientation[0] + u[inside, None] * (orientation[1] - orientation[0])
                                      + v[inside, None] * (orientation[2] - orientation[0]))
                else:
                    cross = np.cross(world[1] - world[0], world[2] - world[0])
                    normal[iy, ix] = cross / max(np.linalg.norm(cross), 1e-12)
            field[iy, ix] = world[0] + u[inside, None] * (world[1] - world[0]) + v[inside, None] * (world[2] - world[0])
    xyz = field[coverage]
    dimensions = np.array(texture.shape[:2][::-1], dtype=np.float32)
    physical_size = np.maximum(.025, span * dimensions / dimensions.max())
    if projection is None:
        blend = abs(normal[coverage]) ** (3 if smooth else 8)
        blend /= np.maximum(blend.sum(1, keepdims=True), 1e-12)
        planes = ((1, 2), (0, 2), (0, 1))
    else:
        blend = np.ones((len(xyz), 1), np.float32)
        planes = (projection,)
    channels = texture.shape[2:]
    samples = np.zeros((len(xyz), *channels), np.float32)
    for start in range(0, len(xyz), 20000):
        section = slice(start, start + 20000)
        for axis, pair in enumerate(planes):
            local = xyz[section]
            uv = local[:, pair] / physical_size + [axis * .19, axis * .27]
            if projection is None:
                uv += .17 * np.sin(local[:, ::2] * 41.0 + axis)
            phase = 1 - abs(1 - np.mod(uv, 2))
            px = (phase[:, 0] * (texture.shape[1] - 1)).astype(np.float32)[None, :]
            py = (phase[:, 1] * (texture.shape[0] - 1)).astype(np.float32)[None, :]
            weight = blend[section, axis]
            if channels:
                weight = weight[:, None]
            samples[section] += weight * cv2.remap(texture, px, py, cv2.INTER_LINEAR)[0]
    result = np.zeros((*coverage.shape, *channels), np.float32)
    result[coverage] = samples
    return result, coverage


@lru_cache(maxsize=8)
def c7_map(source, suffix, size, mode):
    with Image.open(INPUT / f"{source}_{suffix}.png") as file:
        return np.asarray(file.convert(mode).resize((size, size), Image.Resampling.LANCZOS))


def finish_maps(source, finish, samples, coverage, transferred):
    size = len(coverage)
    authored = c7_map(source, "BaseColor", size, "L").astype(np.float32)
    normal = c7_map(source, "Normal_OpenGL", size, "RGB").astype(np.float32)
    roughness = c7_map(source, "Roughness", size, "L").astype(np.float32)
    weights = coverage.astype(np.float32)
    sigma = size / 180
    local_tone = cv2.GaussianBlur(authored * weights, (0, 0), sigma)
    local_tone /= np.maximum(cv2.GaussianBlur(weights, (0, 0), sigma), .00001)
    detail = authored - local_tone
    edge = np.max(cv2.morphologyEx(normal, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)), axis=2)
    polymer = finish in {"guard_polymer", "grip_polymer"}
    diffuse_ref, spec_ref = (sample.reshape(-1, 4) for sample in samples)
    rub = np.clip((edge - 6) / 28, 0, 1)
    # The normal field controls where the donor abrasion is stronger.
    wear = transferred * ((.34 + .57 * rub) if polymer else (.48 + .56 * rub))
    edge_polish = transferred * rub * (4 if polymer else 16)
    grain = np.clip(detail, -8, 11) * (.43 if polymer else .51)
    luma = COATING_TONE[finish] + grain + edge_polish + wear * (10 if polymer else 34)
    alpha_ref = np.median(diffuse_ref[:, 3])
    gloss_ref = np.median(spec_ref[:, :3])
    roughness_mid = np.median(roughness[coverage])
    roughness_change = np.clip((roughness_mid - roughness) / 16, -2, 2)
    alpha = alpha_ref + roughness_change + wear * (2 if polymer else 11)
    gloss = gloss_ref + roughness_change * 1.4 + wear * (2 if polymer else 8)
    albedo = np.rint(np.clip(np.stack((luma, luma, luma, alpha), 2), 0, 255)).astype(np.uint8)
    spec = np.rint(np.clip(np.stack((gloss, gloss, gloss, np.full_like(gloss, 255)), 2), 0, 255)).astype(np.uint8)
    return albedo, spec


# Boxes on a 700x700 view of the original C7 atlas. Isolate the ink/recess
# signal from the surrounding weathering before transferring each marking.
MARKS = {
    "c7_lsw_receiver__receiver": [
        (93, 280, 157, 326), (24, 357, 53, 424),
        (21, 413, 29, 421), (37, 432, 47, 443), (20, 449, 30, 472),
    ],
    "kac_300m_sight__rear": [(402, 302, 551, 460)],
}


def markings(key, source, texture, coverage):
    size = len(coverage)
    mask = np.zeros((size, size), np.uint8)
    if key not in MARKS:
        return mask
    original = c7_map(source, "BaseColor", size, "L")
    for left, top, right, bottom in MARKS[key]:
        x, y, end_x, end_y = (round(edge * size / 700) for edge in (left, top, right, bottom))
        detail = original[y:end_y, x:end_x]
        kernel_size = 31 if source == "kac_300m_sight" else 17
        background = cv2.morphologyEx(detail, cv2.MORPH_CLOSE,
                                     cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size)))
        recess = (background.astype(np.float32) - detail - 8) / (44 if source == "kac_300m_sight" else 30)
        mask[y:end_y, x:end_x] = np.rint(np.clip(recess, 0, 1) * 255)
    mask[~coverage] = 0
    texture[:, :, :3] = np.rint(texture[:, :, :3] * (1 - mask[:, :, None] / 255.0 * .69)).astype(np.uint8)
    return mask


def fill_atlas_padding(maps, coverage):
    # Use only the nearest real UV texel for edge padding and mip generation.
    _, labels = cv2.distanceTransformWithLabels((~coverage).astype(np.uint8), cv2.DIST_L2, 5,
                                                labelType=cv2.DIST_LABEL_PIXEL)
    lookup = labels[coverage] - 1
    for texture in maps:
        palette = np.empty((len(lookup), 4), np.uint8)
        palette[lookup] = texture[coverage]
        texture[~coverage] = palette[labels[~coverage] - 1]


def add_asset(file, original, name):
    result = copy.copy(original)
    result.path_id = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "little", signed=True)
    assert result.path_id not in file.objects
    file.objects[result.path_id] = result
    return result


def write_texture(obj, pixels, name, color_space):
    texture = obj.read()
    texture.m_Name = name
    size = len(pixels)
    texture.set_image(Image.fromarray(pixels), target_format=UnityPy.enums.TextureFormat.RGBA32, mipmap_count=1)
    mip = pixels
    mip_levels = 1
    buf = [texture.image_data]
    while size > 1:
        size //= 2
        mip = cv2.resize(mip, (size, size), interpolation=cv2.INTER_AREA)
        buf.append(np.flipud(mip).tobytes())
        mip_levels += 1
    texture.image_data = b"".join(buf)
    texture.m_MipCount = mip_levels
    texture.m_CompleteImageSize = len(texture.image_data)
    texture.m_ColorSpace = color_space
    texture.save()


def sample_coating(donor, rectangle, donor_path=None):
    reference = donor.read_typetree()
    slots = dict(reference["m_SavedProperties"]["m_TexEnvs"])
    maps = []
    spaces = []
    for key in ("_MainTex", "_SpecMap"):
        ref = slots[key]["m_Texture"]
        texture = texture_object(donor, ref, donor_path).read()
        image = texture.image.convert("RGBA")
        box = tuple(round(v * image.size[i % 2]) for i, v in enumerate(rectangle))
        patch = np.asarray(image.crop(box), dtype=np.float32)
        # Even out the lighting baked into the source patch. Otherwise the
        # direction of the stock's bright face is transferred to every part.
        broad = cv2.GaussianBlur(patch, (0, 0), sigmaX=max(2, patch.shape[1] * .08),
                                 sigmaY=max(2, patch.shape[0] * .20))
        tone = np.median(broad.reshape(-1, 4), axis=0)
        maps.append(patch - .94 * (broad - tone))
        spaces.append(texture.m_ColorSpace)
    return reference, np.concatenate(maps, axis=2), spaces


def metal_finish(name):
    donor, box, span = METAL_REPLACEMENTS[name]
    owner, _, _ = donor_sample(donor)
    reference, pixels, spaces = sample_coating(owner, box, DONOR[donor][0])
    if name == BIPOD_MATERIAL:
        # Preserve the M60 metal response with finer, neutral wear.
        tone = np.median(pixels, axis=(0, 1))
        pixels = tone + (pixels - tone) * .31
        for start, chroma in ((0, .08), (4, .18)):
            rgb = pixels[:, :, start:start + 3]
            grey = rgb @ np.array([.213, .715, .072], np.float32)
            rgb[:] = grey[:, :, None] + chroma * (rgb - grey[:, :, None])
    return owner, (reference, pixels, spaces), span


def apply_coating(file, donor, sample, target, surface, span, proof):
    reference, combined, spaces = sample
    name = target.peek_name()
    old_slots = dict(target.read_typetree()["m_SavedProperties"]["m_TexEnvs"])
    pixels, coverage = transfer_texture(surface, combined, 1024, span=span, smooth=True)
    assert coverage.any(), name
    packed = np.rint(np.clip(pixels, 0, 255)).astype(np.uint8)
    albedo, spec = packed[:, :, :4].copy(), packed[:, :, 4:].copy()
    fill_atlas_padding((albedo, spec), coverage)
    material = copy.deepcopy(reference)
    settings = dict(material["m_SavedProperties"]["m_TexEnvs"])
    material["m_Name"] = name
    material["m_Shader"] = external_ref(file, donor, material["m_Shader"])
    settings["_Cube"]["m_Texture"] = external_ref(file, donor, settings["_Cube"]["m_Texture"])
    settings["_BumpMap"] = old_slots["_BumpMap"]
    for key, rgba, space in zip(("_MainTex", "_SpecMap"), (albedo, spec), spaces):
        ref = old_slots[key]["m_Texture"]
        assert ptrfid(ref) == 0
        texture = file.objects[ptrid(ref)]
        write_texture(texture, rgba, texture.peek_name(), space)
        settings[key]["m_Texture"] = ref
    material["m_SavedProperties"]["m_TexEnvs"] = list(settings.items())
    target.save_typetree(material)
    Image.fromarray(albedo).save(proof / f"{name}_coating.png")
    print(name, "finish from", donor.peek_name(), flush=True)
    return [material["m_Shader"], settings["_Cube"]["m_Texture"]]


def type7_polymer():
    return next(o for o in UnityPy.load(str(TYPE7_BUNDLE)).objects
                if o.type.name == "Material" and o.peek_name() == "stock_ar15_colt_m16a1_type_7_LOD0")


def apply_selected_finishes(file, groups, target_materials, proof, include_metal=True):
    # Sample the moulded side of the stock, away from the pad and sling fitting.
    stock = type7_polymer()
    sample = sample_coating(stock, (.12, .645, .85, .758))
    preload = []
    for name in sorted(TYPE7_SURFACES):
        target = target_materials[name]
        slots = dict(target.read_typetree()["m_SavedProperties"]["m_TexEnvs"])
        bump = file.objects[ptrid(slots["_BumpMap"]["m_Texture"])]
        if name == HANDLE_POLYMER and bump.peek_name() == "c7_lsw_handle_polymer_Normal":
            match_handle_faces(file, target, groups[name], proof)
        else:
            preload.extend(apply_coating(file, stock, sample, target, groups[name], .235, proof))
    if include_metal:
        for name in METAL_REPLACEMENTS:
            owner, finish, span = metal_finish(name)
            preload.extend(apply_coating(file, owner, finish, target_materials[name], groups[name], span, proof))
    return preload


def handle_edges(positions, triangles):
    _, vertex_ids = np.unique(positions.round(6), axis=0, return_inverse=True)
    edges = defaultdict(list)
    for face, tri in enumerate(triangles):
        for a, b in zip(tri, np.roll(tri, -1)):
            i, j = vertex_ids[[a, b]]
            if i != j:
                key, ends = ((i, j), (a, b)) if i < j else ((j, i), (b, a))
                edges[key].append((face, ends))
    return [edge for edge in edges.values() if len(edge) == 2]


def repair_handle_frame(file):
    mesh = next(o for o in file.objects.values() if o.type.name == "Mesh" and o.peek_name() == "handle")
    tree = mesh.read_typetree()
    vertex_data = tree["m_VertexData"]
    channels = vertex_data["m_Channels"]
    assert [(channels[i]["offset"], channels[i]["dimension"]) for i in (0, 1, 2, 4)] == [
        (0, 3), (12, 3), (24, 4), (40, 2)]
    vertices = np.frombuffer(vertex_data["m_DataSize"], dtype="<f4").reshape(-1, 12).copy()
    positions, normals, tangents, uv = vertices[:, :3], vertices[:, 3:6], vertices[:, 6:10], vertices[:, 10:12]
    source = json.loads((INPUT / "handle.json").read_text())
    grip = next(surface for surface in source["surfaces"] if surface["material"] == "c7_lsw_handle_polymer")
    triangles = np.asarray(grip["indices"]).reshape(-1, 3)
    corners = triangles.ravel()
    assert np.array_equal(positions, np.asarray(source["vertices"], dtype=np.float32).reshape(-1, 3))
    sides = positions[triangles]
    face_normals = np.cross(sides[:, 1] - sides[:, 0], sides[:, 2] - sides[:, 0])
    face_normals /= np.maximum(np.linalg.norm(face_normals, axis=1, keepdims=True), 1e-12)
    connected = defaultdict(set)
    normal_anchors = set()
    seam = []
    for (face_a, a), (face_b, b) in handle_edges(positions, triangles):
        dots = np.einsum("ij,ij->i", normals[list(a)], normals[list(b)])
        # Smooth shallow bevels while retaining the hard rims around the holes.
        if face_normals[face_a] @ face_normals[face_b] > .90 and dots.min() > .90:
            for i, j in zip(a, b):
                connected[i].add(j)
                connected[j].add(i)
                if normals[i] @ normals[j] < .999:
                    normal_anchors.add(i)
        # This longitudinal UV cut runs through the sidewall and over the ribs.
        line = positions[a[1]] - positions[a[0]]
        if (dots.min() > .999 and abs(line[1]) > .60 * np.linalg.norm(line)
                and np.linalg.norm(uv[list(a)] - uv[list(b)], axis=1).max() > .002):
            seam.extend((uv[list(a)], uv[list(b)]))
    repaired = set()
    for anchor in sorted(normal_anchors):
        if anchor in repaired:
            continue
        component = {anchor}
        frontier = [anchor]
        while frontier:
            neighbours = connected[frontier.pop()] - component
            component.update(neighbours)
            frontier.extend(neighbours)
        indices = sorted(component)
        normal = normals[indices].sum(axis=0)
        normals[indices] = normal / np.linalg.norm(normal)
        repaired.update(component)
    # Rejoin tangent frames on identical UV corners without mixing mirrored islands.
    frames = vertices[corners][:, [0, 1, 2, 3, 4, 5, 9, 10, 11]].round(6)
    _, unique, inverse = np.unique(frames, axis=0, return_index=True, return_inverse=True)
    tangent_sum = np.zeros((len(unique), 3), np.float32)
    np.add.at(tangent_sum, inverse, tangents[corners, :3])
    normal = normals[corners[unique]]
    tangent_sum -= (tangent_sum * normal).sum(axis=1, keepdims=True) * normal
    lengths = np.linalg.norm(tangent_sum, axis=1)
    valid = lengths[inverse] > 1e-5
    tangents[corners[valid], :3] = (tangent_sum[inverse[valid]]
                                   / lengths[inverse[valid], None])
    vertex_data["m_DataSize"] = vertices.tobytes()
    mesh.save_typetree(tree)
    print("Carry handle:", len(repaired), "smoothed corners,", len(seam) // 2, "paired UV edges", flush=True)
    assert repaired and seam
    return seam


def soften_handle_normal_map(file, handle, seam):
    material = handle.read_typetree()
    slots = dict(material["m_SavedProperties"]["m_TexEnvs"])
    source = file.objects[ptrid(slots["_BumpMap"]["m_Texture"])]
    texture = source.read()
    pixels = np.array(texture.image.convert("RGBA"))
    size = len(pixels)
    path = np.ones((size, size), np.uint8)
    for line in seam:
        a, b = np.rint((line * [1, -1] + [0, 1]) * size - .5).astype(int)
        cv2.line(path, tuple(a), tuple(b), color=0, thickness=2)
    distance = cv2.distanceTransform(path, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    factor = np.clip(distance / (size * .0035), 0, 1)
    factor = factor ** 2 * (3 - 2 * factor)
    # Unity's original DXT5nm map stores X in A and Y in G.
    pixels[:, :, 1:] = np.rint(128 + (pixels[:, :, 1:].astype(np.float32) - 128) * factor[:, :, None])
    name = "c7_lsw_handle_polymer_Normal"
    normal = add_asset(file, source, name)
    write_texture(normal, pixels, name, texture.m_ColorSpace)
    ref = pointer(0, normal.path_id)
    slots["_BumpMap"]["m_Texture"] = ref
    material["m_SavedProperties"]["m_TexEnvs"] = list(slots.items())
    handle.save_typetree(material)
    return ref


def match_handle_faces(file, handle, surfaces, proof):
    stock = type7_polymer()
    _, sample, color_spaces = sample_coating(stock, (.12, .645, .85, .758))
    grain = sample - cv2.GaussianBlur(sample, (0, 0), sigmaX=3)
    median = np.median(sample, axis=(0, 1))
    limit = np.array([4, 4, 4, 1, 5, 5, 5, 0], np.float32)
    coating = median + np.clip(grain * .65, -limit, limit)
    # With the two surfaces sharing a neutral bump map, keep the native
    # polymer's highlights subdued so the modeled ribs stay readable.
    coating[:, :, 4:7] *= .68
    # Mapping both sides from the same XY projection makes their coating
    # independent of the face orientation and the UV-island layout.
    surface, coverage = transfer_texture(surfaces, coating, 1024, span=.117, projection=(0, 1))
    assert coverage.any()
    packed = np.rint(np.clip(surface, 0, 255)).astype(np.uint8)
    albedo, spec = packed[:, :, :4].copy(), packed[:, :, 4:].copy()
    fill_atlas_padding((albedo, spec), coverage)
    slots = dict(handle.read_typetree()["m_SavedProperties"]["m_TexEnvs"])
    for key, pixels, space in zip(("_MainTex", "_SpecMap"), (albedo, spec), color_spaces):
        obj = file.objects[ptrid(slots[key]["m_Texture"])]
        write_texture(obj, pixels, obj.peek_name(), space)
    own_bump = file.objects[ptrid(slots["_BumpMap"]["m_Texture"])]
    assert own_bump.peek_name() == "c7_lsw_handle_polymer_Normal", "The neutral map must be specific to the handle"
    # The ribs are modeled. Use a neutral tangent-space map so different
    # normal-map shading on the two UV islands cannot recreate the stripe.
    neutral = np.full((16, 16, 4), (255, 128, 128, 128), dtype=np.uint8)
    write_texture(own_bump, neutral, own_bump.peek_name(), own_bump.read().m_ColorSpace)
    Image.fromarray(albedo).save(proof / "handle-matched-base-color.png")
    print("Three carry-handle polymer maps updated from one shared face projection", flush=True)


def handle_faces_only(source, output, proof):
    proof.mkdir(parents=True, exist_ok=True)
    pack = UnityPy.load(source.read_bytes())
    handle = next(o for o in pack.objects if o.type.name == "Material" and o.peek_name() == HANDLE_POLYMER)
    match_handle_faces(handle.assets_file, handle, surface_groups()[HANDLE_POLYMER], proof)
    output.write_bytes(next(iter(pack.files.values())).save(packer="lz4"))


def repair_handle_bipod(source, output, proof):
    proof.mkdir(parents=True, exist_ok=True)
    pack = UnityPy.load(str(source))
    header = next(o for o in pack.objects if o.type.name == "AssetBundle")
    file = header.assets_file
    materials = {o.peek_name(): o for o in pack.objects if o.type.name == "Material"}
    groups = surface_groups()
    owner, finish, span = metal_finish(BIPOD_MATERIAL)
    apply_coating(file, owner, finish, materials[BIPOD_MATERIAL],
                  groups[BIPOD_MATERIAL], span, proof)
    handle = materials[HANDLE_POLYMER]
    ref = soften_handle_normal_map(file, handle, repair_handle_frame(file))
    match_handle_faces(file, handle, groups[HANDLE_POLYMER], proof)
    data = header.read_typetree()
    preload = data["m_PreloadTable"]
    ranges = {}
    for _, entry in data["m_Container"]:
        start = entry["preloadIndex"]
        length = entry["preloadSize"]
        refs = preload[start:start + length]
        if any(ptrfid(p) == 0 and ptrid(p) == handle.path_id for p in refs):
            if (start, length) not in ranges:
                ranges[start, length] = len(preload)
                preload.extend([*refs, ref])
            entry["preloadIndex"] = ranges[start, length]
            entry["preloadSize"] = length + 1
    header.save_typetree(data)
    output.write_bytes(next(iter(pack.files.values())).save(packer="lz4"))


def selected_finishes_only(source, output, proof, include_metal):
    proof.mkdir(parents=True, exist_ok=True)
    pack = UnityPy.load(str(source))
    header, = (o for o in pack.objects if o.type.name == "AssetBundle")
    file = header.assets_file
    materials = {o.peek_name(): o for o in pack.objects if o.type.name == "Material"}
    prior = len(file.externals)
    apply_selected_finishes(file, surface_groups(), materials, proof, include_metal)
    assert len(file.externals) == prior, "Source finishes must share the existing shader and cubemap bundles"
    output.write_bytes(next(iter(pack.files.values())).save(packer="lz4"))


def bake(source, output, proof):
    proof.mkdir(parents=True, exist_ok=True)
    pack = UnityPy.load(str(source))
    header, = (o for o in pack.objects if o.type.name == "AssetBundle")
    file = header.assets_file
    data = header.read_typetree()
    template_materials = {o.peek_name(): o for o in pack.objects if o.type.name == "Material"}
    preload = []
    materials = []
    groups = surface_groups()
    for name, surfaces in sorted(groups.items()):
        base, donor = name.split("__")
        own = template_materials[base]
        own_slots = dict(own.read_typetree()["m_SavedProperties"]["m_TexEnvs"])
        owner, native, samples = donor_sample(donor)
        size = 2048 if name in MARKS else 1024
        crop, wear_reference = donor_wear(owner, donor)
        transferred, coverage = transfer_texture(surfaces, wear_reference, size)
        assert coverage.any(), name
        source_atlas = {"c7_lsw_handguard_polymer": "c7_lsw_handguard",
                        "c7_lsw_handle_polymer": "c7_lsw_handguard",
                        "c7_lsw_foregrip_polymer": "c7_lsw_handguard"}.get(base, base)
        albedo, spec = finish_maps(source_atlas, donor, samples, coverage, transferred)
        mask = markings(name, source_atlas, albedo, coverage)
        fill_atlas_padding((albedo, spec), coverage)
        if name in MARKS:
            Image.fromarray(mask).save(proof / f"{name}_markings.png")
        crop.save(proof / f"{donor}_Vanilla_Source.png")
        Image.fromarray(np.rint(wear_reference * 255).astype(np.uint8)).save(proof / f"{donor}_Vanilla_Wear.png")
        Image.fromarray(albedo).save(proof / f"{name}_BaseColor.png")
        material = add_asset(file, own, name)
        source_tex = file.objects[ptrid(own_slots["_MainTex"]["m_Texture"])]
        diffuse = add_asset(file, source_tex, name + "_BaseColor")
        gloss = add_asset(file, source_tex, name + "_SpecMap")
        write_texture(diffuse, albedo, name + "_BaseColor", 0)
        write_texture(gloss, spec, name + "_SpecMap", 1)
        native["m_Name"] = name
        native["m_Shader"] = external_ref(file, owner, native["m_Shader"])
        slots = dict(native["m_SavedProperties"]["m_TexEnvs"])
        slots["_MainTex"]["m_Texture"] = pointer(0, diffuse.path_id)
        slots["_SpecMap"]["m_Texture"] = pointer(0, gloss.path_id)
        slots["_BumpMap"] = own_slots["_BumpMap"]
        slots["_Cube"]["m_Texture"] = external_ref(file, owner, slots["_Cube"]["m_Texture"])
        assert not ptrid(slots["_TintMask"]["m_Texture"]), name
        native["m_SavedProperties"]["m_TexEnvs"] = list(slots.items())
        material.save_typetree(native)
        preload.extend([native["m_Shader"], *(slot["m_Texture"] for slot in slots.values()),
                        pointer(0, material.path_id)])
        materials.append((name, material.path_id))
        print(name, donor, "UV-covered pixels", int(coverage.sum()), "marking pixels", int(np.count_nonzero(mask)), flush=True)
    preload.extend(apply_selected_finishes(file, groups,
                                           {name: file.objects[path_id] for name, path_id in materials}, proof))
    handle = file.objects[dict(materials)[HANDLE_POLYMER]]
    preload.append(soften_handle_normal_map(file, handle, repair_handle_frame(file)))
    match_handle_faces(file, handle, groups[HANDLE_POLYMER], proof)
    path_ids = {o.path_id for o in template_materials.values()}
    for path_id in path_ids:
        del file.objects[path_id]
    old = data["m_PreloadTable"]
    table = []
    for _, entry in data["m_Container"]:
        start = entry["preloadIndex"]
        refs = [p for p in old[start:start + entry["preloadSize"]] if ptrid(p) not in path_ids]
        for ref in preload:
            if ptrid(ref) and ref not in refs:
                refs.append(ref)
        entry["preloadIndex"] = len(table)
        entry["preloadSize"] = len(refs)
        table.extend(refs)
    data["m_Container"] = [(n, r) for n, r in data["m_Container"] if ptrid(r["asset"]) not in path_ids]
    unique_preload = []
    for ref in preload:
        if ptrid(ref) and ref not in unique_preload:
            unique_preload.append(ref)
    start = len(table)
    table.extend(unique_preload)
    for name, path_id in materials:
        data["m_Container"].append((f"assets/generated/{name}.mat",
                                    {"preloadIndex": start, "preloadSize": len(unique_preload),
                                     "asset": pointer(0, path_id)}))
    data["m_PreloadTable"] = table
    for ref in file.externals:
        cab = ref.path.rsplit("/", 1)[-1].lower()
        if cab.startswith("cab-") and cab not in data["m_Dependencies"]:
            data["m_Dependencies"].append(cab)
    header.save_typetree(data)
    output.write_bytes(next(iter(pack.files.values())).save(packer="lz4"))


def external_ref(file, owner, ref):
    index = ptrfid(ref)
    assert index > 0
    external = owner.assets_file.externals[index - 1]
    for i, candidate in enumerate(file.externals, 1):
        if candidate.path == external.path:
            return pointer(i, ptrid(ref))
    file.externals.append(copy.copy(external))
    return pointer(len(file.externals), ptrid(ref))


if __name__ == "__main__":
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("proof", type=Path)
    parser.add_argument("--stock-polymer-only", action="store_true")
    parser.add_argument("--selected-finishes-only", action="store_true")
    parser.add_argument("--handle-bipod-only", action="store_true")
    parser.add_argument("--handle-faces-only", action="store_true")
    args = parser.parse_args()
    if args.handle_faces_only:
        handle_faces_only(args.source, args.output, args.proof)
    elif args.handle_bipod_only:
        repair_handle_bipod(args.source, args.output, args.proof)
    elif args.stock_polymer_only or args.selected_finishes_only:
        selected_finishes_only(args.source, args.output, args.proof, args.selected_finishes_only)
    else:
        bake(args.source, args.output, args.proof)
