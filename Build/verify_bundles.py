from collections import Counter
from assembly import *
from audio import AUDIO, AUDIO_CAB, BODY, SILENCED, TICKS, FPS
from prefabs import PARTS, STAGE, OUT, PAYLOAD, CATALOG, part_bundle, pointer
from native_finish import surface_groups

def open_bundle(name):
    env=UnityPy.load(str(OUT/name))
    header=next(obj for obj in env.objects if obj.type.name=="AssetBundle")
    return env,header,header.read_typetree()

manifest=json.loads((STAGE/"bundles.json").read_text())["manifest"]
known={row["key"] for row in manifest}
assert len(manifest)==12
for row in manifest:
    assert (OUT/row["key"]).is_file()
    assert all(dep in CATALOG or dep in known for dep in row["dependencyKeys"]), row

payload,mesh_header,_=open_bundle(PAYLOAD)
mesh_ids={o.path_id for o in payload.objects if o.type.name=="Mesh"}
mat_ids={o.path_id for o in payload.objects if o.type.name=="Material"}
assert len(mesh_ids) in (20,21)
meshes={o.path_id:o for o in payload.objects}
material_names={meshes[path].peek_name() for path in mat_ids}
assert material_names == set(surface_groups()) or len(mat_ids)==7, material_names
for path in mat_ids:
    t=meshes[path].read_typetree()
    assert t["m_Shader"]["m_FileID"]>0
    maps=dict(t["m_SavedProperties"]["m_TexEnvs"])
    for slot in ("_MainTex","_BumpMap","_SpecMap"):
        assert maps[slot]["m_Texture"]["m_PathID"] in meshes

audio,_,_ = open_bundle(AUDIO)
banks=set()
for obj in audio.objects:
    if obj.type.name=="AudioClip":
        t=obj.read_typetree()
        assert t["m_Frequency"]==FPS and t["m_Channels"]==2
        assert abs(t["m_Length"]-TICKS[-1]/FPS)<1e-6
    if obj.path_id in (BODY,SILENCED):
        banks.add(obj.path_id)
        t=obj.read_typetree()
        assert abs(t["_clipLiength"]-TICKS[-1]/FPS)<1e-6
        for env in t["Environments"]:
            for distance in env["Clips"]:
                assert all(ptrid(ref) in obj.assets_file.objects for ref in distance["Clips"])
assert banks=={BODY,SILENCED}

mesh_cab=next(name for name, file in next(iter(payload.files.values())).files.items() if file is mesh_header.assets_file)
actual={}
for part in PARTS:
    name=part_bundle(part)
    env,header,tree = open_bundle(name)
    assert tree["m_AssetBundleName"]==name
    assert any(path.endswith(Path(name).stem+".prefab") for path,_ in tree["m_Container"]), part
    prefab=Prefab.__new__(Prefab)
    prefab.key=part
    prefab.names={obj.path_id:obj.peek_name() for obj in env.objects if obj.type.name=="GameObject"}
    prefab.nodes={obj.path_id:(obj,obj.read_typetree()) for obj in env.objects if obj.type.name=="Transform"}
    linked=[i+1 for i,ref in enumerate(header.assets_file.externals) if ref.path.endswith("/"+mesh_cab)]
    mesh_ext,=linked
    count=0
    for o in env.objects:
        if o.type.name == "MeshFilter":
            m=o.read_typetree()["m_Mesh"]
            if ptrfid(m)==mesh_ext:
                assert ptrid(m) in mesh_ids
                count+=1
            if part in ("tube","front"):
                expected = "hawks_c7_lsw_inset_collar" if part=="tube" else "hawks_c7_lsw_integral_front"
                assert ptrfid(m)==0 and o.assets_file.objects[ptrid(m)].peek_name()==expected
                count+=1
        if o.type.name=="MeshRenderer":
            for p in o.read_typetree()["m_Materials"]:
                if ptrfid(p)==mesh_ext: assert ptrid(p) in mat_ids
        if part=="lower" and o.type.name=="MonoBehaviour":
            try: t=o.read_typetree()
            except (ValueError,AttributeError,TypeError): continue
            if "BodySilenced" in t and "Tail" in t:
                audio_ext,=[i+1 for i,ref in enumerate(header.assets_file.externals) if ref.path.endswith("/"+AUDIO_CAB)]
                assert t["Body"]==pointer(audio_ext,BODY) and t["BodySilenced"]==pointer(audio_ext,SILENCED)
                assert t["Tail"]["m_FileID"]!=audio_ext and t["TailSilenced"]["m_FileID"]!=audio_ext
    assert count>=1
    for slot,key in PARENTS.get(part,{}).items():
        nodes=[n for n in prefab.nodes if prefab.name(n)==slot]
        assert nodes,(part,slot)
        for node in nodes:
            frame=weapon_node(prefab,node) if part=="lower" else 0
            measured=FRAMES[part]@prefab.world(node,frame)@ATTACH
            assert np.allclose(measured,FRAMES[key],atol=1e-5),(part,slot)
    for name,point in {"front":("mod_align_front", FRONT_POST),"rear":("mod_align_rear",REAR_APERTURE)}.items():
        if name!=part: continue
        node=next(n for n in prefab.nodes if prefab.name(n)==point[0])
        actual[name]=(FRAMES[part] @ prefab.world(node))[:3,3]
        assert np.allclose(actual[name],source(point[1]),atol=1e-6)
