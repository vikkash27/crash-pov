## Inspiration

A crash happens outside a row of shops. A case manager has one immediate question. **Where should we send a preservation letter before the footage is overwritten?**

Swans already automates the nearby business search for a US personal injury firm. The missing step is finding visible cameras, including those on homes or premises that never appear in a business directory. We built SightLine to add that step to the workflow.

## What we built

Enter one US crash coordinate. SightLine produces two lists for the same case.

1. **Nearby businesses.** Search roughly 100 metres around the crash for names, postal addresses, phone numbers and websites. Missing fields stay visible.
2. **Premises with a visible camera.** Compare a proposed camera crop with the original street photo. Check the building number and address source. Only a reviewer-confirmed finding with a postal address, evidence image and explanation goes into the camera report.

The reviewer can mark a camera the model missed. The team can then print the findings, see which streets still need checking and decide where to send preservation requests. SightLine sends no letters and contacts nobody.

## How we built it

A Python service gathers public street imagery and address records. OWLv2 runs locally and a second pass inspects small fixtures. The browser links each proposal to the original pixels, date and source. We keep the photographer’s position separate from the address of the building in view.

Atlas brings the search, business list and photo review together. MapLibre and Three.js show mapped roads and buildings. A separate replay illustrates possible vehicle paths so an investigator can consider additional viewpoints. The paths are assumptions and stay out of the evidence report.

## What we learned

At one location the model flagged a light. A reviewer found a dome camera in another photo. A nearby address alone would have put the wrong building on the letter. That changed our design. Reviewers need to see the source, correct the selection and explain the address match.

Across five Swans examples, the first search returned **104 business listings**. **75** included a postal address, phone and website. We measured field completeness, not independent verification of every branch.

In a separate detailed review of the five sites, reviewers accepted **0 of 19 automatic proposals** and manually identified **two camera premises**. Two sites lacked usable imagery in that run. A missing photo leaves an open question.

On a separate public-photo test, a second look raised detection from **6 to 7 of 11 labelled cameras**, with three unmatched proposals in both runs. We simulated case groups with up to three second looks per group and mocked text recognition. We have yet to demonstrate that improvement on the Swans sites.

## A pilot with Swans

We would connect the camera review to Swans’ existing business list and run it alongside a case manager on fresh cases. We would measure time to the first correctly addressed camera lead, percentage of leads accepted, and cameras missed. The firm would keep final approval over every letter. Only the premises can confirm whether a recording exists.

[View the demo and image credits](https://github.com/vikkash27/crash-pov/tree/main/materials). The demo uses public photos, simulated search responses and fictional contact and report details.
