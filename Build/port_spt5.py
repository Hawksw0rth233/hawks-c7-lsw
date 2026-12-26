"""Port the staged C7 assets to SPT 5.0 using the native M4 hierarchy and Type 7 stock seat."""

import argparse
import json
import shutil
from ctypes import c_float
from pathlib import Path
import UnityPy

parser = argparse.ArgumentParser()
parser.add_argument("game", type=Path, help="SPT 5.0.0 game directory")
parser.add_argument(
    "source",
    type=Path,
    help="Rebound C7 asset directory with bundles.json and bundles/",
)
parser.add_argument("out", type=Path, help="New output mod directory")
args = parser.parse_args()
W = args.game / "EscapeFromTarkov_Data/StreamingAssets/Windows"
db = args.game / "SPT_Runtime/SPT_Data/database/templates/items.json"
items = json.loads(db.read_text(encoding="utf-8-sig"))


def path(tpl):
    return W / items[tpl]["_props"]["Prefab"]["path"]


def ab(objects):
    return next(obj for obj in objects.values() if obj.type.name == "AssetBundle")


def deps(asset):
    return [item.path.split("/")[-1].lower() for item in asset.externals]


def load(f):
    env = UnityPy.load(f.read_bytes())
    return env, env.assets[0], env.assets[0].objects


def get(f):
    e, a, o = load(f)
    d = {}

    def walk(i):
        z = i.read()
        return (
            walk(o[z.m_Father.path_id]) + "/" if z.m_Father.path_id else ""
        ) + z.m_GameObject.read().m_Name

    for i in o.values():
        if i.type.name == "GameObject":
            t = i.read()
            tr = o[t.m_Component[0].component.path_id]
            k = walk(tr)
            d[k] = {
                o[u.component.path_id].type.name: o[u.component.path_id]
                for u in t.m_Component
            }
            d[k]["go"] = i
    return e, a, o, d


out = args.out
folder = out / "bundles"
shutil.copytree(args.source / "bundles", folder)
shutil.copy2(args.source / "bundles.json", out)
low = folder / "hawks_c7_lsw_lower_buffer_seat.bundle"
tube = folder / "hawks_c7_lsw_tube_collar_inset.bundle"
m4 = path("5447a9cd4bdc2dbd208b4567")


def stock(f):
    return next(
        v["Transform"].read_typetree()
        for k, v in get(f)[3].items()
        if k.endswith("/mod_stock")
    )


seat = stock(path("68a639748e1fe612970728e9"))
end = stock(path("68a63c5ce1fb670852024661"))
# C7 rear face sits forward of the Type 7 full-width shoulder.
end["m_LocalPosition"]["z"] = c_float(end["m_LocalPosition"]["z"] + 0.00665).value
fields = ["m_LocalPosition", "m_LocalRotation", "m_LocalScale"]


def align(obj, src):
    t = obj.read_typetree()
    for k in fields:
        t[k] = src[k]
    obj.save_typetree(t)


e, a, o, d = get(folder / tube.name)
align(next(v["Transform"] for k, v in d.items() if k.endswith("/mod_stock")), end)
(folder / tube.name).write_bytes(e.file.save(packer="lz4"))
e, a, o, d = get(m4)
_, b, p, q = get(folder / low.name)
assert d.keys() == q.keys()
# The 5.0 donor has one fewer external. Remap only the C7 mesh and audio dependencies.
assert len(a.externals) == 14 and len(b.externals) == 17
a.externals.extend(b.externals[15:])


def ref(r):
    assert r["m_FileID"] in (16, 17)
    return dict(r, m_FileID=r["m_FileID"] - 1)


t = ab(o).read_typetree()
u = ab(p).read_typetree()
extra = [ref(x) for x in u["m_PreloadTable"] if x["m_FileID"] > 15]
extra = list({tuple(x.items()): x for x in extra}.values())
for k, v in d.items():
    if k.endswith("/mod_stock"):
        align(v["Transform"], seat)
    if k.endswith("/mod_pistol_grip"):
        align(v["Transform"], q[k]["Transform"].read_typetree())
    if "MeshFilter" not in v or k.endswith("/MuzzleJetCombinedMesh"):
        continue
    m = v["MeshFilter"].read_typetree()
    m["m_Mesh"] = ref(q[k]["MeshFilter"].read_typetree()["m_Mesh"])
    v["MeshFilter"].save_typetree(m)
    r = v["MeshRenderer"].read_typetree()
    z = q[k]["MeshRenderer"].read_typetree()
    r["m_Materials"] = [ref(y) for y in z["m_Materials"]]
    assert all(y in extra for y in [m["m_Mesh"]] + r["m_Materials"])
    v["MeshRenderer"].save_typetree(r)


def sound(ob):
    return next(
        i
        for i in ob.values()
        if i.type.name == "MonoBehaviour"
        and i.read().m_Script.read().m_ClassName == "WeaponSoundPlayer"
    )


x = sound(o).read_typetree()
y = sound(p).read_typetree()
for field in ("Body", "BodySilenced"):
    x[field] = ref(y[field])
    assert x[field] in extra
sound(o).save_typetree(x)
for k in ["m_Name", "m_AssetBundleName"]:
    t[k] = u[k]
t["m_Dependencies"] = list(dict.fromkeys(t["m_Dependencies"] + deps(a)[14:]))


def extend(info):
    i = info["preloadIndex"]
    n = info["preloadSize"]
    info["preloadIndex"] = len(t["m_PreloadTable"])
    info["preloadSize"] = n + len(extra)
    t["m_PreloadTable"] += t["m_PreloadTable"][i : i + n] + extra


for k, v in t["m_Container"]:
    if k.endswith(".prefab"):
        extend(v)
t["m_Container"] = [
    (
        k.lower().replace(m4.stem + ".prefab", low.stem + ".prefab")
        if k.endswith(".prefab")
        else k,
        v,
    )
    for k, v in t["m_Container"]
]
if t["m_MainAsset"]["preloadSize"]:
    extend(t["m_MainAsset"])
ab(o).save_typetree(t)
src = a.name
dst = b.name
for i in o.values():
    raw = i.get_raw_data()
    if src.encode() in raw:
        i.set_raw_data(raw.replace(src.encode(), dst.encode()))
e.file.files = {k.replace(src, dst): v for k, v in e.file.files.items()}
(folder / low.name).write_bytes(e.file.save(packer="lz4"))
manifest = json.loads((out / "bundles.json").read_bytes())
native = json.loads((W / "Windows.json").read_bytes())[m4.relative_to(W).as_posix()][
    "Dependencies"
]
for row in manifest["manifest"]:
    if row["key"] == low.name:
        row["dependencyKeys"] = list(
            dict.fromkeys(
                native + [s for s in row["dependencyKeys"] if s.startswith("hawks")]
            )
        )
(out / "bundles.json").write_text(json.dumps(manifest, indent=2))
for f, expected in [(low, seat), (tube, end)]:
    hits = [
        v["Transform"].read_typetree()
        for k, v in get(folder / f.name)[3].items()
        if k.endswith("/mod_stock")
    ]
    assert hits and all(x[z] == expected[z] for x in hits for z in fields)
    print(f.name, len(hits))
