"""Private, serial coverage checks. Validation only unless --live is explicit."""

import argparse
import csv
import io
import json
import multiprocessing as mp
import os
import re
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path

REPORTS = Path(__file__).resolve().parent / "reports"
COUNTS = (
    "views",
    "analysed",
    "address_candidates",
    "proposals",
    "views_with_proposals",
    "businesses",
    "complete_contacts",
)
TIMES = (
    "first_image",
    "first_detection",
    "imagery",
    "addresses",
    "detection",
    "businesses",
)
STAGES = ("imagery", "addresses", "detection", "businesses")


def read_cases(path):
    """Validate all rows before starting any searches. Do not retain aliases."""
    with Path(path).open("rb") as f:
        raw = f.read(65537)
    if len(raw) > 65536:
        raise ValueError("Input exceeds 64 KiB.")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    names = [s.strip().lower() for s in next(rows, [])]
    if sorted(names) not in (["lat", "lng"], ["case_id", "lat", "lng"]):
        raise ValueError("Expected lat,lng and optional case_id columns.")
    cases, aliases = [], set()
    for row in rows:
        if not row:
            continue
        if len(cases) == 5:
            raise ValueError("Supply at most five rows.")
        if len(row) != len(names):
            raise ValueError(f"Wrong column count on line {rows.line_num}.")
        fields = dict(zip(names, map(str.strip, row)))
        alias = fields.get("case_id", "")
        if alias:
            if (
                not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", alias)
                or alias.casefold() in aliases
            ):
                raise ValueError(f"Invalid or repeated alias on line {rows.line_num}.")
            aliases.add(alias.casefold())
        values = [fields["lat"], fields["lng"]]
        if not all(
            re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", v) for v in values
        ):
            raise ValueError(f"Expected decimal coordinates on line {rows.line_num}.")
        lat, lng = map(float, values)
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError(f"Coordinate out of range on line {rows.line_num}.")
        cases.append((lat, lng))
    if not cases:
        raise ValueError("No case rows.")
    return cases


def _count(value):
    return value if type(value) is int and value >= 0 else 0


def _metrics(state, places):
    """Explicit allowlist. No free-text fields or provider data cross the pipe."""
    counts = state.get("counts", {})
    stages = state.get("stages", {})
    times = state.get("times", {})
    totals = {
        "views": _count(counts.get("frames")),
        "analysed": _count(counts.get("analysed")),
        "address_candidates": _count(counts.get("addresses")),
        "proposals": _count(counts.get("automatic")),
        "views_with_proposals": sum(
            bool(f.get("detections")) for f in state.get("frames", [])
        ),
        "businesses": _count(counts.get("businesses")) if places else 0,
        "complete_contacts": sum(
            r.get("complete") is True for r in state.get("businesses", [])
        )
        if places
        else 0,
    }
    timings = {
        k: round(times[k], 3)
        for k in TIMES
        if (places or k != "businesses")
        and type(times.get(k)) in (float, int)
        and 0 <= times[k] < 86400
    }
    flags = []
    if (getattr(state.get("addresses"), "partial", False)
            or stages.get("addresses") == "partial" or state.get("addresses_partial") is True):
        flags.append("addresses_partial")
    if places and (getattr(state.get("businesses"), "partial", False)
                   or stages.get("businesses") == "partial" or state.get("businesses_partial") is True):
        flags.append("businesses_partial")
    if not state.get("detector", {}).get("ready"):
        flags.append("model_unavailable")
    for stage in STAGES:
        if (stage != "businesses" or places) and stages.get(stage) == "failed":
            flags.append(stage + "_failed")
    if any(
        msg
        in (
            "KartaView was unavailable for this search.",
            "Wikimedia Commons was unavailable for this search.",
        )
        for msg in state.get("messages", [])
    ):
        flags.append("imagery_provider_unavailable")
    if not state["running"]:
        if not totals["views"]:
            flags.append("no_views")
        if totals["analysed"] < totals["views"]:
            flags.append("incomplete_analysis")
        if not totals["address_candidates"]:
            flags.append("no_addresses")
        if places and not totals["businesses"]:
            flags.append("no_businesses")
    return {"counts": totals, "timings_s": timings, "flags": flags}


def _worker(conn, settings, factory):
    # Keep third-party diagnostics and native model output out of batch logs.
    with open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
    try:
        if factory is None:
            from engine import Engine

            factory = Engine
        engine = factory(**settings)
        while (point := conn.recv()) is not None:
            baseline = set(threading.enumerate())
            case = engine.start("live", *point)
            try:
                while True:
                    snapshot = case.snapshot()
                    done = not snapshot["running"]
                    metrics = _metrics(snapshot, settings["contacts"])
                    del snapshot
                    conn.send((False, metrics))
                    if done:
                        break
                    time.sleep(0.2)
            finally:
                case.cancel.set()
                del case
            # A provider may return while its download pool is winding down.
            # No subsequent case starts until those threads exit. The parent
            # still enforces the deadline, including during provider cleanup.
            for thread in set(threading.enumerate()) - baseline:
                thread.join()
            conn.send((True, metrics))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        conn.close()


