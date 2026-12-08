"""Stage the final C7 gunfire mix supplied by viniHNS."""

import hashlib
import shutil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AUDIO = "hawks_c7_lsw_audio.bundle"
AUDIO_CAB = "CAB-" + hashlib.md5(AUDIO.encode()).hexdigest()
BLEND = "assets/content/audio/blendoptions/assets.bundle"
BODY = -4991714306265065032
SILENCED = -5927244022825591038
FPS = 44100
RPM = 667
BEATS = 16
TICKS = np.rint(np.arange(BEATS + 1) * FPS * 60 / RPM).astype(int)


def pointer(file_id, path_id):
    return {"m_FileID": file_id, "m_PathID": path_id}


def build_audio():
    source = Path(__file__).with_name("Audio") / AUDIO
    output = ROOT / "Staging" / "bundles"
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output / AUDIO)


if __name__ == "__main__":
    build_audio()
