"""One local, in-memory case. All image coordinates refer to original pixels."""
from __future__ import annotations

import base64
import copy
import hashlib
import importlib
import io
import json
import logging
import math
import queue
import re
import threading
import time
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps, UnidentifiedImageError

import addresses
import businesses
import report
import westkite

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("sightline")
DETECTORS = {"owl": "owl_detector", "yolo": "detector", "detail": "detail_detector", "crosscheck": "corroborate"}
STAGES = ("imagery", "detection", "addresses", "businesses")
US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY AS GU MP PR VI".split())


def uid():
    return uuid.uuid4().hex[:16]


def coordinates(lat, lng):
    try:
        if any(isinstance(v, bool) for v in (lat, lng)):
            raise ValueError
        lat, lng = float(lat), float(lng)
        if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError
        return lat, lng
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Use decimal latitude and longitude, in that order.") from None


def clean_url(value):
    try:
        u = urlsplit(str(value))
        if u.hostname and u.scheme in ("http", "https") and not u.username and len(str(value)) <= 2048:
            return str(value)
    except ValueError:
        pass
    return ""


def text(value, maxlen=350):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:maxlen]


def box_pixels(values, w, h):
    try:
        if not isinstance(values, (list, tuple)) or len(values) != 4:
            raise ValueError
        x, y, r, b = (round(float(v)) for v in values)
        if not (0 <= x < r <= w and 0 <= y < b <= h and min(r-x, b-y) >= 3):
            raise ValueError
        return [x, y, r, b]
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Draw a box inside the photograph, at least three pixels wide and high.") from None


def postal(address):
    parts = [s.strip() for s in address.split(",") if s.strip()]
    if parts and parts[-1].upper() in ("US", "USA", "UNITED STATES"):
        parts.pop()
    if len(parts) < 3 or not re.match(r"^(?=\S*\d)[\w./-]+\s+.*[A-Za-z]", parts[0]):
        return False
    # Street, then a city of letters only, then a real state and a non-zero ZIP.
    match = re.fullmatch(r".+,\s*([^,]+),\s*([A-Za-z]{2}),?\s+(\d{5})(?:-\d{4})?", ", ".join(parts))
    if not match:
        return False
    city, state, zipcode = match.groups()
    return bool(state.upper() in US_STATES and zipcode != "00000" and city.strip().upper() not in US_STATES
                and re.fullmatch(r"[^\W\d_](?:[^\W\d_]|[ .'’-])+", city.strip()))


def jpeg(image):
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=95, subsampling=0)
    return buffer.getvalue()


def load_upload(body):
    url = clean_url(body.get("source_url"))
    credit, license_name = text(body.get("credit")), text(body.get("license"), 120)
    if not (url and credit and license_name):
        raise ValueError("Include the public source link, credit and licence.")
    when = text(body.get("date"), 10)
    if when:
        try:
            if date.fromisoformat(when) > date.today():
                raise ValueError
        except ValueError:
            raise ValueError("Use a past or current date in YYYY-MM-DD format.") from None
    data = body.get("image")
    if not isinstance(data, str) or not data.startswith(("data:image/jpeg;base64,", "data:image/png;base64,")):
        raise ValueError("Choose a public JPEG or PNG image.")
    try:
        raw = base64.b64decode(data.partition(",")[2], validate=True)
        if not raw or len(raw) > 10*1024**2:
            raise ValueError
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG")) as photo:
            if photo.width * photo.height > 25_000_000:
                raise ValueError
            image = ImageOps.exif_transpose(photo).convert("RGB")
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise ValueError("Use a readable photo of up to 10 MB and 25 megapixels.") from None
    return dict(image=image, id="upload-"+hashlib.sha256(raw).hexdigest()[:16],
                source="Public upload", source_url=url, credit=credit, license=license_name,
                date=when, description="Added by reviewer. Verify that this view is from the case area.")


def controls():
    for entry in json.loads((ROOT / "samples" / "manifest.json").read_text()):
        path = ROOT / "samples" / Path(entry["file"]).name
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
        version = entry["license"].split()[-1]
        license_url = "https://creativecommons.org/licenses/by-sa/" + version + "/"
        yield dict(image=image, id=path.stem, source="Wikimedia Commons", license_url=license_url,
                   **{k:entry.get(k) for k in ("source_url","credit","license","date","lat","lng","description")})


