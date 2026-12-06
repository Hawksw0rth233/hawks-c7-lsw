import copy
import hashlib
from struct import Struct
from zlib import crc32

from assembly import *
from audio import AUDIO,AUDIO_CAB,BLEND,BODY,SILENCED,pointer
from native_finish import add_asset, material_name
from receiver_visuals import bind_bundle

STAGE=ROOT/"Staging"
OUT=STAGE/"bundles"
PAYLOAD="hawks_c7_lsw_meshes.bundle"
PARTS=("lower","barrel","handguard","tube","front","rear","bipod","clamp","handle","foregrip")
CATALOG=json.loads((BASE/"Windows.json").read_text(encoding="utf-8-sig"))


def part_bundle(key):
    suffix = {"lower": "_buffer_seat", "tube": "_collar_inset", "front": "_native_clamp_mount", "clamp": "_native_anchor", "bipod": "_table_contact"}.get(key, "")
    return f"hawks_c7_lsw_{key}{suffix}.bundle"

def external(prefab,cab):
    stub=copy.copy(prefab.file.externals[0])
    stub.path=f"archive:/{cab}/{cab}"
    stub.guid=bytes(16)
    prefab.file.externals.append(stub)
    return len(prefab.file.externals)

def new_id(prefab,name):
    value=int.from_bytes(hashlib.sha256((prefab.key+":"+name).encode()).digest()[:8],"little",signed=True)
    assert value not in prefab.file.objects
    return value

def clone_node(prefab,src,name):
    source,source_data=prefab.nodes[src]
    source_go=prefab.file.objects[ptrid(source_data["m_GameObject"])]
    go=copy.copy(source_go)
    go.path_id=new_id(prefab,name+"-go")
    transform=copy.copy(source)
    transform.path_id=new_id(prefab,name)
    go_tree=source_go.read_typetree()
    go_tree["m_Name"]=name
    comp=copy.deepcopy(go_tree["m_Component"][0])
    comp["component"]=pointer(0,transform.path_id)
    go_tree["m_Component"]=[comp]
    go.save_typetree(go_tree)
    t=copy.deepcopy(source_data)
    t["m_GameObject"]=pointer(0,go.path_id)
    t["m_Children"]=[]
    transform.save_typetree(t)
    prefab.names[go.path_id]=name
    prefab.file.objects[go.path_id]=go
    prefab.file.objects[transform.path_id]=transform
    prefab.nodes[transform.path_id]=(transform,t)
    parent,p_tree=prefab.nodes[prefab.parent(transform.path_id)]
    p_tree["m_Children"].append(pointer(0,transform.path_id))
    parent.save_typetree(p_tree)
    return [pointer(0,go.path_id),pointer(0,transform.path_id)]

def rename(prefab,node,name):
    _,t=prefab.nodes[node]
    go_id=ptrid(t["m_GameObject"])
    go=prefab.file.objects[go_id]
    data=go.read_typetree()
    data["m_Name"]=name
    go.save_typetree(data)
    prefab.names[go_id]=name

def place(prefab,node,world):
    parent=prefab.parent(node)
    if prefab.key=="lower":
        frame=weapon_node(prefab,node)
        parent_frame=prefab.world(parent,frame)
    else:
        parent_frame=FRAMES[prefab.key] @ prefab.world(parent)
    set_matrix(prefab,node,np.linalg.inv(parent_frame)@world)

