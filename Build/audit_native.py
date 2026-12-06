import json
from pathlib import Path
import UnityPy

GAME = Path("E:/SPT 4.1.6")
ASSETS = GAME / "EscapeFromTarkov_Data/StreamingAssets/Windows"
DB = GAME / "SPT_Runtime/SPT_Data/database"
items = json.loads((DB / "templates/items.json").read_text(encoding="utf-8-sig"))
lang = json.loads((DB / "locales/global/en.json").read_text(encoding="utf-8-sig"))
for tid, row in items.items():
    name = lang.get(tid + " Name", "")
    if any(k in name.lower() for k in ("a2 stock", "a2 buffer", "m16", "300m", "kac folding", "20 inch", "tactical carry", "m4a1 carry", "rail clamp", "bipod", "ar-15 carry", "rifle length")):
        print(tid, name, row["_props"].get("Prefab", {}).get("path"))
for path in ["assets/content/audio/weapons/m4a1.bundle", "assets/content/audio/banks/m4a1.bundle"]:
    print(path)
    for o in UnityPy.load(str(ASSETS / path)).objects:
        if o.type.name == "AudioClip":
            t=o.read_typetree()
            print(o.path_id, t["m_Name"], t["m_Length"])
        if o.type.name=="MonoBehaviour":
            try: t=o.read_typetree()
            except Exception: continue
            if "Environments" in t: print("bank", o.path_id,t["m_Name"],t["_clipLiength"], [[tuple(p.values()) for p in x["Clips"]] for env in t["Environments"] for x in env["Clips"]])