class Engine:
    """Ownership of the active case never crosses run IDs."""

    def __init__(self, model="owl", views=12, contacts=True, detector=None):
        self.lock = threading.RLock()
        self.active = None
        self.views = max(2, min(int(views), 16))
        self.contacts = contacts
        self.model = model
        self.detector = detector
        self.detect_lock = threading.Lock()
        self.info = {"ready":False, "model": "Manual review"}
        if model != "manual":
            try:
                if self.detector is None:
                    self.detector = importlib.import_module(DETECTORS[model])
                result = self.detector.status()
                self.info.update({k: result[k] for k in ("ready","model","threshold","license") if k in result})
            except Exception as exc:
                LOG.warning("Detector unavailable (%s).", type(exc).__name__)

    def start(self, mode, lat=None, lng=None):
        if mode not in ("sample","live"):
            raise ValueError("Choose a live search or a sample.")
        if mode == "live":
            lat, lng = coordinates(lat, lng)
        with self.lock:
            if self.active:
                self.active.cancel.set()
            self.active = run = Case(self, mode, lat, lng)
        run.begin()
        return run

    def current(self, run_id=None):
        with self.lock:
            if not self.active or (run_id is not None and self.active.id != run_id):
                raise ValueError("The search changed. Refresh this view before continuing.")
            return self.active