def apply_sockets(prefab):
    key=prefab.key
    added=[]
    if key == "tube":
        # Adjust the tube mesh independently of its attachment sockets.
        for _, _, node in prefab.filters.values():
            placement = prefab.world(node)
            placement[2, 3] += C7_BUFFER_ADVANCE
            set_matrix(prefab, node, np.linalg.inv(prefab.world(prefab.parent(node))) @ placement)
    if key=="handguard":
        names={"mod_mount_000":"mod_foregrip","mod_mount_001":"mod_mount","mod_mount_002":"unused_mount"}
        for n in list(prefab.nodes):
            if prefab.name(n) in names: rename(prefab,n,names[prefab.name(n)])
    if key=="barrel":
        gas_block=next(n for n in prefab.nodes if prefab.name(n)=="mod_gas_block")
        added.extend(clone_node(prefab,gas_block,"mod_bipod"))
    if key=="front":
        anchor=next(n for n in prefab.nodes if prefab.name(n)=="mod_align_front")
        added.extend(clone_node(prefab,anchor,"mod_mount"))
    if key=="clamp":
        anchor=next(n for n in prefab.nodes if prefab.name(n)=="mod_bipod")
        rename(prefab,anchor,"mod_tactical")
        added.extend(clone_node(prefab,anchor,"mod_tactical_001"))
        for index, side in enumerate((-1,1)):
            name=("mod_tactical","mod_tactical_001")[index]
            node=next(n for n in prefab.nodes if prefab.name(n)==name)
            socket=np.eye(4)
            socket[:3,:3]=Rotation.from_euler("z",-side*pi/2).as_matrix()
            socket[:3,3]=[side*.0332,-.0014,.0008]
            set_matrix(prefab,node,socket @ np.linalg.inv(ATTACH))
    for node in list(prefab.nodes):
        name=prefab.name(node)
        if name in PARENTS.get(key,{}):
            place(prefab,node,FRAMES[PARENTS[key][name]] @ np.linalg.inv(ATTACH))
        elif key=="barrel" and name in {"fireport","muzzleflash_000"}:
            # The detachable muzzle can provide its own native effect points.
            p=source((-.2464479,-4.403,-.00222))
            m=FRAMES[key]@prefab.world(node)
            m[:3,3]=p
            place(prefab,node,m)
        elif key=="upper" and name=="mod_scope":
            m=FRAMES[key]@prefab.world(node)
            m[2,3]=source((-.2464479,.65,.222))[2]
            place(prefab,node,m)
        elif key=="upper" and name=="shellport":
            m=FRAMES[key]@prefab.world(node)
            m[:3,3]=source((-.395,.49,-.057))
            place(prefab,node,m)
        elif key=="front" and name=="mod_align_front":
            m=FRAMES[key]@prefab.world(node)
            m[:3,3]=source(FRONT_POST)
            place(prefab,node,m)
        elif key=="rear" and name in {"mod_align_rear","mod_aim_camera"}:
            m=FRAMES[key]@prefab.world(node)
            target=source(REAR_APERTURE)
            m[:2,3]=target[:2] if name=="mod_align_rear" else m[:2,3]
            if name=="mod_aim_camera":
                m[0,3]=target[0]
            m[2,3]=target[2]
            place(prefab,node,m)
        elif key=="foregrip" and name in {"weapon_l_hand","mod_hand","left_hand","hand_left"}:
            m=FRAMES[key]@prefab.world(node)
            m[:3,3]=source((-.2464479,-1.352,-.83))
            place(prefab,node,m)
    if key == "clamp":
        root, = (n for n in prefab.nodes if prefab.parent(n) == 0)
        for child in prefab.children(root):
            set_matrix(prefab, child, CLAMP_GEOMETRY @ matrix(prefab.nodes[child][1]))
    return added

def mesh_center(mesh_obj):
    aabb=mesh_obj.read_typetree()["m_LocalAABB"]
    return np.r_[xyz(aabb["m_Center"]),1.0]


