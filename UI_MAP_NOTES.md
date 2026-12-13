# Sightline · Location views for the UI teammate

**Proposed work for [#9](https://github.com/vikkash27/crash-pov/issues/9) · 11:30 GMT deadline.** At `cc67f16`, the viewer, crop, filmstrip and review queue exist. The location controls below are proposals. They need no server changes, new packages or credentials. Ship the external links first. Keep the last ten minutes for a fresh search and submission.

## 1. Give the reviewer a street and overhead view

Place **Street View ↗** beside the live crash coordinates, plus a compact **More views** disclosure for **Satellite ↗**, **Copy coordinates** and **Google Earth ↗**. Keep the actions outside `#stage` so they work with zero photos. On narrow screens wrap them under the coordinates with 44 px touch targets. Keep the original photo and crop visible.

Show this line before a click: “Maps links share the crash coordinates with Google. For orientation only.” Open an ordinary link with `target="_blank" rel="noopener noreferrer"` on explicit action. No prefetch, embeds, tracking parameters or case identifiers. Leave the decision form, crop, zoom and scroll intact when users return.

In `static/app.js`, call this helper from `render()`. Update a separate container beside `#mode` when `state.id` changes. Clear it on sample or invalid state. Use the submitted case from `GET /api/state` even if the user has started typing a different location.

```js
function locationLinks(s) {
  if (s?.mode !== 'live' || !Number.isFinite(s.lat) || !Number.isFinite(s.lng)
      || Math.abs(s.lat) > 90 || Math.abs(s.lng) > 180) return null
  const point = [s.lat, s.lng].join(',')
  const maps = options => 'https://www.google.com/maps/@?' +
    new URLSearchParams({api: '1', ...options})
  return {
    point,
    street: maps({map_action: 'pano', viewpoint: point}),
    satellite: maps({map_action: 'map', center: point, zoom: '18', basemap: 'satellite'}),
    earth: 'https://earth.google.com/web/'
  }
}
```

[Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started) need no key. Street View selects a nearby panorama, potentially from a different date or street. If coverage fails, use Satellite or return to the original images. Satellite centers the map without placing a pin.

## 2. Open Earth for 3D context

Use **Copy coordinates** only on request. Show selectable decimal text if clipboard access fails. Open [Google Earth](https://earth.google.com/web/) separately and guide the reviewer to paste into Search, press Enter and tilt the view where 3D is available. This follows [Earth’s documented coordinate search](https://support.google.com/earth/answer/148081). Avoid constructing undocumented Earth camera URLs. Keep Satellite available on unsupported devices.

## 3. Add a local globe only if review is stable

In **More views**, draw a 144 px shaded sphere on Canvas using projected latitude and longitude lines, clipping the rear hemisphere. Rotate once over 600 ms to center an orange crash reticle on a new live case. Stop after settling, cancel stale animation on case change and jump to the final pose for `prefers-reduced-motion: reduce`. Keep the coordinates as accessible text. Use no tiles, third-party scripts or imaginary buildings. Show the 100 m radius as text at globe scale.

## Before handing over

- **Check location semantics.** `state.lat/lng` locate the crash. `current()?.lat/lng` locate the photographer when known. `heading` describes the photo direction. `detections[].box` contains image pixels. None establishes the camera’s GPS point, coverage or recording status. Hide missing photo positions and headings. Preserve valid zero values.
- **Keep evidence independent.** Never scrape, save, upload, analyze or report Google imagery. Preserve source, contributor, date, license and modification details on evidence images and Google Maps attribution on business results. Reviewers still verify the camera and address.
- **Rehearse with two public presets.** Check that links change with the case, survive empty imagery, disappear in sample mode and leave a partially typed proof intact. Test keyboard access and a narrow screen. If time runs short, drop the globe first.
