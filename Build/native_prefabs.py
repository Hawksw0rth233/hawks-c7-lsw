import json
from pathlib import Path

import numpy as np
import UnityPy
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[1]
GAME=Path("E:/SPT 4.1.6")
BASE=GAME/"EscapeFromTarkov_Data/StreamingAssets/Windows"
DB=GAME/"SPT_Runtime/SPT_Data/database"
ITEMS=json.loads((DB/"templates/items.json").read_text(encoding="utf-8-sig"))
DONORS={
    "lower":"5447a9cd4bdc2dbd208b4567", "upper":"55d355e64bdc2d962f8b4569",
    "barrel":"5d440b9fa4b93601354d480c", "handguard":"5b2cfa535acfc432ff4db7a0",
    "stock":"5a33ca0fc4a282000d72292f", "tube":"5a33ca0fc4a282000d72292f", "front":"5ae30e795acfc408fb139a0b",
    "front_post":"5ae30e795acfc408fb139a0b", "m4_front":"5ae30e795acfc408fb139a0b",
    "rear":"5dfa3d7ac41b2312ea33362a", "bipod":"66012d9a3dff5074ed002e33",
    "clamp":"676175bb48fa5c377e06fc36", "handle":"5c7fc87d2e221644f31c0298",
    "foregrip":"5c1bc7432e221602b412949d", "muzzle":"544a38634bdc2d58388b4568",
    "grip":"55d4b9964bdc2d1d4e8b456e", "charge":"55d44fd14bdc2d962f8b456e",
    "magazine":"6761765f1f08ed5e8800b7a6",
}

def ptrfid(p): return p["m_FileID"]
def ptrid(p): return p["m_PathID"]
def xyz(val): return [val[key] for key in "xyz"]

def matrix(t):
    m=np.eye(4)
    m[:3,:3]=Rotation.from_quat([t["m_LocalRotation"][k] for k in "xyzw"]).as_matrix() @ np.diag(xyz(t["m_LocalScale"]))
    m[:3,3]=xyz(t["m_LocalPosition"])
    return m

class Prefab:
    def __init__(self, key):
        self.key=key
        self.path=ITEMS[DONORS[key]]["_props"]["Prefab"]["path"]
        self.env=UnityPy.load(str(BASE/self.path))
        self.bundle=next(iter(self.env.files.values()))
        self.objects=list(self.env.objects)
        self.header=next(o for o in self.objects if o.type.name=="AssetBundle")
        self.file=self.header.assets_file
        self.cab=next(n for n,obj in self.bundle.files.items() if obj is self.file)
        self.names={o.path_id:o.peek_name() for o in self.objects if o.type.name=="GameObject"}
        self.nodes={o.path_id:(o,o.read_typetree()) for o in self.objects if o.type.name=="Transform"}
        self.by_go={ptrid(v[1]["m_GameObject"]):k for k,v in self.nodes.items()}
        self.filters={}
        for o in self.objects:
            if o.type.name=="MeshFilter":
                t=o.read_typetree()
                self.filters[o.path_id] = (o,t,self.by_go[ptrid(t["m_GameObject"])])
        self.root_targets=[(n,ptrid(r["asset"])) for n,r in self.header.read_typetree()["m_Container"]]
    def name(self,node): return self.names[ptrid(self.nodes[node][1]["m_GameObject"])]
    def parent(self,node): return ptrid(self.nodes[node][1]["m_Father"])
    def world(self,node, stop_at=0):
        if node==stop_at: return np.eye(4)
        return self.world(self.parent(node),stop_at) @ matrix(self.nodes[node][1])
    def children(self,node): return [ptrid(ref) for ref in self.nodes[node][1]["m_Children"]]
    def under(self,node,ancestor): return node == ancestor or (node != 0 and self.under(self.parent(node),ancestor))
    def show(self):
        print(self.key, self.path, "SLOTS", [s["_name"] for s in ITEMS[DONORS[self.key]]["_props"].get("Slots",[])])
        print("CONTAINERS", [(name,self.names.get(go,go)) for name,go in self.root_targets])
        for node in self.nodes:
            name=self.name(node)
            if self.parent(node)==0 or name.startswith(("mod_", "patron_", "muzzleflash", "bipod")) or name in {"weapon","fireport","shellport","weapon_root","aim","charge","bolt","muzzle"} or node in {e[2] for e in self.filters.values()}:
                print(node,self.name(self.parent(node)) if self.parent(node) else "/",name, "p", np.round(self.world(node)[:3,3],4), "local", np.round(xyz(self.nodes[node][1]["m_LocalPosition"]),4), "r", np.round([self.nodes[node][1]["m_LocalRotation"][k] for k in "xyzw"],3))
        for o in self.objects:
            if o.type.name != "MonoBehaviour": continue
            try: t=o.read_typetree()
            except Exception: continue
            extra=[k for k in t if not k.startswith("m_")]
            if extra:
                go=self.names.get(ptrid(t["m_GameObject"]))
                print("SCRIPT", go, t["m_Name"], extra[:45])
                if "Body" in t and "Tail" in t:
                    print({k:t[k] for k in extra if k in {"Body","Tail","BodySilenced","TailSilenced","Doublet","SingleShot","SingleShotSilenced","Balance"}})
                if "pivotPosition" in t or "Shift" in t:
                    print({k:t[k] for k in extra if k in {"pivotPosition","Icon","Shift","Rotation","Scale"}})
        print()

if __name__=="__main__":
    import sys
    for key in sys.argv[1:] or DONORS:
        try: Prefab(key).show()
        except Exception as exc: print(key, repr(exc))