def recess_buffer_collar(prefab, source):
    node = next(n for _, _, n in prefab.filters.values() if prefab.name(n).endswith("_LOD0"))
    placement = prefab.world(node)
    axis = placement[2,:3]
    tree = source.read_typetree()
    data = tree["m_VertexData"]
    channels = data["m_Channels"]
    assert [(channels[i]["offset"],channels[i]["dimension"]) for i in (0,1,2,4)] == [
        (0,3),(12,3),(24,4),(40,2)]
    vertices = np.frombuffer(data["m_DataSize"],dtype="<f4").reshape(-1,12).copy()
    positions = vertices[:,:3]
    depth = positions @ axis + placement[2,3]
    rings = np.isclose(depth,-.00260,atol=2e-6) | np.isclose(depth,-.000084,atol=2e-6)
    assert len(np.unique(positions[rings].round(6),axis=0)) == 128
    # Seat both edges of the collar beyond the deepest part of the receiver bevel.
    recess = .00280
    positions[rings] += recess * axis
    corners = np.frombuffer(bytes(tree["m_IndexBuffer"]),dtype="<u4").reshape(-1,3)
    assert np.array_equal(np.sort(corners.ravel()),np.arange(len(vertices)))
    old_span = np.ptp(depth[corners],axis=1)
    new_span = np.ptp((depth + rings * recess)[corners],axis=1)
    changed = np.abs(old_span-new_span)>1e-7
    assert np.all(old_span[changed]>1e-6) and np.all(new_span[changed]>1e-6)
    selected = corners[changed].ravel()
    scales = np.repeat(new_span[changed]/old_span[changed],3)
    for field,factor in ((slice(3,6),1/scales),(slice(6,9),scales)):
        vectors = vertices[selected,field]
        vectors += ((vectors @ axis) * (factor-1))[:,None] * axis
        vertices[selected,field] = vectors / np.maximum(np.linalg.norm(vectors,axis=1,keepdims=True),1e-12)
    data["m_DataSize"] = vertices.tobytes()
    tree["m_Name"] = "hawks_c7_lsw_inset_collar"
    native = next(o for o in prefab.objects if o.type.name=="Mesh" and o.peek_name().endswith("_LOD0"))
    mesh = add_asset(prefab.file,native,tree["m_Name"])
    mesh.save_typetree(tree)
    return mesh


def retarget_bipod_clips(prefab):
    scales = {crc32(f"mod_bipod_{side}_procedural/mod_bipod_{side}".encode()): angle / -90.0
              for side, (_, _, angle) in BIPOD_DEPLOYMENT.items()}
    frame_header = Struct("<fi")
    keyframe = Struct("<i4f")
    for obj in prefab.objects:
        if obj.type.name != "AnimationClip":
            continue
        data = obj.read_typetree()
        bindings = data["m_ClipBindingConstant"]["genericBindings"]
        assert all(b["typeID"] == 4 and b["attribute"] in (1, 3, 4) for b in bindings)
        tracks = {index * 3: scales[b["path"]] for index, b in enumerate(bindings)
                  if b["attribute"] == 4 and b["path"] in scales}
        assert len(tracks) == len(scales)
        clip = data["m_MuscleClip"]["m_Clip"]["data"]
        streamed = clip["m_StreamedClip"]
        constant = clip["m_ConstantClip"]["data"]
        stream_count = streamed["curveCount"]
        assert clip["m_DenseClip"]["m_CurveCount"] == 0
        assert stream_count + len(constant) == 3 * len(bindings)
        raw = bytearray(np.asarray(streamed["data"],dtype="<u4").tobytes())
        offset = 0
        while offset < len(raw):
            _, count = frame_header.unpack_from(raw,offset)
            offset += frame_header.size
            for _ in range(count):
                track, *curve = keyframe.unpack_from(raw,offset)
                if track in tracks:
                    keyframe.pack_into(raw,offset,track,*(value * tracks[track] for value in curve))
                offset += keyframe.size
        assert offset == len(raw)
        streamed["data"] = np.frombuffer(raw,dtype="<u4").tolist()
        for track, scale in tracks.items():
            if track >= stream_count:
                constant[track - stream_count] *= scale
        obj.save_typetree(data)

