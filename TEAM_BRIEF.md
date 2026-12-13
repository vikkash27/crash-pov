# Sightline · Find the footage
**Swans / Client Challenge · 13 December 2026 · Build brief**

> A caseworker pastes a crash location. Sightline brings back nearby business contacts and shows the photographic evidence for each possible camera. The caseworker confirms the premises before it enters the report.

## What wins the demo

Enter an unfamiliar coordinate. Show the two lists separately. Pick a clear example, open the original beside a close crop, and explain the building match. Reject a plausible mistake. Show that it disappeared from the final report. Do not claim that a camera was operating or that anyone has footage.

## Work in parallel

| Owner | Deliver first | Acceptance test |
|---|---|---|
| Imagery and vision | Licensed images, original-resolution detection, editable boxes | A second person can point out a camera in the original without the overlay. |
| Data | 100 m business search and public US postal address candidates | Phone, website or email, number, street, city, state and ZIP can be checked. Neighbouring buildings remain separate. |
| Product and demo | Review, reject, confirm and print | Switching to a fresh coordinate clears previous evidence. No unreviewed row reaches the report. |

**Ask Martin now** — Where are the five examples? How long is the unseen run? May a reviewer confirm the image and address during the run? Does the judge want a downloadable image or a live view?

## Technical choices

- Run a local Python server with a browser interface. Begin imagery, business and address lookups together. Show photos as they arrive. Run inference locally.
- [KartaView](https://kartaview.org/doc/faq) for public street photos. Keep source, date and [attribution](https://kartaview.org/terms). Show images at native detail. Use a permitted public upload if coverage is thin.
- [US DOT National Address Database](https://www.transportation.gov/gis/national-address-database) and local government sources for address choices. Photo GPS describes the photographer. Confirm the building from a visible number or independently supported storefront match.
- [Google Places Nearby Search](https://developers.google.com/maps/documentation/places/web-service/nearby-search) for the live contacts table. Verify branch details, flag missing fields, and deduplicate by place ID. Do not put secrets in the client or submission. No automated Google Street View extraction.
- The detector proposes crops. Keep real negatives such as lamps in the test. Log manual additions separately. Never use an enhanced or generated image as evidence.

## Demo clock and scoring

Freeze features by 11:05 GMT. Reserve the remaining time for a clean run, a short recording and submission by 11:20 unless the organisers confirm a different cutoff. Use public inputs only. No correspondence, owner lookup or calls.

Log per case: seconds to first result and completion, business rows with complete contacts / unique business candidates, usable images / views returned, correct model proposals / all proposals, extra manual finds, verified premises and rejected claims. If coverage fails, report it explicitly. Keep the official unseen coordinate untouched until the demo.
