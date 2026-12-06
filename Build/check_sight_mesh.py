import bpy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from audit_mesh import components, describe
import sys
from pathlib import Path
from collections import Counter

for key, ids in (("rear_sight",(0,1,2,3,4,5)), ("c7_lsw_barrel",(0,10,23,26))):
    obj=bpy.data.objects[key]
    groups=components(obj)
    for index in ids:
        verts={tuple(round(float(x),6) for x in obj.matrix_world @ obj.data.vertices[v].co)
               for tri in groups[index] for v in tri.vertices}
        print(key,index,describe(obj,groups[index])["bounds"])
        for dim in range(3):
            hist=Counter(round(v[dim],4) for v in verts)
            print(dim,hist.most_common(6))
        name=key+"-"+str(index)
        ((Path(__file__).resolve().parents[1] / "Work")/(name+".tsv")).write_text("\n".join("\t".join(map(str,v)) for v in sorted(verts)))
