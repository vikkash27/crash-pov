"""Plan the public YOLOE holdout check. Only --live can create a Daytona sandbox."""

import argparse
import json
import math
import os
from pathlib import Path
import sys
from time import monotonic

REVISION = "cc67f167ab47fad1823c127f8b80f6b57f9c45c3"
BASE_URL = f"https://raw.githubusercontent.com/vikkash27/crash-pov/{REVISION}/"
FILES = (
    "detector.py",
    "detector_setup.py",
    "evaluate.py",
    "requirements.txt",
    "holdout/README.md",
    "holdout/SHA256SUMS",
    "holdout/manifest.json",
    "holdout/view-01.jpg",
    "holdout/view-02.jpg",
    "holdout/view-03.jpg",
    "holdout/view-04.jpg",
)
# SHA-256 of the concatenated binary SHA-256 digests, in FILES order at REVISION.
DIGEST = "0b5eb9f62787c45f1795f9d306a345fbfd8f9ce74d7d501436bb5b1da08f27c3"
LIFETIME = 240
EXECUTION = 180
SHAPE = {"cpu": 1, "cpu_max": 1, "memory": 3, "memory_max": 3, "disk": 10, "disk_max": 10}

# Executed only inside a disposable sandbox. No checkout or local environment is copied.
SCRIPT = """
import hashlib, json, os, pathlib, subprocess, sys, tempfile, urllib.request
base, names, expected = sys.argv[1:]
os.chdir(tempfile.mkdtemp())
digest = hashlib.sha256()
for name in json.loads(names):
    with urllib.request.urlopen(base + name, timeout=12) as response:
        data = response.read(1024 * 1024)
    digest.update(hashlib.sha256(data).digest())
    path = pathlib.Path(name)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
if digest.hexdigest() != expected:
    sys.exit("Public file digest mismatch")
subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", "deps",
                "--only-binary=:all:", "--retries", "1", "--timeout", "15",
                "-r", "requirements.txt", "onnxruntime==1.26.0"], check=True, timeout=75)
sys.path[:0] = [os.getcwd(), os.path.abspath("deps")]
import detector_setup
detector_setup.install()
from evaluate import evaluate
print(json.dumps(evaluate("holdout", "yolo")))
"""


def _metrics(response):
    if response.exit_code != 0:
        raise ValueError("Remote check failed")
    result = json.loads(response.stdout.strip().splitlines()[-1])
    fields = ("frames", "true_positive", "false_positive", "missed")
    counts = {name: result[name] for name in fields}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise ValueError("Invalid count")
    if (
        result["model"] != "yolo"
        or result["dataset"] != "holdout"
        or counts["frames"] != 4
        or counts["true_positive"] + counts["missed"] != 5
    ):
        raise ValueError("Unexpected evaluation")
    elapsed = result["elapsed_seconds"]
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or not 0 <= elapsed <= EXECUTION:
        raise ValueError("Invalid evaluation duration")
    return {**counts, "inference_seconds": elapsed}


def _client_args():
    """Read only the requested credential. Never place credentials in the guest."""
    key = os.environ.get("DAYTONA_API_KEY", "").strip()
    if not key:
        try:
            for line in Path(__file__).with_name(".env.local").read_text().splitlines():
                field, _, value = line.partition("=")
                if field.strip() == "DAYTONA_API_KEY":
                    key = value.strip().strip("\"'")
                    break
        except FileNotFoundError:
            pass
    if not key:
        raise ValueError("Set DAYTONA_API_KEY privately")
    return {"api_key": key}


def _live():
    from daytona import Daytona, DaytonaConfig
    from daytona.v2 import Resources

    started = monotonic()
    with Daytona(DaytonaConfig(**_client_args())) as client:
        sandbox = client.v2.create(
            persistent=False,
            resources=Resources(**SHAPE),
            wait_seconds=45,
            create_timeout_seconds=45,
            lifecycle_policy={"timeout_seconds": LIFETIME, "on_timeout": "delete"},
        )
        try:
            if sandbox.state != "started":
                raise RuntimeError("Sandbox unavailable")
            response = sandbox.exec(
                argv=["python3", "-I", "-c", SCRIPT, BASE_URL, json.dumps(FILES), DIGEST],
                execution_timeout=EXECUTION,
                timeout=EXECUTION + 10,
            )
            metrics = _metrics(response)
        finally:
            sandbox.delete(timeout=25)
    return {**metrics, "wall_seconds": round(monotonic() - started, 2), "deleted": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--live", action="store_true", help="Create one potentially billable sandbox")
    args = parser.parse_args(argv)
    info = {
        "mode": "live" if args.live else "dry-run",
        "revision": REVISION,
        "dataset": "holdout",
        "model": "yolo",
    }
    if not args.live:
        info.update(
            files=FILES,
            lifetime_seconds=LIFETIME,
            execution_seconds=EXECUTION,
            resources=SHAPE,
            sandboxes_created=0,
        )
    else:
        try:
            info.update(_live())
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - redact all SDK failures at CLI boundary
            # Provider errors and command output can contain signed URLs or credentials.
            print(
                f"Daytona check incomplete ({type(exc).__name__}). "
                "Check SDK setup and verify sandbox removal in Daytona.",
                file=sys.stderr,
            )
            return 1
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