assert abs(actual["front"][0]-actual["rear"][0])<1e-6
m4_front = Prefab("m4_front")
anchor, = (n for n in m4_front.nodes if m4_front.name(n) == "mod_align_front")
mounted = FRAMES["front"] @ m4_front.world(anchor) @ ATTACH
assert not any("m4_front" in key for key in known)
env, _, _ = open_bundle(part_bundle("clamp"))
clamp = Prefab.__new__(Prefab)
clamp.names = {o.path_id:o.peek_name() for o in env.objects if o.type.name == "GameObject"}
clamp.nodes = {o.path_id:(o,o.read_typetree()) for o in env.objects if o.type.name == "Transform"}
original = Prefab("clamp")
for _, _, node in original.filters.values():
    assert np.allclose(mounted @ clamp.world(node), FRAMES["clamp"] @ original.world(node), atol=1e-5)
for index, side in enumerate((-1, 1)):
    name = ("mod_tactical", "mod_tactical_001")[index]
    node, = (n for n in clamp.nodes if clamp.name(n) == name)
    expected = shift([side*.0332, -.0014, .0008])
    expected[:3,:3] = Rotation.from_euler("z", -side*pi/2).as_matrix()
    assert np.allclose(mounted @ clamp.world(node) @ ATTACH, FRAMES["clamp"] @ expected, atol=1e-5)
print(f"{len(manifest)} bundles, {len(mesh_ids)} meshes, {len(mat_ids)} native AR materials, all factory attachment transforms and iron sight anchors verified")


# Reconstruct idle-open from the shipped animation tracks, including keyed translations.
from UnityPy.helpers.MeshHelper import MeshHandler
from zlib import crc32
environment, _, _ = open_bundle(part_bundle("bipod"))
legs = Prefab.__new__(Prefab)
legs.names = {o.path_id:o.peek_name() for o in environment.objects if o.type.name == "GameObject"}
legs.nodes = {o.path_id:(o,o.read_typetree()) for o in environment.objects if o.type.name == "Transform"}
names = {legs.name(n):n for n in legs.nodes}
clip, = (o.read_typetree() for o in environment.objects
         if o.type.name == "AnimationClip" and o.peek_name().endswith("idle_open"))
values = clip["m_MuscleClip"]["m_Clip"]["data"]["m_ConstantClip"]["data"]
tracks = {(b["path"],b["attribute"]):values[i*3:i*3+3]
          for i,b in enumerate(clip["m_ClipBindingConstant"]["genericBindings"])}
support = legs.world(names["bipod_ground"])[:3,3]
settings = json.loads((DB/"globals.json").read_text(encoding="utf-8-sig"))["config"]["MountingSettings"]["PointDetectionSettings"]
for side in ("left","right"):
    joint = names[f"mod_bipod_{side}"]
    path = crc32(f"mod_bipod_{side}_procedural/mod_bipod_{side}".encode())
    position, angles, scale = (tracks[path, attribute] for attribute in (1,4,3))
    pose = shift(position)
    pose[:3,:3] = Rotation.from_euler("zxy", [angles[2], angles[0], angles[1]], degrees=True).as_matrix() @ np.diag(scale)
    for lod in ("LOD0","LOD1"):
        node, = (n for n in legs.nodes if legs.name(n).endswith(f"_{side}_{lod}"))
        mesh_filter, = (o.read_typetree() for o in environment.objects if o.type.name == "MeshFilter"
                        and o.read_typetree()["m_GameObject"] == legs.nodes[node][1]["m_GameObject"])
        mesh = MeshHandler(meshes[ptrid(mesh_filter["m_Mesh"])].read())
        mesh.process()
        transform = legs.world(legs.parent(joint)) @ pose @ legs.world(node, joint)
        verts = np.asarray(mesh.m_Vertices) @ transform[:3,:3].T + transform[:3,3]
        height = verts[:,1].min()
        assert abs(height-support[1]+settings["PointHorizontalMountOffset"]) < .0003, (side,lod,height,support)
        soles = verts[verts[:,1] <= height+.012] - support
        clearance = min(np.min(soles[:,2]*np.cos(yaw) + soles[:,0]*np.sin(yaw))
                        for yaw in np.deg2rad(np.arange(-15,16)))
        assert clearance >= .045, (side,lod,clearance)
        print(f"{side} {lod}: minimum tabletop edge clearance {clearance*1000:.1f} mm")
