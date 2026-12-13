"""Local open-vocabulary camera proposals. See DETECTOR.md for provenance and limits."""

import hashlib
import io
import math
import threading
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = "YOLOE-26s · CCTV prompts"
MODEL_DIR = Path(__file__).resolve().parent / "models"
SOURCE = ("https://huggingface.co/harvestsu/yoloe-26s-seg-onnx/tree/"
          "efe5617127456d9f6879fc3d76141533178922f7")
WEIGHTS = "4336f6ead3f6bacabd2111f40d19cb6ae99e7d17e0fb21823a347be9ff28fcac"
CAMERAS = (
    "security camera", "surveillance camera", "cctv camera", "dome camera",
    "bullet camera", "doorbell camera", "wall mounted security camera",
    "outdoor security camera",
)
DISTRACTORS = (
    "mailbox", "outdoor lamp", "light fixture", "wall light", "street light",
    "floodlight", "traffic light", "lantern",
)
EDGE = 640
THRESHOLD = 0.30
_init_lock = threading.Lock()
_slots = threading.BoundedSemaphore(2)
_runtime = None


def _weights():
    data = (MODEL_DIR / "yoloe-26s-seg-embin.onnx").read_bytes()
    if hashlib.sha256(data).hexdigest() != WEIGHTS:
        raise ValueError("Unexpected detector checksum")
    return data


def _prompts(path=None):
    # Vectors are computed locally by detector_setup.py. Allow for CPU rounding
    # differences while checking type, unit norms, vocabulary and prompt order.
    path = path or MODEL_DIR / "camera-prompts.npy"
    if path.stat().st_size > 34000:
        raise ValueError("Unexpected prompt file size")
    data = path.read_bytes()
    if not data.startswith(b"\x93NUMPY"):
        raise ValueError("Expected prompt vectors in NumPy format")
    pe = np.load(io.BytesIO(data), allow_pickle=False)
    first = [-.00428, -.02516, .01332, -.00469, -.02970, .01514, .01082, -.01174,
             .04875, .07412, .08301, .10639, .06527, .09955, .03570, .09628]
    if (pe.dtype != np.float32 or pe.shape != (1, len(CAMERAS) + len(DISTRACTORS), 512)
            or not np.allclose(np.linalg.norm(pe, axis=2), 1, atol=1e-4)
            or not np.allclose(pe[0, :, 0], first, atol=1e-4)):
        raise ValueError("Incorrect prompt vectors")
    return pe


def _load():
    global _runtime
    with _init_lock:
        if _runtime is None:
            import onnxruntime as ort

            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            embedding = _prompts()
            session = ort.InferenceSession(
                _weights(), options,
                providers=["CPUExecutionProvider"],
            )
            _runtime = session, embedding
        return _runtime


def status():
    info = {"ready": False, "model": MODEL, "license": "AGPL-3.0", "source": SOURCE,
            "device": "CPU", "threshold": THRESHOLD}
    try:
        _load()
    except (FileNotFoundError, ValueError):
        info["error"] = "Model files missing or invalid. Run python3 detector_setup.py."
    except Exception as exc:
        info["error"] = str(exc)
    else:
        info["ready"] = True
    return info


def _offsets(extent, side):
    span = max(0, extent - side)
    steps = math.ceil(span / (0.84 * side))
    return [round(i * span / max(1, steps)) for i in range(steps + 1)]


def _tiles(width, height):
    """One overview and overlapping original-image crops. Bound latency on large inputs."""
    yield 0, 0, max(width, height)
    side = max(EDGE, math.ceil(max(width, height) / 3.5))
    if side >= max(width, height):
        return
    for y in _offsets(height, side):
        for x in _offsets(width, side):
            yield x, y, side


def _predict(image, x, y, side):
    session, embedding = _load()
    tile = image.crop((x, y, min(x + side, image.width), min(y + side, image.height)))
    scale = EDGE / side
    if side != EDGE:
        tile = tile.resize((max(1, round(tile.width * scale)),
                            max(1, round(tile.height * scale))), Image.Resampling.BILINEAR)
    array = np.full((1, 3, EDGE, EDGE), 114, np.float32)
    array[0, :, :tile.height, :tile.width] = np.asarray(tile).transpose(2, 0, 1)
    array *= 1.0 / 255
    rows = session.run(["output0"], {"images": array, "class_embeddings": embedding})[0]
    # The ONNX export emits xyxy, score, prompt index and 32 unused mask coefficients.
    rows = rows[0, :, :6]
    rows = rows[np.isfinite(rows).all(axis=1) & (rows[:, 4] >= 0.05)]
    rows[:, :4] = rows[:, :4] / scale + (x, y, x, y)
    rows[:, [0, 2]] = rows[:, [0, 2]].clip(0, image.width)
    rows[:, [1, 3]] = rows[:, [1, 3]].clip(0, image.height)
    return rows.tolist()


def _overlap(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return w * h / max(1, area_a + area_b - w * h)


def _select(rows):
    camera_rows = [r for r in rows if r[5] < len(CAMERAS)]
    candidates = [r for r in camera_rows if r[4] >= THRESHOLD]
    distractors = [r for r in rows if r[5] >= len(CAMERAS)]
    accepted = []
    for row in sorted(candidates, key=lambda r: -r[4]):
        x1, y1, x2, y2, score, prompt = row
        short, long = sorted((x2 - x1, y2 - y1))
        if short < 8 or long > 3.5 * short:
            continue
        # A doorbell prompt alone regularly fires on mailboxes and wall lanterns.
        # A second prompt is a consistency check, not independent confirmation.
        if score < 0.60 and not any(
            r[5] != prompt and r[4] >= 0.20 and _overlap(row, r) > 0.35
            for r in camera_rows
        ):
            continue
        if any(r[4] >= 0.8 * score and _overlap(row, r) > 0.35 for r in distractors):
            continue
        if any(_overlap(row, a["box"]) > 0.35 for a in accepted):
            continue
        accepted.append({"box": [round(p) for p in row[:4]], "score": round(score, 5),
                         "label": "Security camera candidate", "model": MODEL})
    return accepted


def detect(image: Image.Image) -> list[dict]:
    """Return review-only proposals in input image pixels. An empty list proves no absence."""
    if image.width < 1 or image.height < 1:
        raise ValueError("Expected a non-empty image")
    with _slots:
        if image.mode != "RGB":
            image = image.convert("RGB")
        rows = []
        for tile in _tiles(*image.size):
            rows.extend(_predict(image, *tile))
        return _select(rows)
