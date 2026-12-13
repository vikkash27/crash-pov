# Sightline · Swans demo

**80 seconds · one presenter, one operator.** Use the public LA example to demonstrate review. When Martin gives you an unseen coordinate, start a fresh search and describe only what that run shows.

## Before sharing the screen

- [ ] Follow the [local setup](README.md#run-locally) beforehand. From the activated environment, run `python app.py` and open [Sightline](http://127.0.0.1:8765). Let the five practice images finish. Open **Run details** and check that OWLv2 is available. If the detector is unavailable, disclose manual review.
- [ ] Confirm the live business service is configured privately. Keep the terminal and credentials off screen. The default launch uses `--model owl --views 10 --port 8765`, with Places enabled. A live search can make up to three billable Nearby Search requests. `--no-places` disables contacts.
- [ ] Open the [LA City Clerk hotel list, page 51](https://cityclerk.lacity.org/onlinedocs/2011/11-0378_rpt_clk_02-24-11.pdf#page=51) in a second tab. Locate the JJ Grand Hotel entry. The [2013 Commons photograph](https://commons.wikimedia.org/wiki/File:Entry,_JJ_Grand_Hotel,_Los_Angeles.jpg) also appears in calibration. Use it only as a historical walkthrough.
- [ ] Agree who controls the single active review. A new search replaces it. Keep the unseen coordinate out of rehearsal. Do not contact anyone.

## What to say and show

| Time | Operator | Presenter |
|---|---|---|
| 0–12 s | Choose **LA · Wilshire area** from the arrow beside the input. Press **Search 100 m** and start a timer. | “Martin, footage can be overwritten while someone is still checking street photos. We start with one crash location and look for two things in parallel.” |
| 12–26 s | Open **Nearby businesses**. Show a row, its **Source** and the missing-fields group if present. | “First, nearby businesses. You can see the name, postal address, phone and website where available. We flag gaps. A complete row still needs a branch check.” |
| 26–46 s | Return to **Camera evidence**. Pick the hotel frame. Select an outline, click **Inspect**, then **Fit photo**. Point out the wall lantern and camera under the canopy. | “Second, which premises have a visible camera? The model suggests places to look. Here’s the housing on a bracket above the entrance. Compare it with the lantern. This photo is from 2013 and was used in calibration. It shows the review process.” |
| 46–67 s | Show the hotel sign and city list. In **Postal address**, choose the matching public record and open its source. Check number, street, city, state and ZIP. Record the match below. | “The photo location tells us where the photographer stood. The sign identifies the hotel. The city list connects that name to the street address, and we check the postal details independently.” |
| 67–80 s | Only if verified, tick the visibility and address checkbox, press **Confirm**, wait for confirmation and open **Report**. | “The second list groups confirmed evidence by address. The reviewer can see the full frame, crop, date and source. We haven’t established whether anything was recorded or retained.” |

**For the unseen run** — Paste the supplied decimal latitude and longitude instead of choosing a preset. Replace the hotel lines with “Here’s the source and capture date. I’ll check the camera against the full frame, then match a visible number or business sign to a public address record.” Use the fallback below if either check fails.

**Review note for the historical example** — If the records agree, enter “JJ Grand Hotel sign below the entrance camera. The city hotel list on page 51 matches the selected street address.” Include a required unit if independently verified. Leave unresolved matches **Pending**. Reject a lamp only if it was actually proposed. Use **Mark camera** for a clear miss and call it a manual addition.

## If coverage is sparse

If the search is slow, at 25 seconds use the progress menu to show photos received, photos analysed and provider errors. Say “We can show the contacts we found. We don’t yet have a photo that supports a camera claim at a verified address.” If contacts failed too, say so. **Report** can show **No reportable premises**. Never infer that no cameras exist.

If time permits, **Add photo** accepts permitted public imagery with source, credit and licence. Otherwise, save any live report locally with browser Print before switching to **Review guide → Load sample images**. Label that demonstration as practice. Samples cannot enter a case report.

## Timing and run checks

The default live request is `POST /api/run` with numeric `lat` and `lng`. The server searches within 100 m and requests up to ten KartaView views plus four Commons photos. The UI polls `GET /api/state`. **Report** opens a snapshot of confirmed camera evidence for the live run. Contacts stay in their own tab.

Record time to the first useful result and the displayed search time separately from human review. [Earlier practice searches](TEAM_BRIEF.md#practice-results-and-demo) took about 7–21 seconds with varying settings. Give the actual run time. Count complete business rows over returned rows, automatic proposals, manual additions, rejected items and distinct confirmed premises separately.
