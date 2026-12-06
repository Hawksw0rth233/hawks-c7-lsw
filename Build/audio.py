import hashlib
import io
import struct
import wave

import numpy as np
from UnityPy.streams import EndianBinaryReader

from native_prefabs import BASE, ROOT, UnityPy

FPS=44100
RPM=667
BEATS=16
CLIPS="assets/content/audio/weapons/m4a1.bundle"
BANKS="assets/content/audio/banks/m4a1.bundle"
BLEND="assets/content/audio/blendoptions/assets.bundle"
AUDIO="hawks_c7_lsw_audio.bundle"
BODY=-4991714306265065032
SILENCED=-5927244022825591038
AUDIO_CAB="CAB-"+hashlib.md5(AUDIO.encode()).hexdigest()
OUT=ROOT/"Staging/bundles"
TICKS=np.rint(np.arange(BEATS+1)*FPS*60/RPM).astype(int)

def pointer(file_id, path_id):
    return {"m_FileID":file_id,"m_PathID":path_id}

def read_pcm(clip):
    with wave.open(io.BytesIO(next(iter(clip.read().samples.values())))) as wav:
        assert wav.getframerate()==FPS and wav.getsampwidth()==2, clip.peek_name()
        samples=np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").reshape(-1,wav.getnchannels())
    if samples.shape[1]==1:
        samples=np.repeat(samples,2,axis=1)
    assert samples.shape[1]==2
    return samples

def make_loop(clip,crop=None):
    one_shot=read_pcm(clip)
    beat=int(max(np.diff(TICKS)))
    if crop:
        one_shot=one_shot[:round(len(one_shot)/BEATS)]
    one_shot=one_shot[:beat].copy()
    if len(one_shot)<beat:
        one_shot=np.pad(one_shot,((0,beat-len(one_shot)),(0,0)))
    end=min(beat,len(read_pcm(clip))//BEATS) if crop else beat
    one_shot[end-96:end]=np.rint(one_shot[end-96:end]*np.linspace(1,0,96)[:,None]).astype("<i2")
    return np.concatenate([one_shot[:end-start] for start,end in zip(TICKS[:-1],TICKS[1:])])

def build_audio():
    source=UnityPy.load(str(BASE/CLIPS))
    bank=UnityPy.load(str(BASE/BANKS))
    bundle=next(iter(bank.files.values()))
    objects={o.path_id:o for o in bank.objects}
    donor={o.path_id:o for o in source.objects if o.type.name=="AudioClip"}
    header=next(o for o in objects.values() if o.type.name=="AssetBundle")
    saved=header.assets_file
    spare=iter(o for o in objects.values() if o.type.name=="AudioClip")
    data=bytearray()
    waves={}
    nodes=[]
    kept={header.path_id}
    blend_ref=None
    for bank_id in (BODY,SILENCED):
        obj=objects[bank_id]
        tree=obj.read_typetree()
        kept.add(obj.path_id)
        clips={}
        for env_index,env in enumerate(tree["Environments"]):
            for distance_index, distance in enumerate(env["Clips"]):
                for index,ref in enumerate(distance["Clips"]):
                    donor_id=ref["m_PathID"]
                    if bank_id==BODY and env_index==1:
                        donor_id=613730890145106640
                    elif bank_id==BODY and distance_index==0:
                        donor_id=-2312123283946690117
                    if donor_id not in clips:
                        target=next(spare)
                        original=donor[donor_id]
                        named_single=donor_id in (-2312123283946690117,613730890145106640)
                        pcm=make_loop(original,not named_single)
                        name=f"c7_{original.peek_name()}_667"
                        raw=pcm.tobytes()
                        raw+=bytes((-len(raw)) % 32)
                        fsb=struct.pack("<4s6I32x",b"FSB5",1,1,8,0,len(raw),2)
                        fsb+=struct.pack("<Q",(len(pcm)<<34)|(1<<5)|(8<<1))+raw
                        spec=target.read_typetree()
                        spec.update(m_Name=name,m_Channels=2,m_Frequency=FPS,m_Length=len(pcm)/FPS,m_SubsoundIndex=0)
                        spec["m_Resource"]={"m_Source":f"archive:/{AUDIO_CAB}/{AUDIO_CAB}.resource",
                                            "m_Offset":len(data),"m_Size":len(fsb)}
                        target.save_typetree(spec)
                        data.extend(fsb)
                        waves[name]=pcm
                        kept.add(target.path_id)
                        clips[donor_id]=pointer(0,target.path_id)
                    distance["Clips"][index]=clips[donor_id]
        tree["m_Name"]="c7_main" if bank_id==BODY else "c7_main_silenced"
        tree["_clipLiength"]=float(TICKS[-1])/FPS
        obj.save_typetree(tree)
        blend_ref=tree["BlendOptions"]
        if blend_ref["m_FileID"]==0:
            kept.add(blend_ref["m_PathID"])
        if tree["m_Script"]["m_FileID"]==0:
            kept.add(tree["m_Script"]["m_PathID"])
        nodes.append((tree["m_Name"],bank_id,[tree["m_Script"],blend_ref,*clips.values()]))
    spec=header.read_typetree()
    spec["m_Name"]=spec["m_AssetBundleName"]=AUDIO
    spec["m_PreloadTable"]=[]
    spec["m_Container"]=[]
    for name,bank_id,refs in nodes:
        ref=pointer(0,bank_id)
        spec["m_Container"].append((f"assets/c7/audio/{name}.asset",
            dict(preloadIndex=len(spec["m_PreloadTable"]),preloadSize=len(refs)+1,asset=ref)))
        spec["m_PreloadTable"].extend([ref,*refs])
    external_ids={p["m_FileID"] for p in spec["m_PreloadTable"] if p["m_FileID"]}
    spec["m_Dependencies"]=[saved.externals[i-1].path.rsplit("/",1)[-1].lower() for i in sorted(external_ids)]
    header.save_typetree(spec)
    for path in set(saved.objects)-kept:
        del saved.objects[path]
    reader=EndianBinaryReader(bytes(data))
    reader.flags=next(entry.flags for name,entry in bundle.files.items() if name.endswith(".resource"))
    bundle.files={AUDIO_CAB:saved,AUDIO_CAB+".resource":reader}
    (OUT/AUDIO).write_bytes(bundle.save(packer="lz4"))
    check=UnityPy.load(str(OUT/AUDIO))
    decoded={o.peek_name():read_pcm(o) for o in check.objects if o.type.name=="AudioClip"}
    assert set(decoded)==set(waves)
    assert all(np.array_equal(decoded[name],pcm) for name,pcm in waves.items())
    print("C7 audio:",len(decoded),"clips,",len(TICKS)-1,"reports per loop,",TICKS[-1],"frames,",np.unique(np.diff(TICKS)),"frame spacing")

if __name__=="__main__":
    build_audio()
