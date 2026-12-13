"""Local camera proposals for human review. Run python3 owl_detector.py --download once.

Google OWLv2 base patch16 ensemble, quantised ONNX by onnx-community.
The export and its tokenizer are licensed under Apache 2.0:
https://www.apache.org/licenses/LICENSE-2.0
https://huggingface.co/google/owlv2-base-patch16-ensemble
The model file is used unmodified. No model code, plugins or pickle files are loaded.
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
import os

import numpy as np
from PIL import Image

_MODEL = "OWLv2 Base Patch16 Ensemble · ONNX uint8"
_REV = "7516a13d8548c538079085d51907b8921e490dc8"
_REPO = "https://huggingface.co/onnx-community/owlv2-base-patch16-ensemble-ONNX"
_URL = f"{_REPO}/resolve/{_REV}/onnx/model_quantized.onnx"
_DIGEST = "88efc8080e992f8a600c069f2cf5a33b5012dff048c1fe1991e94cdb4e3127c5"
_SIZE = 163173645
_FILE = Path(__file__).resolve().parent / "models" / "owl" / "model_quantized.onnx"
_INIT_LOCK = Lock()
_INFERENCE_LOCK = Lock()
_SIDE = 960
_THRESHOLD = .37

# CLIP token IDs (excluding BOS/EOS), generated once from vocab.json and
# merges.txt at _REV. The fixed vocabulary avoids a tokenizer at runtime.
_QUERIES = {
    "a security camera": (320, 2741, 3934),
    "a surveillance camera": (320, 15578, 3934),
    "a cctv camera": (320, 23097, 3934),
    "a dome security camera": (320, 9827, 2741, 3934),
    "a doorbell camera": (320, 7188, 3718, 3934),
    "a bullet security camera": (320, 12465, 2741, 3934),
    "a small outdoor security camera mounted on a wall": (320, 2442, 6368, 2741, 3934, 17897, 525, 320, 2569),
}
_DISTRACTORS = {
    "a light fixture": (320, 1395, 17317),
    "a street light": (320, 2012, 1395),
    "a wall lamp": (320, 2569, 10725),
    "a speaker": (320, 4914),
    "an air conditioner": (550, 1922, 31239),
}


@lru_cache(maxsize=1)
def _verified(path, inode, mtime, ctime):
    digest = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            digest.update(chunk)
    return digest.hexdigest() == _DIGEST


def _valid():
    try:
        s = _FILE.stat()
        return s.st_size == _SIZE and _verified(_FILE, s.st_ino, s.st_mtime_ns, s.st_ctime_ns)
    except OSError:
        return False


def download():
    """Explicit installation only. An interrupted download cannot replace the model."""
    import requests

    if _valid():
        return
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    digest = sha256()
    with NamedTemporaryFile(dir=_FILE.parent, suffix=".part", delete=False) as f:
        tmp = Path(f.name)
    try:
        with requests.get(_URL, stream=True, timeout=(10, 60)) as r, tmp.open("wb") as dst:
            r.raise_for_status()
            for chunk in r.iter_content(1024**2):
                if dst.tell() + len(chunk) > _SIZE:
                    raise ValueError("OWLv2 download exceeded expected size")
                digest.update(chunk)
                dst.write(chunk)
        if tmp.stat().st_size != _SIZE or digest.hexdigest() != _DIGEST:
            raise ValueError("Wrong OWLv2 model size or SHA-256. Retry the download.")
        tmp.replace(_FILE)
    finally:
        tmp.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = min(8, os.cpu_count() or 2)
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.enable_mem_pattern = False
    options.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(_FILE), options, providers=["CPUExecutionProvider"])


def status():
    """Verify the installed artifact and that this CPU can load the graph."""
    info = dict(ready=False, model=_MODEL, device="CPU", license="Apache-2.0",
                source=f"{_REPO}/tree/{_REV}", threshold=_THRESHOLD)
    if not _valid():
        info["error"] = "Model missing or failed verification. Run python3 owl_detector.py --download."
        return info
    try:
        with _INIT_LOCK:
            _session()
        info["ready"] = True
    except Exception as exc:
        info["error"] = f"Unable to start OWLv2 on CPU ({type(exc).__name__}). Check onnxruntime."
    return info


def _pixels(image):
    # OWLv2 uses a square, with gray padding on the bottom and right.
    scale = _SIDE / max(image.size)
    w, h = (max(1, round(dim * scale)) for dim in image.size)
    if image.mode != "RGB":
        image = image.convert("RGB")
    resized = image.resize((w, h), Image.Resampling.BILINEAR)
    arr = np.full((_SIDE, _SIDE, 3), .5, dtype=np.float32)
    arr[:h, :w] = np.asarray(resized, np.float32) / 255
    arr -= [.48145466, .4578275, .40821073]
    arr /= [.26862954, .26130258, .27577711]
    return np.ascontiguousarray(arr.transpose(2, 0, 1)[None])


def _overlap(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    areas = [(x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in (a, b)]
    return w * h / (sum(areas) - w * h) > .3 or w * h > .4 * min(areas)


def _proposals(logits, boxes, size):
    # Sigmoid scores are ranking signals, not calibrated probabilities.
    scores = 1 / (1 + np.exp(-np.clip(logits, -50, 50)))
    camera = scores[:, :len(_QUERIES)]
    best = camera.max(axis=1)
    other = scores[:, len(_QUERIES):].max(axis=1)
    keep = (best >= _THRESHOLD) & (best > other) & ((camera >= .25).sum(axis=1) >= 2)
    keep &= np.isfinite(logits).all(axis=1) & np.isfinite(boxes).all(axis=1)
    hits = []
    for i in np.flatnonzero(keep)[np.argsort(-best[keep])]:
        cx, cy, w, h = boxes[i] * max(size)
        if not (0 <= cx < size[0] and 0 <= cy < size[1] and w > 0 and h > 0):
            continue
        box = [max(0, round(cx - w/2)), max(0, round(cy - h/2)),
               min(size[0], round(cx + w/2)), min(size[1], round(cy + h/2))]
        width, height = box[2] - box[0], box[3] - box[1]
        if min(width, height) < 8 or max(width, height) > 5 * min(width, height):
            continue
        if any(_overlap(box, old["box"]) for old in hits):
            continue
        hits.append(dict(box=box, score=round(float(best[i]), 5),
                         label="Security camera", model=_MODEL))
    return hits


def detect(image: Image.Image) -> list[dict]:
    """Return candidate boxes in this PIL image's own pixel coordinates."""
    if not _valid():
        raise RuntimeError("OWLv2 unavailable. Run python3 owl_detector.py --download.")
    ids = np.zeros((len(_QUERIES) + len(_DISTRACTORS), 16), dtype=np.int64)
    for i, words in enumerate([*_QUERIES.values(), *_DISTRACTORS.values()]):
        ids[i, :len(words)+2] = (49406, *words, 49407)
    # Serialize inference. The 3600-patch attention layers can peak around 2 GB.
    with _INIT_LOCK:
        session = _session()
    with _INFERENCE_LOCK:
        logits, boxes = session.run(
            ["logits", "pred_boxes"],
            {"input_ids": ids, "attention_mask": (ids != 0).astype(np.int64),
             "pixel_values": _pixels(image)},
        )
    return _proposals(logits[0], boxes[0], image.size)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Check the local OWLv2 detector.")
    parser.add_argument("--download", action="store_true", help="Install the pinned 163 MB ONNX model")
    if parser.parse_args().download:
        download()
    result = status()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ready"] else 1)
