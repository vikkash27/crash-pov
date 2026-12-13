# Sightline · Three-track build checklist

[Live board](https://github.com/vikkash27/crash-pov/issues/1) · [Run locally](README.md) · [Handoff rules](AGENTS.md)

**Five official examples · 2 distinct premises approved by a human · 0/19 model proposals accepted.** In the [final review by neero0x01](https://github.com/vikkash27/crash-pov/issues/11#issuecomment-7671366783), a reviewer manually marked one camera each in examples 2 and 3. Both addresses were independently checked. No automatic confirmations. The older photos cannot establish current operation or whether anyone recorded or retained footage.

**[Active follow-ups](https://github.com/vikkash27/crash-pov/issues/1#issuecomment-7671471640)** · UI [map handoff #13](https://github.com/vikkash27/crash-pov/issues/13) · Data [extended addresses #14](https://github.com/vikkash27/crash-pov/issues/14) and [incident sources #16](https://github.com/vikkash27/crash-pov/issues/16) · Infra [print counts and private manifest #15](https://github.com/vikkash27/crash-pov/issues/15) and [private preview #17](https://github.com/vikkash27/crash-pov/issues/17).

## 1 · UI and evidence review

[UI #9](https://github.com/vikkash27/crash-pov/issues/9) · `ui/review` · Own `static/` and browser checks. Start with `python app.py --model manual --no-places` after setup.

- [x] Compare an original and crop, distinguish manual marks from model proposals and print only confirmed evidence. A second search cleared the previous results and invalidated the old report.
- [x] **Replay** `/replay` illustrates assumed vehicle movements on mapped roads, with a prepared offline Manhattan example. Keep it out of evidence.
- [x] **Street context** `/views` and `/immersive` show viewpoints, maps and orientation imagery. Use `/zones` for coverage and `/leads` for public sources. Street View stays out of reports and exports.
- [x] **Briefing** `/recap?run=…` presents credited photographs from the current live run. A sample recap exported at 29 seconds. Label it as a photo recap, never incident footage.
- [x] **Refine crop** opens a movable selection with pixel controls. Saving adds a pending manual mark and keeps the original. Verified in Chromium. Reject the original separately when appropriate.
- [x] **Street & 3D** offers individual Google views, interactive panoramas and a 12-second 3D orbit. A real static call succeeded. Interactive mode requires a separate browser key and is a separate reference view. [Setup](README.md#street-views-3d-and-photo-routes).
- [x] **Viewpoints → Photo tour** `/tour` orders inspection stops by compass and offers private GeoJSON. It cannot establish the driver’s route.

## 2 · Data and enrichment

[Imagery #5](https://github.com/vikkash27/crash-pov/issues/5) · [Commons #6](https://github.com/vikkash27/crash-pov/issues/6) · [Addresses #7](https://github.com/vikkash27/crash-pov/issues/7) · [Contacts #8](https://github.com/vikkash27/crash-pov/issues/8) · `data/coverage` · Own provider modules and tests.

- [x] The first pass across five examples returned **75/104 business rows with complete fields**, **116 address candidates** and **15 licensed photos across 4/5 sites**. Keep these counts separate from the detail run below. Verify contacts separately from camera evidence.
- [x] Run two additional capped lookups. They returned seven credited views and 44 address records with complete fields. No camera assessment was made.
- [x] Compare providers on one independently sourced storefront. Parallel and Linkup matched the exact branch. The ambiguous Tavily result was withheld. Repeat on more branches before generalising.
- [x] Pass 87/87 offline tests across eight modules after the [provider fixes](https://github.com/vikkash27/crash-pov/commit/c4bc9ff).
- [x] Integration retested the [KartaView failure](https://github.com/vikkash27/crash-pov/issues/5#issuecomment-7671153395), [shared Commons pins](https://github.com/vikkash27/crash-pov/issues/6#issuecomment-7671154317) and [partial addresses](https://github.com/vikkash27/crash-pov/issues/7#issuecomment-7671155270). The subsequent abbreviation fix expanded 15/15 substitute suggestions using a municipality on the same public record. Verify the postal city separately.
- [x] Open **Checks** to flag possible duplicate listings, missing fields and malformed contacts. Nothing is merged automatically.

## 3 · Infrastructure and model evaluation

[Integration #2](https://github.com/vikkash27/crash-pov/issues/2) · [OWLv2 #3](https://github.com/vikkash27/crash-pov/issues/3) · [YOLOE #4](https://github.com/vikkash27/crash-pov/issues/4) · [Evaluation #10](https://github.com/vikkash27/crash-pov/issues/10) · `infra/evaluation` · Own the service, companion tools, models and release.

- [x] The [local second pass](https://github.com/vikkash27/crash-pov/commit/df37788) rechecked 7/15 first-pass photos in 26.08 seconds and added two proposals for human review. Neither generated an automatic confirmation.
- [x] [Official review #11 closed](https://github.com/vikkash27/crash-pov/issues/11#issuecomment-7671366783). The detail run covered 35 views across examples 1–3. Reviewers rejected all 19 proposals and approved both manual additions. Zero decisions remain pending. Examples 4 and 5 lacked usable street photos, so camera presence remains unknown.
- [x] **Checks** offers an opt-in OpenAI opinion on up to three individual public fixture crops. One known public camera returned “unclear”. Provider failure in Chromium left the proposal pending. Human review still decides.
- [ ] Keep the unseen input sealed until the authorised run. Record time to first result and completion, coverage, confirmed premises, rejections and manual additions. Keep case details and credentials private. No outreach.

### Independent detector checks

Each cell reports **matched labels / total labels** and **unmatched proposals**. Each labelled housing can match once at intersection over union ≥ 0.50.

| Mode | [Four-photo holdout](holdout/README.md) | [Six daylight photos](challenge/README.md) |
| --- | --- | --- |
| OWLv2 default | 2/5, 0 extra | 4/6, 3 extra |
| Detail pass | 3/5, 1 extra | 4/6, 6 extra |
| Cross-check | 2/5, 0 extra | 4/6, 2 extra |
| YOLOE | 3/5, 6 extra | 4/6, 5 extra |

Keep OWLv2 as default. [Daytona v0](DAYTONA.md) reproduced YOLOE’s 3/5 with six extra boxes on the same holdout. The 4/4 OWLv2 calibration result used separate tuning photos. Three daylight images share one series. These small sets cannot establish general accuracy or street coverage.

Reproduce with `python evaluate.py --set holdout --model owl`. Substitute `challenge` for daylight and `detail`, `crosscheck` or `yolo` for the other modes. Post the tested revision, results and next owner in the relevant issue.