class SerialRunner:
    """Reuse one model process. A deadline retires it before the next case."""

    def __init__(self, settings, factory=None):
        self.settings = settings
        self.factory = factory
        self.proc = self.conn = None

    def _start(self):
        ctx = mp.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(
            target=_worker, args=(child, self.settings, self.factory)
        )
        try:
            self.proc.start()
        finally:
            child.close()

    def close(self, graceful=True):
        if self.proc is None:
            return
        if self.proc.pid is not None:
            if graceful:
                try:
                    self.conn.send(None)
                except OSError:
                    pass
                self.proc.join(1)
            if self.proc.is_alive():
                self.proc.terminate()
                self.proc.join(1)
            if self.proc.is_alive():
                self.proc.kill()
                self.proc.join(2)
            if self.proc.is_alive():
                raise RuntimeError("Worker did not stop.")
        self.conn.close()
        self.proc.close()
        self.proc = self.conn = None

    def run(self, point, timeout):
        start = time.monotonic()
        result = {"counts": dict.fromkeys(COUNTS, 0), "timings_s": {}, "flags": []}
        error = "timeout"
        try:
            if self.proc is None:
                self._start()
            self.conn.send(point)
            while (remaining := start + timeout - time.monotonic()) > 0:
                if not self.conn.poll(remaining):
                    break
                done, result = self.conn.recv()
                if done:
                    error = None
                    break
        except (EOFError, OSError):
            error = "worker_failed"
        if error:
            result["flags"].append(error)
            self.close(graceful=False)
        result["partial"] = bool(result["flags"])
        result["has_views"] = result["counts"]["views"] > 0
        result["has_address_candidates"] = result["counts"]["address_candidates"] > 0
        result["has_proposals"] = result["counts"]["proposals"] > 0
        result["elapsed_s"] = round(time.monotonic() - start, 3)
        return result


def _summary(rows, opts):
    counts = {key: sum(row["counts"][key] for row in rows) for key in COUNTS}
    return {
        "cases": len(rows),
        "missing_from_five": 5 - len(rows),
        "partial_cases": sum(r["partial"] for r in rows),
        "timeouts": sum("timeout" in r["flags"] for r in rows),
        "cases_with_views": sum(r["has_views"] for r in rows),
        "cases_with_addresses": sum(r["has_address_candidates"] for r in rows),
        "cases_with_proposals": sum(r["has_proposals"] for r in rows),
        "counts": counts,
        "total_elapsed_s": round(sum(r["elapsed_s"] for r in rows), 3),
        "median_elapsed_s": round(statistics.median(r["elapsed_s"] for r in rows), 3),
        "model": opts.model,
        "places_requested": opts.places,
        "kartaview_limit": opts.views,
        "timeout_s": opts.timeout,
    }


def _write(path, data):
    with open(
        path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)
    ) as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


def _live(cases, opts, factory):
    folder = REPORTS / ("batch-" + uuid.uuid4().hex[:12])
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    print("Local totals in reports/" + folder.name, flush=True)
    runner = SerialRunner(
        {"model": opts.model, "views": opts.views, "contacts": opts.places}, factory
    )
    rows = []
    try:
        for index, point in enumerate(cases, 1):
            name = f"case-{index:02d}"
            print(f"{name} running", flush=True)
            row = runner.run(point, opts.timeout)
            row["case_id"] = name
            rows.append(row)
            _write(folder / (name + ".json"), row)
            label = (
                "PARTIAL " + ",".join(row["flags"]) if row["partial"] else "complete"
            )
            print(
                f"{name} {label} {row['elapsed_s']}s {json.dumps(row['counts'])}",
                flush=True,
            )
    finally:
        runner.close()
    summary = _summary(rows, opts)
    _write(folder / "summary.json", summary)
    print(json.dumps(summary))
    return 1 if summary["partial_cases"] else 0


def main(argv=None, *, factory=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "csv", help="Private UTF-8 file with lat,lng and optional case_id"
    )
    parser.add_argument(
        "--live", action="store_true", help="Send coordinates to public providers"
    )
    parser.add_argument(
        "--places", action="store_true", help="Enable potentially billable contacts"
    )
    parser.add_argument(
        "--views", type=int, default=10, choices=range(2, 17), help="KartaView limit"
    )
    parser.add_argument(
        "--timeout", type=int, default=120, help="Seconds per case, 1 to 600"
    )
    parser.add_argument(
        "--model", choices=("owl", "detail", "yolo", "crosscheck"), default="owl"
    )
    args = parser.parse_args(argv)
    if args.places and not args.live:
        parser.error("--places also requires --live.")
    if not 1 <= args.timeout <= 600:
        parser.error("--timeout must be from 1 to 600 seconds.")
    try:
        cases = read_cases(args.csv)
    except (OSError, UnicodeError, csv.Error):
        parser.error("Unable to read a valid UTF-8 CSV.")
    except ValueError as exc:
        parser.error(str(exc))
    if not args.live:
        print(f"Validated {len(cases)}/5 rows. No searches or reports.")
        return 0
    try:
        return _live(cases, args, factory)
    except KeyboardInterrupt:
        print(
            "Batch interrupted. Previously completed rows remain local.",
            file=sys.stderr,
        )
        return 130
    except (OSError, RuntimeError):
        print(
            "Batch stopped. Check worker availability and the reports directory.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
