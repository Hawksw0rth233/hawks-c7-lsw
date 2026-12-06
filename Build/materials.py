import copy
import hashlib
from pathlib import Path

import UnityPy
from PIL import Image
from UnityPy.enums import TextureFormat

GAME = Path("E:/SPT 4.1.6/EscapeFromTarkov_Data/StreamingAssets/Windows")
MOE = "assets/content/items/mods/pistol grips/pistolgrip_ar15_magpul_moe_mesh"
POLYMER = (
    "c7_lsw_handguard_polymer",
    "c7_lsw_handle_polymer",
    "c7_lsw_foregrip_polymer",
)
# Diffuse luminance, diffuse highlight alpha, and specular-map luminance.
# Use medians from the C7 parts' occupied UVs to retain each finish.
COATINGS = {
    "c7_lsw_receiver": (29, 41, 97),
    "c7_lsw_furniture": (42, 42, 99),
    "c7_lsw_handguard": (42, 42, 99),
    "kac_300m_sight": (35, 42, 101),
    **{key: (28, 18, 40) for key in POLYMER},
}
MATERIALS = tuple(COATINGS)


def write_flat(texture, color):
    texture.set_image(Image.new("RGBA", (4, 4), color),
                      target_format=TextureFormat.RGBA32, mipmap_count=1)
    # UnityPy stops the automatic mip chain at block dimensions.
    # RGBA32 has no block minimum, so append the 2x2 and 1x1 texels.
    assert texture.image_data == bytes(color) * 16
    texture.image_data += bytes(color) * (4 + 1)
    texture.m_MipCount = 3
    texture.m_CompleteImageSize = len(texture.image_data)
    texture.save()


def apply_m4_materials(source, target):
    grip = UnityPy.load(str(GAME / MOE))
    donor, = (o for o in grip.objects if o.type.name == "Material"
              and o.peek_name() == "pistolgrip_ar15_magpul_moe_LOD0")
    native = donor.read_typetree()
    pack = UnityPy.load(str(source))
    header, = (o for o in pack.objects if o.type.name == "AssetBundle")
    header_data = header.read_typetree()
    serialized = header.assets_file
    external_indexes = {}
    shader_index = native["m_Shader"]["m_FileID"]
    cube_index = dict(native["m_SavedProperties"]["m_TexEnvs"])["_Cube"]["m_Texture"]["m_FileID"]
    for index in (shader_index, cube_index):
        external = copy.copy(donor.assets_file.externals[index - 1])
        serialized.externals.append(external)
        external_indexes[index] = len(serialized.externals)
        header_data["m_Dependencies"].append(external.path.rsplit("/", 1)[-1].lower())

    preloads = {}
    for obj in list(pack.objects):
        if obj.type.name != "Material" or obj.peek_name() not in MATERIALS:
            continue
        material = obj.read_typetree()
        key = material["m_Name"]
        own = dict(material["m_SavedProperties"]["m_TexEnvs"])
        spec_source = serialized.objects[own["_MainTex"]["m_Texture"]["m_PathID"]]
        if key in POLYMER:
            variant = copy.copy(spec_source)
            variant.path_id = int.from_bytes(
                hashlib.sha256((key + "_diffuse").encode()).digest()[:8], "little", signed=True
            )
            assert variant.path_id not in serialized.objects
            serialized.objects[variant.path_id] = variant
            own["_MainTex"]["m_Texture"] = {"m_FileID": 0, "m_PathID": variant.path_id}
            spec_source = variant
        spec = copy.copy(spec_source)
        spec.path_id = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "little", signed=True)
        assert spec.path_id not in serialized.objects
        texture = spec.read()
        texture.m_Name = key + "_SpecMap"
        texture.m_ColorSpace = 1
        diffuse = spec_source.read()
        if key in POLYMER:
            diffuse.m_Name = key + "_BaseColor"
        # Use the same lossless treatment as the original stock coating, while
        # keeping the native shader setup and the original normal map.
        color, alpha, gloss = COATINGS[key]
        write_flat(diffuse, (color, color, color, alpha))
        write_flat(texture, (gloss, gloss, gloss, 255))
        serialized.objects[spec.path_id] = spec

        native_props = copy.deepcopy(native["m_SavedProperties"])
        floats = {"_Specularness": 0.82, "_Glossness": 1.35}
        if key in POLYMER:
            floats.update(_Specularness=0.32, _Glossness=1.0, _NormalIntensity=0.35)
        native_props["m_Floats"] = [
            (name, floats.get(name, value))
            for name, value in native_props["m_Floats"]
        ]
        colors = dict(native_props["m_Colors"])
        colors["_Color"].update(r=1.0, g=1.0, b=1.0)
        reflection = 0.12 if key in POLYMER else 0.24
        colors["_ReflectColor"].update(r=reflection, g=reflection, b=reflection, a=0.5)
        texture_properties = dict(native_props["m_TexEnvs"])
        texture_properties["_MainTex"] = own["_MainTex"]
        texture_properties["_BumpMap"] = own["_BumpMap"]
        texture_properties["_SpecMap"]["m_Texture"] = {"m_FileID": 0, "m_PathID": spec.path_id}
        texture_properties["_Cube"]["m_Texture"]["m_FileID"] = external_indexes[cube_index]
        native_props["m_TexEnvs"] = list(texture_properties.items())
        material["m_SavedProperties"] = native_props
        material["m_Shader"] = {"m_FileID": external_indexes[shader_index], "m_PathID": native["m_Shader"]["m_PathID"]}
        material["m_ValidKeywords"] = native["m_ValidKeywords"]
        material["m_InvalidKeywords"] = native["m_InvalidKeywords"]
        obj.save_typetree(material)
        preloads[obj.path_id] = [material["m_Shader"], texture_properties["_Cube"]["m_Texture"],
                                 texture_properties["_SpecMap"]["m_Texture"],
                                 texture_properties["_MainTex"]["m_Texture"]]

    assert len(preloads) == len(MATERIALS)
    old_table = header_data["m_PreloadTable"]
    new_table = []
    for _, entry in header_data["m_Container"]:
        start = entry["preloadIndex"]
        refs = old_table[start:start + entry["preloadSize"]]
        extras = [extra for ref in refs if ref["m_FileID"] == 0
                  for extra in preloads.get(ref["m_PathID"], [])]
        entry["preloadIndex"] = len(new_table)
        for extra in extras:
            if extra not in refs:
                refs.append(extra)
        entry["preloadSize"] = len(refs)
        new_table.extend(refs)
    header_data["m_PreloadTable"] = new_table
    header.save_typetree(header_data)
    target.write_bytes(next(iter(pack.files.values())).save(packer="lz4"))

    check = UnityPy.load(str(target))
    for obj in check.objects:
        if obj.type.name == "Material" and obj.peek_name() in MATERIALS:
            data = obj.read_typetree()
            refs = dict(data["m_SavedProperties"]["m_TexEnvs"])
            color, alpha, gloss = COATINGS[obj.peek_name()]
            for slot, rgba in (("_MainTex", (color, color, color, alpha)),
                               ("_SpecMap", (gloss, gloss, gloss, 255))):
                image = obj.assets_file.objects[refs[slot]["m_Texture"]["m_PathID"]].read()
                assert image.image.size == (4, 4) and image.m_MipCount == 3
                assert image.image_data == bytes(rgba) * (16 + 4 + 1)
            assert data["m_Shader"]["m_PathID"] == native["m_Shader"]["m_PathID"]
            print(obj.peek_name(), "native AR material with C7 albedo, normal and gloss")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    apply_m4_materials(args.source, args.target)
