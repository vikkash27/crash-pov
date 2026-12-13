# Local YOLOE camera suggestions

The detector proposes rectangles for a reviewer. A high score can belong to a lamp, a mailbox or an obscured object. Check the original pixels and the building address separately. An empty result means the detector returned no supported proposal. It cannot rule out cameras or establish that an incident was recorded.

## Setup

Use the application's Python environment with NumPy, Pillow, ONNX Runtime and Requests. From this directory run

```sh
python3 detector_setup.py
python3 -m unittest -v test_detector
```

The first command downloads two pinned ONNX files from Hugging Face, verifies their sizes and SHA-256 digests, and locally encodes sixteen fixed prompts. The initial transfer is about 303 MB. After setup, only the 42.6 MB detector and 33 KB of prompt vectors remain under `models/`. Re-running setup reuses valid local files. Neither inference nor the tests download anything. The tests skip the real-model check if weights or the sample image are absent.

The [model release](https://huggingface.co/harvestsu/yoloe-26s-seg-onnx) declares [AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html). Review those terms before distributing or hosting this component. The [embedding-input variant](https://huggingface.co/harvestsu/yoloe-26s-seg-onnx/blob/efe5617127456d9f6879fc3d76141533178922f7/embin/manifest.json) of [Ultralytics YOLOE-26s](https://docs.ultralytics.com/models/yoloe/) accepts text embeddings. The fixed-vocabulary exports in the same repository cannot substitute for it.

| File in the pinned release | SHA-256 |
|---|---|
| `embin/yoloe-26s-seg-embin.onnx` | `4336f6ead3f6bacabd2111f40d19cb6ae99e7d17e0fb21823a347be9ff28fcac` |
| `embin/text_encoder_pe.onnx` | `f6ae696fb76323e21e629399c347767ba9bf97005546fd607c71c6fe9b014db1` |

The installer includes the fixed [CLIP](https://huggingface.co/openai/clip-vit-base-patch32) token IDs. The matching encoder produces 512-dimensional vectors for each prompt. The model uses open-vocabulary detection and has had no local fine-tuning. No remote code or pickle weights are loaded.

## Interface and review

```python
from PIL import Image
from detector import detect, status

info = status()
if info["ready"]:
    with Image.open("samples/la-hotel.jpg") as photo:
        print(detect(photo))
else:
    print(info["error"])
```

Each suggestion includes `box`, `score`, `label` and `model`. Coordinates are integer `[left, top, right, bottom]` in the supplied image. Apply any EXIF orientation correction before calling the detector and show that same oriented image to the reviewer. If the detector is unavailable, keep the manual review route accessible and mark the scan as unavailable.

The CPU model sees a whole-frame view and up to 16 overlapping crops from the original image. For large photos the crop side grows with image dimensions to limit run time. Each model input fits within 640 × 640 with neutral padding. This resampling applies only to inference. Evidence crops must use the original pixels.

Eight prompts cover security, surveillance, CCTV, dome, bullet, doorbell, wall-mounted and outdoor cameras. The other eight describe competing fixtures. The detector drops boxes with a short side below eight original pixels or an aspect ratio above 3.5. A score of at least 0.30 is required. Scores below 0.60 also require another overlapping camera prompt at 0.20 or above. A competing fixture score of at least 80% of the camera score vetoes the proposal. Overlap uses intersection over union greater than 0.35 for these checks and for suppressing duplicates. Related prompts share one model and provide no independent proof. Scores rank the review queue and are uncalibrated.

## Development checks

The [five development photographs](samples/README.md) informed the thresholds. Each label can match at most one proposal at an intersection over union of 0.50 or better. Three of four labelled cameras matched and three of four proposals were supported.

| Frame | Supported / proposed | Matched / labelled | Reviewer note |
|---|---:|---:|---|
| LA hotel | 1 / 1 | 1 / 2 | Found the left box camera. Add the right one manually. |
| Florida gift shop | 1 / 2 | 1 / 1 | Found the small white camera. Reject the obscured object by the palm despite its 0.845 score. |
| NC hotel | 1 / 1 | 1 / 1 | Found the dome and part of the mount. |
| Florida café and shops, two photos | 0 / 0 | 0 / 0 | No proposals on either lamp-heavy frontage. |

A run on this Apple silicon machine with Python 3.14.7 and ONNX Runtime 1.26.0 took 0.17 seconds to import and initialise, then 5.88 seconds to process the five original JPEGs sequentially. Two concurrent callers processed the same set in 4.01 seconds. The detector limits execution to two simultaneous images. Timings exclude network fetches and reviewer actions. These curated examples do not estimate performance on unfamiliar streets or residential doorbells.