def build_part(key,mesh_file):
    prefab=Prefab(key)
    destination=part_bundle(key)
    new_cab="CAB-"+hashlib.md5(destination.encode()).hexdigest()
    mesh_cab=next(k for k in next(iter(mesh_file.files.values())).files if not k.endswith(".resS"))
    file_id=external(prefab,mesh_cab)
    meshes={o.peek_name():o for o in mesh_file.objects if o.type.name=="Mesh"}
    mats={o.peek_name():o for o in mesh_file.objects if o.type.name=="Material"}
    added=apply_sockets(prefab)
    if key=="tube":
        meshes[key]=recess_buffer_collar(prefab,meshes[key])
    if key=="front":
        meshes[key]=integral_front_mesh(prefab, meshes)
    if key=="bipod":
        move_legs(prefab)
        retarget_bipod_clips(prefab)
    binding={}
    refs=[]
    min_points=[]
    max_points=[]
    frames={}
    for obj,filter_tree,node in prefab.filters.values():
        part=local_mesh_name(prefab,node)
        if part is None:
            assert key=="lower",prefab.name(node)
            continue
        mesh=meshes[part]
        if part not in frames or "_LOD0" in prefab.name(node):
            frames[part]=prefab.world(node,weapon_node(prefab,node)) if key=="lower" else prefab.world(node)
        names=(ROOT/"Work"/f"{part}-materials.txt").read_text(encoding="utf-8-sig").splitlines()
        if names[0] not in mats:
            names=[material_name(part,name) for name in names]
        material_refs=[pointer(file_id,mats[name].path_id) for name in names]
        mesh_ref=pointer(0 if part in ("front","tube") else file_id,mesh.path_id)
        filter_tree["m_Mesh"]=mesh_ref
        obj.save_typetree(filter_tree)
        binding[ptrid(filter_tree["m_GameObject"])]=material_refs
        refs.extend([mesh_ref,*material_refs])
    for obj,_,node in prefab.filters.values():
        part=local_mesh_name(prefab,node)
        if part is None: continue
        # Donor LODs occasionally have different local mesh axes. Keep the
        # exact same placement for the replacement mesh at every LOD.
        parent=prefab.parent(node)
        scope=weapon_node(prefab,node) if key=="lower" else 0
        assert scope or key!="lower"
        current=prefab.world(node,scope)
        canonical=frames[part]
        if not np.allclose(current,canonical,atol=1e-5):
            set_matrix(prefab,node,np.linalg.inv(prefab.world(parent,scope))@canonical)
    for part,m in frames.items():
        b=meshes[part].read_typetree()["m_LocalAABB"]
        center=(m@mesh_center(meshes[part]))[:3]
        ext=np.abs(m[:3,:3])@xyz(b["m_Extent"])
        min_points.append(center-ext)
        max_points.append(center+ext)
    center=(np.min(min_points,axis=0)+np.max(max_points,axis=0))/2
    if key=="bipod":
        from UnityPy.helpers.MeshHelper import MeshHandler
        feet=[]
        heels=[]
        for _,_,node in prefab.filters.values():
            part=local_mesh_name(prefab,node)
            if part not in {"bipod_left","bipod_right"} or not prefab.name(node).endswith("_LOD0"):
                continue
            _, _, open_angle = BIPOD_DEPLOYMENT[part.removeprefix("bipod_")]
            leg=prefab.world(prefab.parent(node))
            opened=leg @ rotate_x(np.deg2rad(open_angle)) @ np.linalg.inv(leg) @ prefab.world(node)
            mesh=MeshHandler(meshes[part].read())
            mesh.process()
            vertices=np.asarray(mesh.m_Vertices) @ opened[:3,:3].T + opened[:3,3]
            vertices=np.unique(vertices.round(7),axis=0)
            sole_height=vertices[:,1].min()
            weights=np.exp(-((vertices[:,1]-sole_height)/.0016)**2)
            x,z=np.average(vertices[:,[0,2]],axis=0,weights=weights)
            feet.append([x,sole_height,z])
            # Keep the whole shoe on the surface at either end of the native
            # bipod yaw range. Root-local +Z points towards the muzzle.
            shoe = vertices[vertices[:,1] <= sole_height + .012]
            yaw = np.deg2rad(15)
            for sign in (-1, 1):
                heels.append(np.min(shoe[:,2] - sign * shoe[:,0] * np.tan(yaw)))
        assert len(feet)==2 and np.ptp(np.asarray(feet)[:,1])<.0002, feet
        ground=next(n for n in prefab.nodes if prefab.name(n)=="bipod_ground")
        marker=prefab.world(ground)
        marker[:3,3]=np.mean(feet,axis=0)
        # Use the same surface height and sampling grid as the native mount detector.
        with (DB / "globals.json").open(encoding="utf-8-sig") as settings_file:
            detection = json.load(settings_file)["config"]["MountingSettings"]["PointDetectionSettings"]
        marker[1,3] = min(foot[1] for foot in feet) + detection["PointHorizontalMountOffset"]
        # Put the entire foot inside the table, even for an edge sample.
        # The virtual pivot moves towards the player to advance the visible feet.
        marker[2,3] = min(heels) - detection["SecondCheckVerticalGridSize"]
        set_matrix(prefab,ground,marker)

    new_audio=[]
    old_audio=[]
    audio_count=0
    if key=="lower":
        audio_index=external(prefab,AUDIO_CAB)
    for obj in prefab.objects:
        kind=obj.type.name
        if kind=="MeshRenderer":
            data=obj.read_typetree()
            if ptrid(data["m_GameObject"]) in binding:
                data["m_Materials"]=binding[ptrid(data["m_GameObject"])]
                obj.save_typetree(data)
        elif kind=="BoxCollider" and key in {"upper","handguard","tube","bipod"}:
            data=obj.read_typetree()
            go=ptrid(data["m_GameObject"])
            if go in binding:
                node=prefab.by_go[go]
                part=local_mesh_name(prefab,node)
                box=meshes[part].read_typetree()["m_LocalAABB"]
                data["m_Center"]=box["m_Center"]
                data["m_Size"]={axis:2*value for axis,value in box["m_Extent"].items()}
                obj.save_typetree(data)
        elif kind=="MonoBehaviour":
            try: data=obj.read_typetree()
            except (AttributeError,ValueError,TypeError): continue
            if "Icon" in data and "pivotPosition" in data and key!="lower":
                data["pivotPosition"]=dict(zip("xyz",map(float,center)))
                current_scale=data["Icon"].get("scale")
                if isinstance(current_scale,(float,int)) and current_scale>1:
                    data["Icon"]["scale"]=1.0
                obj.save_typetree(data)
            if key=="lower" and {"Body","BodySilenced","Tail"} <= data.keys():
                for field,pid in (("Body",BODY),("BodySilenced",SILENCED)):
                    old_audio.append(data[field])
                    new=pointer(audio_index,pid)
                    data[field]=new
                    new_audio.append(new)
                obj.save_typetree(data)
                audio_count+=1
        elif kind in {"AudioClip","Texture2D","Mesh"}:
            data=obj.read_typetree()
            stream=data.get("m_StreamData",data.get("m_Resource",{}))
            field="m_Source" if kind=="AudioClip" else "path"
            if prefab.cab in stream.get(field,""):
                stream[field]=stream[field].replace(prefab.cab,new_cab)
                obj.save_typetree(data)

    if key=="lower": assert audio_count==1,audio_count
    dependencies=write_prefab(prefab,destination,new_cab,[*refs,*added,*new_audio],
                              mesh_cab,new_audio,old_audio)
    assert binding,key
    if key=="lower":
        target=OUT/destination
        bind_bundle(target,target,ROOT/"Build/ReceiverVisual/receiver-behaviour-template.bundle")
    check=UnityPy.load(str(OUT/destination))
    mesh_file_id=0 if key in ("front","tube") else file_id
    count=sum(1 for obj in check.objects if obj.type.name=="MeshFilter" and obj.read_typetree()["m_Mesh"]["m_FileID"]==mesh_file_id)
    assert count==len(binding),(key,count,len(binding))
    print(destination,count,"mesh bindings",np.round(center,4))
    return dependencies