class Case:
    def __init__(self, engine, mode, lat, lng):
        self.id = uid()
        self.engine = engine
        self.mode, self.lat, self.lng = mode, lat, lng
        self.cancel = threading.Event()
        self.lock = threading.RLock()
        self.t0 = time.monotonic()
        self.elapsed = 0
        self.stages = {k:"pending" for k in STAGES}
        self.frames, self.images, self.thumbs = {}, {}, {}
        self.addr, self.biz, self.messages = [], [], []
        self.seen = set()
        self.property_checks = {}
        self.review_revisions = {}
        self.times = {}
        self.jobs = queue.Queue()
        self.upload_count = 0
        self.errors = 0
        self.providers = 1 if mode == "sample" else 2
        self.detector_running = False
        self.settled = False

    def message(self, s):
        with self.lock:
            if s not in self.messages:
                self.messages.append(s)

    def stage(self, k, state):
        with self.lock:
            self.stages[k] = state
            if state in ("done", "failed"):
                now = round(time.monotonic()-self.t0, 2)
                self.times.setdefault(k, now)
                # A later upload re-runs stages. Keep the time the initial search took.
                if not self.settled and all(v in ("done", "failed") for v in self.stages.values()):
                    self.settled, self.elapsed = True, now

    def begin(self):
        if not self.engine.info["ready"]:
            self.message("Model unavailable. Manual review is available. To enable automated proposals, follow the model setup in the README.")
        if self.mode == "sample":
            self.stage("addresses","done")
            self.stage("businesses","done")
            self.spawn(self._gather, "samples", controls)
        else:
            self.spawn(self._lookup, "addresses")
            self.spawn(self._lookup, "businesses")
            for source, limit in (("imagery", self.engine.views), ("commons_views", 4)):
                self.spawn(self._gather, source, lambda src=source,n=limit:
                           importlib.import_module(src).iter_views(self.lat, self.lng, limit=n))

    @staticmethod
    def spawn(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True).start()

    def _lookup(self, stage):
        self.stage(stage, "running")
        try:
            if stage == "addresses":
                self.addr = addresses.lookup(self.lat, self.lng)
                if getattr(self.addr, "partial", False):
                    self.message("Address coverage is partial. A public address source failed, so candidates may be missing.")
                elif not self.addr:
                    self.message("No address candidates returned. Manually check the street number and postal address.")
            elif self.engine.contacts:
                self.biz = businesses.lookup(self.lat, self.lng)
                if getattr(self.biz, "partial", False):
                    self.message("Business coverage is partial. A contact search failed, so nearby businesses may be missing.")
                elif not self.biz:
                    self.message("No nearby businesses returned for this search.")
            else:
                self.message("Contact lookup is disabled for this session.")
            self.stage(stage, "done")
        except Exception as exc:
            LOG.warning("%s lookup failed (%s)", stage, type(exc).__name__)
            self.message("Business lookup unavailable. Check Places credentials, API access and connection." if stage == "businesses" else "Address lookup unavailable. Check the address independently.")
            self.stage(stage,"failed")

    def _gather(self, provider, generator):
        self.stage("imagery","running")
        try:
            # A provider that fails before its first photo gets one more try: a stalled
            # connection is common and otherwise costs the case every photo from that source.
            for attempt in (0, 1):
                got = False
                try:
                    for item in generator():
                        got = True
                        if self.cancel.is_set():
                            return
                        self.add(item)
                    break
                except Exception as exc:
                    if not (got or attempt or self.cancel.is_set()):
                        continue
                    LOG.warning("%s unavailable (%s)", provider, type(exc).__name__)
                    name = {"imagery":"KartaView","commons_views":"Wikimedia Commons","samples":"Sample imagery"}[provider]
                    self.message(name+" was unavailable for this search.")
                    break
        finally:
            with self.lock:
                self.providers -= 1
                if not self.providers:
                    self.stage("imagery","done" if self.frames else "failed")
                    if not self.frames:
                        self.message("No usable views returned. This does not rule out cameras. Add a licensed public image to review.")
                    if not self.detector_running:
                        self.finish_detection()

    def finish_detection(self):
        self.stage("detection","done" if self.engine.info["ready"] and not self.errors else "failed")

    def add(self, item, uploaded=False):
        image = item["image"].convert("RGB")
        data = jpeg(image)
        thumb = image.copy()
        thumb.thumbnail((320,210), Image.Resampling.LANCZOS)
        small = jpeg(thumb)
        signature = hashlib.sha256(data).digest()
        with self.lock:
            if self.cancel.is_set():
                raise ValueError("Start from the current search.")
            if signature in self.seen:
                if uploaded:
                    raise ValueError("That view is already in this search.")
                return
            if uploaded:
                if self.mode != "live" or self.upload_count >= 6:
                    raise ValueError("Add up to six licensed images to a live search.")
                self.upload_count += 1
            self.seen.add(signature)
            fid = uid()
            base = f"/image/{self.id}/{fid}"
            frame = dict(id=fid, width=image.width, height=image.height, url=base+".jpg",
                         thumbnail=base+"-small.jpg", detections=[], analysed=False,
                         source_url=clean_url(item.get("source_url")), license_url=clean_url(item.get("license_url")),
                         **{k:text(item.get(k)) for k in ("date","credit","source","license","modification","description")},
                         **{k:item.get(k) for k in ("lat","lng","heading")})
            self.frames[fid] = frame
            self.images[fid], self.thumbs[fid] = data, small
            self.times.setdefault("first_image", round(time.monotonic()-self.t0,2))
            if uploaded and not self.providers:
                self.stage("imagery","done")
            if self.engine.info["ready"]:
                self.jobs.put((fid, image))
                if not self.detector_running:
                    self.detector_running = True
                    self.stage("detection","running")
                    self.spawn(self._detect)
            elif not self.providers:
                self.finish_detection()
        return fid

    def _detect(self):
        while not self.cancel.is_set():
            with self.lock:
                if self.jobs.empty():
                    self.detector_running = False
                    if not self.providers:
                        self.finish_detection()
                    return
                fid, image = self.jobs.get_nowait()
            try:
                with self.engine.detect_lock:
                    if self.cancel.is_set():
                        return
                    results = self.engine.detector.detect(image)
                records = []
                for d in results:
                    try:
                        box = box_pixels(list(d["box"]), image.width, image.height)
                        score = float(d["score"])
                        if not 0 <= score <= 1:
                            continue
                    except (KeyError, ValueError, TypeError):
                        continue
                    records.append(dict(id=uid(), box=box, score=round(score,4),
                                        label=text(d.get("label")) or "Camera candidate",
                                        model=text(d.get("model")) or self.engine.info["model"],
                                        status="pending", address="", proof=""))
                with self.lock:
                    self.frames[fid]["detections"].extend(records)
                    self.frames[fid]["analysed"] = True
                    if records:
                        self.times.setdefault("first_detection", round(time.monotonic()-self.t0,2))
            except Exception as exc:
                self.errors += 1
                LOG.warning("Frame analysis failed (%s)", type(exc).__name__)
                self.message("One or more views could not be analysed. Check those images manually.")
            finally:
                del image

    def ranked(self, fid):
        with self.lock:
            frame = self.frames.get(fid)
            if not frame:
                raise ValueError("Select an image in the current search.")
            if frame["lat"] is None or frame["lng"] is None:
                return self.addr[:10]
            return addresses.rank(self.addr,frame["lat"],frame["lng"],frame.get("heading"))

    def verify_property(self, address):
        """Send only a selected, independent, public candidate, never arbitrary user notes."""
        with self.lock:
            if self.mode != "live" or self.cancel.is_set():
                raise ValueError("Use a current live case.")
            if not any(row["address"] == address for row in self.addr):
                raise ValueError("Choose an address from the public records first.")
            if address in self.property_checks:
                return self.property_checks[address]
        outcome = westkite.check(address)
        if outcome["status"] in ("street_match", "no_exact_match"):
            with self.lock:
                self.property_checks[address] = outcome
        return outcome

    def decide(self, data, mark=False):
        with self.lock:
            frame = self.frames.get(data.get("frame_id"))
            if not frame:
                raise ValueError("Select an image in the current search.")
            if mark:
                if len(frame["detections"]) >= 60:
                    raise ValueError("Review the existing proposals first.")
                box = box_pixels(data.get("box"),frame["width"],frame["height"])
                origin = {}
                if data.get("refined_from") not in (None, ""):
                    source = next((d for d in frame["detections"] if d["id"] == data["refined_from"]),None)
                    if not source:
                        raise ValueError("Refine a proposal in this image.")
                    if source.get("refined_from"):
                        raise ValueError("Refine the original proposal, not a refinement.")
                    # Still a reviewer mark, but the report credits whoever proposed the camera.
                    origin = dict(refined_from=source["id"],
                                  proposed_by="" if source["model"] == "Manual" else source["model"])
                frame["detections"].append(dict(id=uid(), box=box, score=None, label="Manual selection",
                    model="Manual", status="pending", address="", proof="", **origin))
                return
            det = next((d for d in frame["detections"] if d["id"] == data.get("detection_id")),None)
            state = data.get("status")
            if not det or state not in ("pending","rejected","confirmed"):
                raise ValueError("Select a valid proposal and decision.")
            address = text(data.get("address"),220)
            proof = text(data.get("proof"),500)
            if state == "confirmed":
                if self.mode != "live":
                    raise ValueError("Sample photos are for testing. They cannot enter a case report.")
                if not postal(address):
                    raise ValueError("Use a complete address such as 123 Main St, Boston, MA 02110.")
                if len(proof)<5:
                    raise ValueError("Describe what links the visible camera to this address.")
            tag = next((a for a in self.addr if a["address"]==address),{})
            revision = uid()
            self.review_revisions[det["id"]] = revision
        # Finish the optional public-record comparison before publishing a
        # decision. A report opened concurrently must not miss a mismatch.
        result = self.verify_property(address) if state == "confirmed" and tag else None
        with self.lock:
            if self.cancel.is_set() or self.review_revisions.get(det["id"]) != revision:
                raise ValueError("This decision was superseded. Refresh the review.")
            det.pop("property_check",None)
            det.update(status=state, address=address, proof=proof, address_source=tag.get("source","Reviewer"),
                       address_url=clean_url(tag.get("source_url")))
            if result is not None:
                det["property_check"] = result

    def summary(self):
        """Aggregate counts for a run log. No coordinates, addresses, names or notes."""
        state = self.snapshot()
        found = [d for f in state["frames"] for d in f["detections"]]
        model = [d for d in found if d["model"] != "Manual"]
        # Manual counts every reviewer-drawn mark, so refinements of a proposal are included there too.
        manual = [d for d in found if d["model"] == "Manual"]
        refined = [d for d in found if d.get("refined_from")]
        # The report's own filter, so these two always equal what the printed page shows.
        printed = report.reportable(state, self.images.copy())
        tally = lambda rows, status: sum(d["status"] == status for d in rows)
        premises = {report.canonical(d["address"]) for d in found if d["status"] == "confirmed"}
        return dict(run_id=state["id"], mode=state["mode"], running=state["running"], stages=state["stages"],
                    detector=state["detector"]["model"], detector_ready=state["detector"]["ready"],
                    elapsed_seconds=state["elapsed"], first_image_seconds=state["times"].get("first_image"),
                    first_proposal_seconds=state["times"].get("first_detection"),
                    views=len(state["frames"]), views_analysed=state["counts"]["analysed"],
                    proposals=len(model), proposals_confirmed=tally(model, "confirmed"),
                    proposals_rejected=tally(model, "rejected"), proposals_pending=tally(model, "pending"),
                    manual_additions=len(manual), manual_confirmed=tally(manual, "confirmed"),
                    refined_additions=len(refined), refined_confirmed=tally(refined, "confirmed"),
                    premises_confirmed=len(premises),
                    premises_reportable=len({report.canonical(d["address"]) for _, d in printed}),
                    findings_reportable=len(printed), address_candidates=len(state["addresses"]),
                    businesses=len(state["businesses"]),
                    businesses_complete=sum(bool(b.get("complete")) for b in state["businesses"]),
                    businesses_partial=state["businesses_partial"], addresses_partial=state["addresses_partial"],
                    notices=len(state["messages"]))

    def snapshot(self):
        with self.lock:
            frames = copy.deepcopy(list(self.frames.values()))
            detections = [d for f in frames for d in f["detections"]]
            running = any(v in ("pending","running") for v in self.stages.values())
            counts = {k:sum(d["status"]==k for d in detections) for k in ("pending","confirmed","rejected")}
            counts.update(frames=len(frames),businesses=len(self.biz),addresses=len(self.addr),
                          analysed=sum(f["analysed"] for f in frames),
                          automatic=sum(d["model"]!="Manual" for d in detections),
                          manual=sum(d["model"]=="Manual" for d in detections))
            return dict(id=self.id,mode=self.mode,lat=self.lat,lng=self.lng,stages=self.stages.copy(),
                        elapsed=round(time.monotonic()-self.t0,2) if running else self.elapsed,
                        running=running,detector=self.engine.info,frames=frames,businesses=self.biz,
                        businesses_partial=bool(getattr(self.biz, "partial", False)),
                        addresses=self.addr,addresses_partial=bool(getattr(self.addr, "partial", False)),
                        counts=counts,times=self.times.copy(),messages=list(self.messages))
