"""Install the pinned detector and compute the 16 fixed prompt vectors once."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import onnxruntime as ort
import requests

from detector import CAMERAS, DISTRACTORS, MODEL_DIR, SOURCE, WEIGHTS, _prompts, status

ENCODER_SHA = "f6ae696fb76323e21e629399c347767ba9bf97005546fd607c71c6fe9b014db1"

# CLIP BPE IDs from openai/clip-vit-base-patch32 for this fixed vocabulary.
# 49406 and 49407 delimit a prompt. Remaining slots contain padding zeros.
TOKENS = {
    "security camera": (2741, 3934),
    "surveillance camera": (15578, 3934),
    "cctv camera": (23097, 3934),
    "dome camera": (9827, 3934),
    "bullet camera": (12465, 3934),
    "doorbell camera": (7188, 3718, 3934),
    "wall mounted security camera": (2569, 17897, 2741, 3934),
    "outdoor security camera": (6368, 2741, 3934),
    "mailbox": (31482,),
    "outdoor lamp": (6368, 10725),
    "light fixture": (1395, 17317),
    "wall light": (2569, 1395),
    "street light": (2012, 1395),
    "floodlight": (23793, 1395),
    "traffic light": (3399, 1395),
    "lantern": (17185,),
}


def _fetch(path, sha, size):
    if (path.is_file() and path.stat().st_size == size
            and hashlib.sha256(path.read_bytes()).hexdigest() == sha):
        return
    print(f"Downloading {path.name} ({size / 1e6:.1f} MB)")
    digest = hashlib.sha256()
    url = SOURCE.replace("/tree/", "/resolve/") + "/embin/" + path.name
    with TemporaryDirectory(dir=path.parent) as tmp:
        part = Path(tmp) / path.name
        with requests.get(url, stream=True, timeout=(15, 90)) as res, part.open("wb") as stream:
            res.raise_for_status()
            for block in res.iter_content(1 << 20):
                if stream.tell() + len(block) > size:
                    raise ValueError("Model download exceeded expected size")
                stream.write(block)
                digest.update(block)
        if part.stat().st_size != size or digest.hexdigest() != sha:
            raise ValueError(f"Incorrect size or SHA-256 for {path.name}")
        part.replace(path)


def _encode(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
    vectors = []
    for name in CAMERAS + DISTRACTORS:
        ids = [49406, *TOKENS[name], 49407]
        tokens = np.zeros((1, 77), dtype=np.int32)
        tokens[0, :len(ids)] = ids
        vectors.append(session.run(["class_pe"], {"tokens": tokens})[0])
    return np.stack(vectors, axis=1)


def install():
    MODEL_DIR.mkdir(exist_ok=True)
    _fetch(MODEL_DIR / "yoloe-26s-seg-embin.onnx", WEIGHTS, 42_586_589)
    try:
        _prompts()
    except (FileNotFoundError, ValueError, EOFError):
        with TemporaryDirectory(dir=MODEL_DIR) as tmp:
            encoder = Path(tmp) / "text_encoder_pe.onnx"
            _fetch(encoder, ENCODER_SHA, 260_440_358)
            target = MODEL_DIR / "camera-prompts.npy"
            output = Path(tmp) / target.name
            np.save(output, _encode(encoder), allow_pickle=False)
            _prompts(output)
            output.replace(target)
    result = status()
    if not result["ready"]:
        raise RuntimeError(result["error"])
    print(f"{result['model']} is ready on {result['device']}.")


if __name__ == "__main__":
    install()
