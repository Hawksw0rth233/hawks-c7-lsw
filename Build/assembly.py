from native_prefabs import *
from math import pi

# Source rest pose. Coordinates are Blender-space mount points.
SCALE=.11655
ORIGIN=np.array([-.2464479, 3.641, .010])
def source(point):
    x,y,z=(np.asarray(point)-ORIGIN)*SCALE
    return np.array([-x,y,z])

def rotate_x(angle):
    result=np.eye(4)
    result[:3,:3]=Rotation.from_rotvec([angle,0,0]).as_matrix()
    return result

ATTACH=rotate_x(pi/2)
def shift(p):
    result=np.eye(4)
    result[:3,3]=p
    return result

SOCKETS={
    "barrel":(-.2464479, -.03, -.00222),
    "handguard":(-.2464479,-.064,0), "front":(-.2464479,-2.805,-.050),
    "clamp":(-.2464479,-2.676,0), "bipod":(-.2464479,-4.146,-.067),
    "handle":(-.2464479,-1.3627,.3142), "foregrip":(-.2464479,-1.352,-.290),
    "rear":(-.2464479,1.253,.211), "tube":(-.2464479,1.682,0),
    "grip":(-.2464479,1.23,-.42777), "charge":(-.2464479,1.655,.169),
    "magazine":(-.2464479,.187,-.077), "muzzle":(-.2464479,-4.26597,-.00222),
}
tube=Prefab("stock")
tube_slot=next(n for n in tube.nodes if tube.name(n)=="mod_stock")
STOCK_MOUNT = tube.world(tube_slot) @ ATTACH
FRAMES={key:shift(source(p)) @ ATTACH for key,p in SOCKETS.items() }
def native_slot(prefab, name, weapon_root=False):
    node = next(n for n in prefab.nodes if prefab.name(n) == name)
    return prefab.world(node, weapon_node(prefab, node) if weapon_root else 0) @ ATTACH


def set_native_ar_frames():
    lower, upper = Prefab("lower"), Prefab("upper")
    for key, name in (("upper", "mod_reciever"), ("charge", "mod_charge"),
                      ("magazine", "mod_magazine_new")):
        FRAMES[key] = native_slot(lower, name, weapon_root=True)
    for key, name in (("barrel", "mod_barrel"), ("handguard", "mod_handguard")):
        FRAMES[key] = FRAMES["upper"] @ native_slot(upper, name)


C7_RECEIVER_REAR = source((-.2464479, 1.72676, 0))[1]
TYPE7_LOCATING_TAB = .077698
A2_BUFFER_SHOULDER = -.00008
C7_BUFFER_SHOULDER = -.00543
C7_BUFFER_ADVANCE = A2_BUFFER_SHOULDER - C7_BUFFER_SHOULDER

# Seat the lower's shared socket on its rear mounting plane, as on the M4.
FRAMES["tube_socket"] = FRAMES["tube"].copy()
FRAMES["tube_socket"][1,3] = C7_RECEIVER_REAR
FRAMES["stock"]=FRAMES["tube"] @ STOCK_MOUNT
FRAMES["stock"][1,3]=C7_RECEIVER_REAR+TYPE7_LOCATING_TAB-.0005
FRAMES["lower"]=np.eye(4)
FRAMES["front_post"] = FRAMES["front"]
FRAMES["clamp_mount"] = FRAMES["front"] @ native_slot(Prefab("m4_front"), "mod_align_front")
CLAMP_GEOMETRY = np.linalg.inv(FRAMES["clamp_mount"]) @ FRAMES["clamp"]
# Match the native bottom rail mounting orientation for the hand rig.
FRAMES["foregrip"] = FRAMES["foregrip"] @ np.diag([-1., -1., 1., 1.])
FRONT_POST=np.array([-.2464479,-3.06796,.55758])
REAR_APERTURE=np.array([-.2464479,1.33115,.554796])

# Fit the open pose from the soles while retaining the source hinge positions.
# Entries give the procedural splay, axis sweep, and animated opening angle.
BIPOD_DEPLOYMENT = {
    "left": (-37.1243, 7.5659, -82.7158),
    "right": (31.9469, 1.3408, -86.3757),
}

