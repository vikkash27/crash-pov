# Independent photo check

These four commercial exteriors contain five visually identifiable dome cameras in three images and one image with no confirmed camera. All photographers and scenes differ from the development set. The photos were selected before running the detector on this set. Three show cafés in Manhattan and one is a closer view outside a store in Minnesota. These are deliberately difficult examples, so results apply only to this set.

## Attribution

Each JPEG is a Wikimedia Commons 1,920-pixel-wide rendition kept exactly as downloaded and renamed locally. Wikimedia resized the source. There are no local pixel edits. Each filename links to the rendition, and each title links to the original source page. When sharing a crop or annotated version, keep the source, credit and licence, identify the changes and apply the indicated ShareAlike terms where relevant.

| JPEG | Wikimedia Commons title | Photographer | Licence | Date taken | Pixels | Cameras |
|---|---|---|---|---|---:|---:|
| [`view-01.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/7/77/26th_St_8th_Av_td_%282018-11-23%29_09_-_Bean_%26_Bean_Coffee.jpg/1920px-26th_St_8th_Av_td_%282018-11-23%29_09_-_Bean_%26_Bean_Coffee.jpg) | [26th St 8th Av td (2018-11-23) 09 - Bean & Bean Coffee.jpg](https://commons.wikimedia.org/wiki/File:26th_St_8th_Av_td_%282018-11-23%29_09_-_Bean_%26_Bean_Coffee.jpg) | Tdorante10 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2018-11-23 | 1920 × 1280 | 2 |
| [`view-02.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f5/Coffee_Shop_-_Upper_East_Side_%2850535467862%29.jpg/1920px-Coffee_Shop_-_Upper_East_Side_%2850535467862%29.jpg) | [Coffee Shop - Upper East Side (50535467862).jpg](https://commons.wikimedia.org/wiki/File:Coffee_Shop_-_Upper_East_Side_%2850535467862%29.jpg) | ajay_suresh | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | 2020-10-26 | 1920 × 1440 | 0 |
| [`view-03.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/3/30/Vandal_dome-style_security_camera_next_to_signage_on_exterior_of_Target_store.jpg/1920px-Vandal_dome-style_security_camera_next_to_signage_on_exterior_of_Target_store.jpg) | [Vandal dome-style security camera next to signage on exterior of Target store.jpg](https://commons.wikimedia.org/wiki/File:Vandal_dome-style_security_camera_next_to_signage_on_exterior_of_Target_store.jpg) | Myotus | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 2023-09-24 | 1920 × 1335 | 1 |
| [`view-04.jpg`](https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e0/Blank_Street_Coffee_%2854572250614%29.jpg/1920px-Blank_Street_Coffee_%2854572250614%29.jpg) | [Blank Street Coffee (54572250614).jpg](https://commons.wikimedia.org/wiki/File:Blank_Street_Coffee_%2854572250614%29.jpg) | ajay_suresh | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | 2025-06-05 | 1920 × 1080 | 2 |

## Evaluation

Pass only the image pixels to the detector. Use the labels in `manifest.json` after inference. Boxes in `[left, top, right, bottom]` order enclose the visible housing, excluding support arms where separable. Pixel coordinates refer to these local files, start at the top left, and exclude the right and bottom edges. No detection should receive credit twice.

The fourth view contains the smallest target at 20 × 21 pixels. The second tests rejection of a mirror and a warning light. In the third, only the physical dome counts. The camera graphic on the warning sign does not.

The checksums verify the local renditions. Run `shasum -a 256 -c SHA256SUMS` from this folder. Coordinates refer to the photographer where available. These photos establish neither camera ownership nor retained footage.
