# Daylight façade evaluation

Four of the six daylight views show a total of six identifiable cameras. The other two views test whether the detector mistakes lights for cameras. Four photographers contributed the images. The buildings and contributors differ from both earlier sets. Three frames come from one New Haven series. This small selection tests specific visual difficulties and cannot estimate accuracy across US streets.

## Use after freezing the variant

1. Verify the files with `shasum -a 256 -c SHA256SUMS` in this directory.
2. Expose only JPEG pixels to inference. Keep prompts, weights and thresholds fixed. Save all proposals and timings before comparing with `manifest.json`.
3. Match each proposed camera at most once to one distinct reference box using the project's overlap criterion. Report matched proposals out of total proposals, missed cameras out of six and how many of the two negative frames triggered any proposal. Record failed views and manual additions separately. Once results inform a change, use new examples for the next independent evaluation.

## Ground truth

A visual review of each full frame and its native-resolution details preceded inference. For views 01, 03 and 06 a higher-resolution Wikimedia copy also helped distinguish small fixtures. The labels refer only to identifiable housings visible in the supplied JPEGs. The smallest is 13 × 12 pixels. A box generally excludes the bracket and covers `[left, top, right, bottom]` from the top left, with the last two edges excluded. Empty lists mean that no camera could be confirmed from the available pixels. Review uncertain proposals separately.

These public photographs are detector controls. Coordinates are intentionally omitted. The photographs do not demonstrate current equipment, ownership, a field of view or the existence of any recording.

## Source credits

The JPEGs are Wikimedia Commons' 1,920-pixel-wide renditions. Wikimedia resized the photographs. These copies are renamed and otherwise unchanged. Each filename links to the rendition and each title to the source page. Keep the photographer, source and licence with any shared copies. Indicate changes such as crops, and honour the stated ShareAlike terms for adaptations. For view 03 the author released the photograph into the public domain. The source separately identifies the store branding as a trademark.

| Rendition | Wikimedia Commons source | Photographer | Licence | Taken | Pixels | Cameras |
|---|---|---|---|---|---:|---:|
| [`day-01.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/9/96/Surveillance_under_Surveillance_-_Greater_New_Haven_0056.jpg/1920px-Surveillance_under_Surveillance_-_Greater_New_Haven_0056.jpg) | [Surveillance under Surveillance - Greater New Haven 0056.jpg](https://commons.wikimedia.org/wiki/File:Surveillance_under_Surveillance_-_Greater_New_Haven_0056.jpg) | Yale Privacy Lab | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2017-08-06 | 1920 × 1080 | 1 |
| [`day-02.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b9/Seattle_-_Diller_Hotel_Building_01.jpg/1920px-Seattle_-_Diller_Hotel_Building_01.jpg) | [Seattle - Diller Hotel Building 01.jpg](https://commons.wikimedia.org/wiki/File:Seattle_-_Diller_Hotel_Building_01.jpg) | Joe Mabel | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 2009-05-31 | 1920 × 1440 | 0 |
| [`day-03.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/4/48/Target_exterior_in_Northern_Virginia_-_November_2019.jpg/1920px-Target_exterior_in_Northern_Virginia_-_November_2019.jpg) | [Target exterior in Northern Virginia - November 2019.jpg](https://commons.wikimedia.org/wiki/File:Target_exterior_in_Northern_Virginia_-_November_2019.jpg) | Brainulator9 | [Public domain](https://commons.wikimedia.org/wiki/File:Target_exterior_in_Northern_Virginia_-_November_2019.jpg) | 2019-11-20 | 1920 × 1440 | 3 |
| [`day-04.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/0/0a/Surveillance_under_Surveillance_-_Greater_New_Haven_0041.jpg/1920px-Surveillance_under_Surveillance_-_Greater_New_Haven_0041.jpg) | [Surveillance under Surveillance - Greater New Haven 0041.jpg](https://commons.wikimedia.org/wiki/File:Surveillance_under_Surveillance_-_Greater_New_Haven_0041.jpg) | Yale Privacy Lab | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2017-08-06 | 1920 × 1092 | 1 |
| [`day-05.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/9/96/Claim_jumper_restaurant_exterior.jpg/1920px-Claim_jumper_restaurant_exterior.jpg) | [Claim jumper restaurant exterior.jpg](https://commons.wikimedia.org/wiki/File:Claim_jumper_restaurant_exterior.jpg) | Russell Bernice | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | 2008-06-04 | 1920 × 1440 | 0 |
| [`day-06.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4f/Surveillance_under_Surveillance_-_Greater_New_Haven_0077.jpg/1920px-Surveillance_under_Surveillance_-_Greater_New_Haven_0077.jpg) | [Surveillance under Surveillance - Greater New Haven 0077.jpg](https://commons.wikimedia.org/wiki/File:Surveillance_under_Surveillance_-_Greater_New_Haven_0077.jpg) | Yale Privacy Lab | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2017-08-06 | 1920 × 1080 | 1 |
