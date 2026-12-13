# Camera detector controls

Five photographs of US commercial buildings contain four clearly identifiable security cameras across three frames. The other two frames test whether a detector mistakes lamps for cameras. This small, deliberately selected set checks model behaviour. It cannot measure coverage at crash sites or establish present conditions.

## Original photographs

The JPEG files are byte-for-byte copies of the full-resolution Wikimedia Commons downloads, renamed locally. Each title links to its source. Where a creator offered multiple licences, this copy uses the linked Creative Commons licence. Keep the creator credit, source and licence with the image. Identify crops and annotations as changes and use the same licence when sharing an adapted image.

| Local file | Original title and source | Photographer | Licence | Date taken | Pixels | Cameras |
|---|---|---|---|---|---:|---:|
| `la-hotel.jpg` | [Entry, JJ Grand Hotel, Los Angeles.jpg](https://commons.wikimedia.org/wiki/File:Entry,_JJ_Grand_Hotel,_Los_Angeles.jpg) | Downtowngal | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 2013-08-31 | 4295 × 3138 | 2 |
| `fl-gift-shop.jpg` | [Margo's on Gaines, 2025.jpg](https://commons.wikimedia.org/wiki/File:Margo's_on_Gaines,_2025.jpg) | The Bushranger | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2025-07-03 | 3264 × 2448 | 1 |
| `nc-hotel.jpg` | [2011-01-30 Corner security camera at former hotel in Durham.jpg](https://commons.wikimedia.org/wiki/File:2011-01-30_Corner_security_camera_at_former_hotel_in_Durham.jpg) | Ildar Sagdejev (Specious) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2011-01-30 | 3663 × 2442 | 1 |
| `fl-cafe.jpg` | [Foxtail Coffee on Oakland Avenue, Tallahassee, Florida.jpg](https://commons.wikimedia.org/wiki/File:Foxtail_Coffee_on_Oakland_Avenue,_Tallahassee,_Florida.jpg) | The Bushranger | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2025-01-02 | 3264 × 2448 | 0 |
| `fl-shops.jpg` | [439 West Gaines Street, Tallahassee.jpg](https://commons.wikimedia.org/wiki/File:439_West_Gaines_Street,_Tallahassee.jpg) | The Bushranger | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2025-09-03 | 3264 × 2448 | 0 |

Run `shasum -a 256 -c SHA256SUMS` from this folder to verify the original files against the local download checksums.

## Reading the labels

Each `manifest.json` box uses native pixels in the order `[left, top, right, bottom]` from the upper left, with the right and bottom edges excluded. Boxes enclose visible housings and generally exclude mounting arms. The labels were set by visual inspection. Feed only image pixels to the detector. Use the labels afterwards to assess matches.

- The Los Angeles hotel entrance has two box cameras above the driveway. The Durham photograph shows a dome camera from closer range.
- The Tallahassee gift shop tests a much smaller target, 35 × 28 pixels immediately left of the sign. A second white shape beside the palm is too obscured to label.
- An empty box list means no camera could be confirmed in the photo. A dark speck under the far right corner of the shops' awning is too small to identify. Treat a detection on an ambiguous object as unsupported pending review.

Coordinates, where supplied, are the photographer's recorded position. Establish the actual building and mailing address separately. None of these photographs verifies whether a camera was operating, what it covered, or whether footage exists.
