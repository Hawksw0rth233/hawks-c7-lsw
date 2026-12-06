from native_prefabs import *
from UnityPy.helpers.MeshHelper import MeshHandler

for key in ("lower","upper","front","stock","grip","charge","muzzle","magazine","foregrip","bipod","rear","handle"):
    p=Prefab(key)
    best = {}
    for _,f,node in p.filters.values():
        name=p.name(node)
        if name in best or "LOD1" in name or "LOD2" in name or "LOD3" in name: continue
        root=0
        if key=="lower":
            cursor=node
            while cursor and p.name(cursor)!="weapon": cursor=p.parent(cursor)
            if not cursor: continue
            root=cursor
        mesh_ref=f["m_Mesh"]
        try:
            reader=p.file.objects[ptrid(mesh_ref)] if ptrfid(mesh_ref)==0 else None
            if reader is None: continue
            mesh=MeshHandler(reader.read())
            mesh.process()
            vertices=np.asarray(mesh.m_Vertices)
            transform=p.world(node,root)
            points=vertices @ transform[:3,:3].T + transform[:3,3]
            best[name]=[points.min(axis=0).round(5).tolist(),points.max(axis=0).round(5).tolist()]
        except Exception as e: print(name,repr(e))
    print(key, json.dumps(best))
