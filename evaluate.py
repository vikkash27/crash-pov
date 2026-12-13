"""Reproducible, local-only evaluation of one fixed detector at IoU >= 0.50."""
import argparse
import hashlib
import importlib
import json
import time
from pathlib import Path

from PIL import Image, ImageOps

MODELS = {"owl": "owl_detector", "yolo": "detector", "detail": "detail_detector", "crosscheck": "corroborate"}


def overlap(a, b):
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = sum((box[2] - box[0]) * (box[3] - box[1]) for box in [a, b])
    return inter / (area - inter) if area > inter else 0


def match(proposals, truth):
    available = set(range(len(truth)))
    scores = []
    for d in sorted(proposals, key=lambda x: -x['score']):
        best, index = max(((overlap(d['box'], truth[i]), i) for i in available), default=(0, None))
        if best >= 0.5:
            available.remove(index)
            scores.append(round(best, 3))
    return scores


def evaluate(folder, model):
    photos = Path(__file__).parent / folder
    detector = importlib.import_module(MODELS[model])
    status = detector.status()
    if not status["ready"]:
        raise SystemExit("Download the selected model first. See README.")
    print(f"{folder} | {status['model']} | minimum IoU 0.50")
    results = {}
    start = time.monotonic()
    for row in (photos / 'SHA256SUMS').read_text().splitlines():
        digest, name = row.split(None, 1)
        filename = photos / name.strip().lstrip('*')
        if hashlib.sha256(filename.read_bytes()).hexdigest() != digest:
            raise RuntimeError("File checksum mismatch")
        if filename.suffix.lower() != '.jpg':
            continue
        if filename.name in results:
            raise ValueError("Duplicate photo")
        with Image.open(filename) as image:
            photo = ImageOps.exif_transpose(image).convert('RGB')
            photo.info.clear()
            results[filename.name] = detector.detect(photo)
    elapsed = time.monotonic() - start
    truth = json.loads((photos / 'manifest.json').read_text())
    if len(truth) != len(results) or {r['file'] for r in truth} != set(results):
        raise ValueError("Manifest mismatch")
    tp = fp = fn = negatives = false_frames = 0
    for row in truth:
        hits = results[row['file']]
        ious = match(hits, row['boxes'])
        if not row['boxes']:
            negatives += 1
            false_frames += bool(hits)
        tp += len(ious)
        fp += len(hits)-len(ious)
        fn += len(row['boxes'])-len(ious)
        print(row['file'], 'annotated', len(row['boxes']), 'proposed', len(hits), 'matched IoUs', ious)
    return dict(model=model, dataset=folder, frames=len(results), true_positive=tp, false_positive=fp,
                missed=fn,negative_frames=negatives,triggered_negatives=false_frames, elapsed_seconds=round(elapsed, 2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--set', choices=('samples','holdout','challenge'), default='holdout')
    parser.add_argument('--model', choices=list(MODELS), default='owl')
    args = parser.parse_args()
    print(json.dumps(evaluate(args.set,args.model)))