def write_prefab(prefab,destination,new_cab,refs,mesh_cab=None,new_audio=(),old_audio=()):
    header=prefab.header.read_typetree()
    header["m_Name"]=header["m_AssetBundleName"]=destination
    if mesh_cab is not None:
        header["m_Dependencies"].append(mesh_cab.lower())
    if new_audio:
        header["m_Dependencies"].append(AUDIO_CAB.lower())
    remap=dict(zip([tuple(x.values()) for x in old_audio],new_audio))
    orig=header["m_PreloadTable"]
    table=[]
    stem=Path(prefab.path).stem.lower()
    entries=[]
    for path,entry in header["m_Container"]:
        start=entry["preloadIndex"]
        section=[remap.get(tuple(ref.values()),ref) for ref in orig[start:start+entry["preloadSize"]]]
        for ref in refs:
            if ref not in section: section.append(ref)
        entry["preloadIndex"]=len(table)
        entry["preloadSize"]=len(section)
        table.extend(section)
        if Path(path).suffix==".prefab":
            path=path.lower().replace(stem,Path(destination).stem)
        entries.append((path,entry))
    header["m_Container"]=entries
    header["m_PreloadTable"]=table
    prefab.header.save_typetree(header)
    prefab.bundle.files={n.replace(prefab.cab,new_cab):f for n,f in prefab.bundle.files.items()}
    (OUT/destination).write_bytes(prefab.bundle.save(packer="lz4"))
    dependencies=list(CATALOG[prefab.path]["Dependencies"])
    if mesh_cab is not None: dependencies.append(PAYLOAD)
    if new_audio: dependencies.append(AUDIO)
    return {"key":destination,"dependencyKeys":list(dict.fromkeys(dependencies))}


