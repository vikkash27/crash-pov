# Sightline · Three-track build checklist

[Live board](https://github.com/vikkash27/crash-pov/issues/1) · [Run locally](README.md) · [Handoff rules](AGENTS.md)

**No premises approved across five official practice inputs.** Keep business contacts separate from camera evidence. Before printing, identify the object in the original and independently verify the building address. A visible camera cannot establish that footage exists.

## 1 · UI and evidence review

[UI #9](https://github.com/vikkash27/crash-pov/issues/9) · `ui/review` · Own `static/` and browser checks. Start with `python app.py --model manual --no-places` after setup.

- [x] Compare an original and crop, distinguish manual marks from model proposals and print only confirmed evidence. A second search cleared the previous results and invalidated the old report.
- [x] Open `/views`, `/leads`, `/zones`, `/recap` and `/replay`. A sample recap exported successfully at 29 seconds.
- [x] **Refine crop** opens a movable selection with pixel controls. Saving adds a pending manual mark and keeps the original. Verified in Chromium. Reject the original separately when appropriate.
- [x] **Street & 3D** offers individual Google views, interactive panoramas and a 12-second 3D orbit. A real static call succeeded. Interactive mode requires a separate browser key and has mock coverage only. [Setup](README.md#street-views-3d-and-photo-routes).
- [x] **Viewpoints → Photo tour** provides ordered inspection stops and private GeoJSON. Keep the route separate from the crash narrative.

## 2 · Data and enrichment

[Imagery #5](https://github.com/vikkash27/crash-pov/issues/5) · [Commons #6](https://github.com/vikkash27/crash-pov/issues/6) · [Addresses #7](https://github.com/vikkash27/crash-pov/issues/7) · [Contacts #8](https://github.com/vikkash27/crash-pov/issues/8) · `data/coverage` · Own provider modules and tests.

- [x] Run all five official practice inputs. The saved first pass returned **75/104 business rows with complete fields**, **116 address candidates** and **15 licensed photos across 4/5 sites**. Street View metadata served only for orientation on 5/5. Contact fields still need verification.
- [x] Run two additional capped lookups. They returned seven credited views and 44 address records with complete fields. No camera assessment was made.
- [x] Compare providers on one independently sourced storefront. Parallel and Linkup matched the exact branch. The ambiguous Tavily result was withheld. Repeat on more branches before generalising.
- [x] Pass 87/87 offline tests across eight modules after the [provider fixes](https://github.com/vikkash27/crash-pov/commit/c4bc9ff).
- [x] Integration retested the [KartaView failure](https://github.com/vikkash27/crash-pov/issues/5#issuecomment-7671153395), [shared Commons pins](https://github.com/vikkash27/crash-pov/issues/6#issuecomment-7671154317) and [partial addresses](https://github.com/vikkash27/crash-pov/issues/7#issuecomment-7671155270). The subsequent abbreviation fix expanded 15/15 substitute suggestions using a municipality on the same public record. Verify the postal city separately.
- [x] Open **Checks** to flag possible duplicate listings, missing fields and malformed contacts. Nothing is merged automatically.

## 3 · Infrastructure and model evaluation

[Integration #2](https://github.com/vikkash27/crash-pov/issues/2) · [OWLv2 #3](https://github.com/vikkash27/crash-pov/issues/3) · [YOLOE #4](https://github.com/vikkash27/crash-pov/issues/4) · [Evaluation #10](https://github.com/vikkash27/crash-pov/issues/10) · `infra/evaluation` · Own the service, companion tools, models and release.

- [x] Run the [local second pass](https://github.com/vikkash27/crash-pov/commit/df37788) on up to three photos per input. It rechecked 7/15 photos in 26.08 seconds total and added two proposals. One clear dome still needs premises evidence. The other is ambiguous.
- [ ] Have a person approve or reject the two manual drafts from the [separate detail run](https://github.com/vikkash27/crash-pov/issues/11#issuecomment-7671134419). Reviewers accepted 0/19 model proposals. Both manual drafts await human approval. See the latest update in #11 for address checks.
- [x] **Checks** offers an opt-in OpenAI opinion on up to three individual public fixture crops. One known public camera returned “unclear”. Provider failure in Chromium left the proposal pending. Human review still decides.
- [ ] Keep the [unseen input #11](https://github.com/vikkash27/crash-pov/issues/11) sealed until the authorised run. Record time to first result and completion, coverage, confirmed premises, rejections and manual additions. Keep case details and credentials private. No outreach.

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
