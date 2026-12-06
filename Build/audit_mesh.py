import json
from collections import Counter
from pathlib import Path
import bpy

ROOT = Path(bpy.path.abspath("//")).parent
OUTPUT = (Path(__file__).resolve().parents[1] / "Work")

def components(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    adjacency = list(range(len(mesh.vertices)))
    def leader(index):
        while adjacency[index] != index:
            adjacency[index] = adjacency[adjacency[index]]
            index = adjacency[index]
        return index
    # Merge UV/normal seams at coincident positions before finding loose parts.
    positions = {}
    for v in mesh.vertices:
        key = tuple(round(float(c), 5) for c in v.co)
        adjacency[v.index] = positions.setdefault(key, v.index)
    for edge in mesh.edges:
        a, b = edge.vertices
        adjacency[leader(a)] = leader(b)
    groups = {}
    for tri in mesh.loop_triangles:
        groups.setdefault(leader(tri.vertices[0]), []).append(tri)
    return sorted(groups.values(), key=lambda tris: (-len(tris), tris[0].index))

def describe(obj, tris):
    ids = {v for tri in tris for v in tri.vertices}
    vertices = [obj.data.vertices[i] for i in ids]
    extents = list(zip(*(obj.matrix_world @ v.co for v in vertices)))
    groups = Counter(obj.vertex_groups[max(v.groups, key=lambda g: g.weight).group].name
                     for v in vertices if v.groups)
    mats = Counter(obj.material_slots[t.material_index].material.name for t in tris)
    return dict(n=len(tris), bounds=[[round(min(a), 5), round(max(a), 5)] for a in extents],
                groups=dict(groups.most_common()), materials=dict(mats))

if __name__ == "__main__":
    data = {obj.name: [describe(obj, tris) for tris in components(obj)]
            for obj in bpy.context.scene.objects if obj.type == "MESH"}
    (OUTPUT / "components.json").write_text(json.dumps(data, indent=2))
    for name, clusters in data.items():
        print(name, "components", len(clusters))
        for index, row in enumerate(clusters):
            if row["n"] >= 26:
                print(index, row["n"], row["bounds"], row["groups"], list(row["materials"]))
    for arm in (obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"):
        for bone in arm.data.bones:
            print("BONE", bone.name, tuple(arm.matrix_world @ bone.head_local))