def integral_front_mesh(prefab, meshes):
    # Older payloads contain two subsets of the same source mesh, in the same frame.
    tree = meshes["front"].read_typetree()
    if "front_post" in meshes:
        post = meshes["front_post"].read_typetree()
        data = tree["m_VertexData"]
        assert data["m_Channels"] == post["m_VertexData"]["m_Channels"]
        assert len(tree["m_SubMeshes"]) == len(post["m_SubMeshes"]) == 1
        offset = data["m_VertexCount"]
        assert tree["m_IndexFormat"] == post["m_IndexFormat"] == 1
        indices = np.frombuffer(bytes(post["m_IndexBuffer"]), dtype="<u4") + offset
        tree["m_IndexBuffer"] = bytes(tree["m_IndexBuffer"]) + indices.tobytes()
        data["m_DataSize"] = bytes(data["m_DataSize"]) + bytes(post["m_VertexData"]["m_DataSize"])
        data["m_VertexCount"] += post["m_VertexData"]["m_VertexCount"]
        points = np.frombuffer(data["m_DataSize"], dtype="<f4").reshape(data["m_VertexCount"], -1)[:,:3]
        low, high = points.min(axis=0), points.max(axis=0)
        bounds = {"m_Center":dict(zip("xyz", map(float, (high + low) / 2))),
                  "m_Extent":dict(zip("xyz", map(float, (high - low) / 2)))}
        tree["m_LocalAABB"] = bounds
        tree["m_SubMeshes"][0].update(indexCount=len(tree["m_IndexBuffer"]) // 4,
                                      vertexCount=len(points), localAABB=bounds)
    assert tree["m_SubMeshes"][0]["indexCount"] == 5750 * 3
    tree["m_Name"] = "hawks_c7_lsw_integral_front"
    donor = next(o for o in prefab.objects if o.type.name == "Mesh" and o.peek_name().endswith("_LOD0"))
    mesh = add_asset(prefab.file, donor, tree["m_Name"])
    mesh.save_typetree(tree)
    return mesh


if __name__=="__main__":
    import sys
    assert (OUT/PAYLOAD).is_file()
    manifest=[{"key":PAYLOAD,"dependencyKeys":["shaders","cubemaps"]},{"key":AUDIO,"dependencyKeys":[BLEND]}]
    mesh_file=UnityPy.load(str(OUT/PAYLOAD))
    manifest.extend(build_part(name,mesh_file)
                    for name in (sys.argv[1:] or PARTS))
    if len(sys.argv)==1:
        (STAGE/"bundles.json").write_text(json.dumps({"manifest":manifest},indent=2)+"\n")