PARENTS={
    "lower":{"mod_reciever":"upper","mod_stock":"tube_socket","mod_magazine":"magazine","mod_magazine_new":"magazine","mod_pistol_grip":"grip","mod_charge":"charge"},
    "upper":{"mod_barrel":"barrel","mod_handguard":"handguard","mod_sight_rear":"rear"},
    "barrel":{"mod_muzzle":"muzzle","mod_gas_block":"front","mod_bipod":"bipod"},
    "front":{"mod_mount":"clamp_mount"},
    "handguard":{"mod_foregrip":"foregrip","mod_mount":"handle"},
    "tube":{"mod_stock":"stock"},
}

def set_matrix(prefab,node,transform):
    obj,t = prefab.nodes[node]
    basis=transform[:3,:3]
    scale=np.linalg.norm(basis,axis=0)
    t["m_LocalPosition"]=dict(zip("xyz",map(float,transform[:3,3])))
    t["m_LocalRotation"]=dict(zip("xyzw",map(float,Rotation.from_matrix(basis/scale).as_quat())))
    t["m_LocalScale"]=dict(zip("xyz",map(float,scale)))
    obj.save_typetree(t)

def weapon_node(prefab,node):
    while node and prefab.name(node)!="weapon":
        node=prefab.parent(node)
    return node

def local_mesh_name(prefab,node):
    name=prefab.name(node)
    if prefab.key=="lower":
        return {"weapon_colt_m4a1_556x45":"lower","weapon_colt_m4a1_556x45_bolt":"bolt",
                "trigger":"trigger","selector":"selector","release":"release","bolt_catch":"bolt_catch"}.get(name.split("_LOD")[0])
    if prefab.key=="rear":
        return "rear_base" if "_base_" in name else ("rear_up" if "_unfolded_" in name else "rear_down")
    if prefab.key=="bipod":
        return "bipod_left" if "_left_" in name else ("bipod_right" if "_right_" in name else "bipod")
    return prefab.key

def move_legs(prefab):
    hinges = {
        "left": ((-.2464479+.055,-4.019275,-.361826), -27.5574),
        "right": ((-.2464479-.055,-4.019275,-.479928), 33.2382),
    }
    for side, (point, original_splay) in hinges.items():
        node=next(n for n in prefab.nodes if prefab.name(n)==f"mod_bipod_{side}_procedural")
        m=prefab.world(node)
        m[:3,3]=(np.linalg.inv(FRAMES["bipod"]) @ np.r_[source(point),1])[:3]
        m[:3,:3]=Rotation.from_euler("z",original_splay,degrees=True).as_matrix()
        set_matrix(prefab,node,m)
        # The exported leg meshes use this folded pose at both detail levels.
        closed = {mesh_node: prefab.world(mesh_node) for _, _, mesh_node in prefab.filters.values()
                  if prefab.under(mesh_node, node)}
        splay, sweep, _ = BIPOD_DEPLOYMENT[side]
        m[:3,:3] = Rotation.from_euler("ZY",[splay,sweep],degrees=True).as_matrix()
        set_matrix(prefab,node,m)
        for mesh_node, folded in closed.items():
            parent = prefab.world(prefab.parent(mesh_node))
            set_matrix(prefab,mesh_node,np.linalg.inv(parent) @ folded)

def write_export_frames():
    specs={}
    for key in ("lower","upper","barrel","handguard","tube","front","rear","bipod","clamp","handle","foregrip"):
        p=Prefab(key)
        if key=="bipod":
            move_legs(p)
        for _,_,node in p.filters.values():
            part=local_mesh_name(p,node)
            if part is None: continue
            # The donor has one extra low-detail rear-base mesh with a different
            # frame. The bundle writer gives every LOD the same local frame.
            if part not in specs or "_LOD0" in p.name(node):
                native=p.world(node,weapon_node(p,node)) if key=="lower" else FRAMES[key] @ p.world(node)
                specs[part]=np.linalg.inv(native).tolist()
    (ROOT/"Work/mesh_frames.json").write_text(json.dumps(specs,indent=2))
    assert len(specs)==20,len(specs)

set_native_ar_frames()

if __name__ == "__main__":
    write_export_frames()
