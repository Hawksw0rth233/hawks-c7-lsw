import json
from collections import defaultdict
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Build"))
from audit_mesh import components, describe

FRAMES=json.loads((ROOT/"Work/mesh_frames.json").read_text())
SCALE=.11655
ORIGIN=Vector((-.2464479,3.641,.010))
selected=defaultdict(list)
polymer_components = {"handguard": {2, 3}, "handle": {4}, "foregrip": {1}}

def collect(obj,key,comp,material_override=None):
    selected[key].extend((obj,t,material_override) for t in comp)

partitions={
    "c7_lsw_barrel":{
        "barrel":{6,11,20,25},
        "handguard":{2,3,7,12,15,16,21,22},
        "front":{0,8,10,13,14,19,23,26},
        "muzzle":{5},
        "handle":{4,9,18,24},
        "foregrip":{1,17},
    },
    "c7_lsw":{
        "upper":{0,2,5,9,20,27,38},
        "handguard":{3,13,24},
        "stock":{7,10,14,25,36,37,41,45},
        "grip":{4,26},
        "tube":{15},
        "charge":{8,19,30,42},
        "bolt":{6,16,29,35,44},
        "trigger":{18},
        "selector":{12},
        "release":{17,21},
        "bolt_catch":{11},
    },
    "rear_sight":{"rear_base":{1,3,5},"rear_up":{0,2,4}},
    "c7_lsw_bipod":{"bipod_left":{2,3},"bipod_right":{1,4}},
    "pic_rail_clamp":{},
}
defaults={"c7_lsw":"lower","c7_lsw_bipod":"bipod","pic_rail_clamp":"clamp"}
for obj_name, parts in partitions.items():
    obj=bpy.data.objects[obj_name]
    reverse={index:key for key,indices in parts.items() for index in indices}
    assert len(reverse)==sum(len(v) for v in parts.values())
    for index, tris in enumerate(components(obj)):
        part=reverse.get(index,defaults.get(obj_name))
        assert part is not None, (obj_name,index,describe(obj,tris))
        polymer = index in polymer_components.get(part, ())
        collect(obj,part,tris, f"c7_lsw_{part}_polymer" if polymer else None)
selected["rear_down"]=selected["rear_up"]

def export(key,triangles):
    frame=Matrix(FRAMES[key])
    frame_normal=frame.to_3x3().inverted().transposed()
    vertices,normals,uvs=[],[],[]
    surfaces=defaultdict(list)
    rear_pivot=Vector((-.2464479,1.3327049,.281544))
    fold=Matrix.Rotation(-1.50,3,"X")
    for obj,tri,material_override in triangles:
        mesh=obj.data
        matrix=obj.matrix_world
        world_normal=matrix.to_3x3().inverted().transposed()
        material=material_override or obj.material_slots[tri.material_index].material.name.split(".")[0]
        for li in reversed(tri.loops):
            vertex=matrix @ mesh.vertices[mesh.loops[li].vertex_index].co
            normal=(world_normal @ mesh.corner_normals[li].vector).normalized()
            if key=="rear_down":
                vertex=rear_pivot+fold @ (vertex-rear_pivot)
                normal=fold @ normal
            point=(vertex-ORIGIN)*SCALE
            point.x=-point.x
            normal.x=-normal.x
            surfaces[material].append(len(vertices)//3)
            vertices.extend(frame @ point)
            normals.extend((frame_normal @ normal).normalized())
            uvs.extend(mesh.uv_layers.active.data[li].uv)
    assert vertices and len(vertices)==len(normals)
    data=dict(vertices=vertices,normals=normals,uvs=uvs,
              surfaces=[dict(material=mat,indices=indices) for mat,indices in surfaces.items()])
    (ROOT/"Unity/Assets/Input"/(key+".json")).write_text(json.dumps(data,separators=(",",":")))
    print(key,len(triangles),",".join(surfaces))

parts = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else FRAMES
for key in parts:
    export(key,selected[key])
