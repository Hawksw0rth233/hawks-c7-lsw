"""Attach the receiver's bolt visual binding to the four native M4 rig variants."""

import argparse
import copy
import hashlib
from pathlib import Path

import UnityPy

from native_prefabs import ptrid


def pointer(path_id):
    return {"m_FileID": 0, "m_PathID": path_id}


def asset_id(name):
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "little", signed=True)


def copy_object(file, original, type_id, path_id, fields):
    assert path_id not in file.objects
    obj = copy.copy(original)
    obj.assets_file = file
    obj.path_id = path_id
    obj.type_id = type_id
    obj.serialized_type = file.types[type_id]
    obj.save_typetree(fields)
    file.objects[path_id] = obj
    return pointer(path_id)


def bind_bundle(source, output, template):
    environment = UnityPy.load(source.read_bytes())
    header = next(o for o in environment.objects if o.type.name == "AssetBundle")
    file = header.assets_file
    seed = UnityPy.load(template.read_bytes())
    script, = (o for o in seed.objects if o.type.name == "MonoScript" and o.peek_name() == "ReceiverBolt")
    behaviour, = (o for o in seed.objects if o.type.name == "MonoBehaviour")
    script_path_id = asset_id("Hawks.ArReceiverVisual.ReceiverBolt")
    assert script_path_id not in file.objects, "Receiver bindings already installed in this bundle"
    script_type_id = len(file.types)
    file.types.append(copy.copy(script.serialized_type))
    script_pointer = copy_object(file, script, script_type_id, script_path_id, script.read_typetree())
    script_info = copy.copy(behaviour.assets_file.script_types[0])
    script_info.local_identifier_in_file = script_path_id
    type_info = copy.copy(behaviour.serialized_type)
    type_info.script_type_index = len(file.script_types)
    file.script_types.append(script_info)
    behaviour_type_id = len(file.types)
    file.types.append(type_info)

    transforms = {o.path_id: o.read_typetree() for o in environment.objects if o.type.name == "Transform"}
    names = {o.path_id: o.peek_name() for o in environment.objects if o.type.name == "GameObject"}
    added = [script_pointer]
    for socket_id, socket in transforms.items():
        game_object = ptrid(socket["m_GameObject"])
        if names[game_object] != "mod_reciever":
            continue
        weapon = transforms[ptrid(socket["m_Father"])]
        bolts = [transforms[ptrid(child)] for child in weapon["m_Children"]
                 if names[ptrid(transforms[ptrid(child)]["m_GameObject"])] == "weapon_bolt"]
        assert len(bolts) == 1 and not socket["m_Children"], (source.name, socket_id)
        visuals = [child for child in bolts[0]["m_Children"]
                   if "_bolt_LOD" in names[ptrid(transforms[ptrid(child)]["m_GameObject"])]]
        assert visuals, (source.name, socket_id)
        fields = behaviour.read_typetree()
        fields.update(m_GameObject=pointer(game_object), m_Script=script_pointer, boltVisuals=visuals)
        component = copy_object(file, behaviour, behaviour_type_id,
                                asset_id(f"ReceiverBolt/{socket_id}"), fields)
        go = file.objects[game_object]
        tree = go.read_typetree()
        tree["m_Component"].append({"component": component})
        go.save_typetree(tree)
        added.append(component)
    assert len(added) == 5, (source.name, len(added) - 1)
    data = header.read_typetree()
    preload = data["m_PreloadTable"]
    ranges = {}
    for _, entry in data["m_Container"]:
        start = entry["preloadIndex"]
        length = entry["preloadSize"]
        if (start, length) not in ranges:
            ranges[start, length] = len(preload)
            preload.extend([*preload[start:start + length], *added])
        entry["preloadIndex"] = ranges[start, length]
        entry["preloadSize"] = length + len(added)
    header.save_typetree(data)
    output.write_bytes(next(iter(environment.files.values())).save(packer="lz4"))
    print(source.name, "bound animated bolt visuals to four upper receiver sockets")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("template", type=Path)
    options = parser.parse_args()
    bind_bundle(options.source, options.output, options.template)
