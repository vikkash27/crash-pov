# Sightline viewer · Terms of use and privacy policy

13 December 2026 · Local prototype · Applies to `/immersive`, `/views` and `/replay`

## Terms of use

Sightline includes Google Maps features and content. Your use of these features is subject to the current [Google Terms of Service](https://policies.google.com/terms), [Google Maps End User Additional Terms of Service](https://www.google.com/help/terms_maps/) and [Google Privacy Policy](https://policies.google.com/privacy).

Use the viewer for orientation only. Imagery may be outdated or incomplete. Verify the premises independently. A map or street view cannot establish that a camera operated or recorded an event.

You are responsible for having permission to share the location. Do not enter confidential case details or use the viewer to identify or track individuals. Do not scrape, save, crop, redistribute or analyse Google imagery with a model. Keep all Google Maps and third-party credits visible. Sightline keeps these views out of camera detection, evidence reports and video exports.

## Compare possible camera angles

Open [16th and Mission in San Francisco](http://127.0.0.1:8765/replay?example=mission) or open Replay from a search. Select **Google 3D · Camera preview** and **Place camera**. Click the pavement below the assumed mount, 3–100 m from the search point. Avoid trees and roofs. The preview starts 4 m above the selected surface and aims at the search point, assuming level ground. Adjust the height, turn, tilt and vertical field of view. Switch between A, B and C to compare up to three placements. Changing maps clears them.

**Camera leads** uses numbered pins for source photos containing pending or confirmed proposals. Choose a number to check the photograph, date, source and outlined proposal. Multiple suggestions can share a pin. A confirmed address does not locate the device on the map. Live cases link to the review screen. The San Francisco example uses reduced, [credited public photos](static/mission-photos/CREDITS.md) from a saved walkthrough. All 17 suggestions in its 12 pinned photos remain unverified. Two additional source photos contained no suggestions.

**Overview** shows estimated placements A–C separately. The blue fans sketch direction and horizontal spread at the selected zoom, with a length equal to the distance to the junction. They do not model recording range, obstructions or terrain. Change the aim in the camera preview and return to Overview to compare.

The frame check uses the requested lens angles and map aspect ratio. It cannot test obstructions or confirm where a real camera points. Google may constrain a low viewpoint. Use **Return to position** after moving away. **Compare Street View** asks for the nearest outdoor panorama within 25 m, shows its offset and date when available, and aims toward the search point from the panorama. This picture may come from a different date or side of the street.

When embedded maps are unavailable, **Nearby Street View** opens the search point in Google Maps. The separate road simulation also offers a Street View link for each manually chosen test point. Opening a link shares the selected position with Google. External panoramas can snap to another position without a distance limit.

## Privacy policy

Opening Viewpoints loads Google Maps around the selected location. When unavailable, the zoomable fallback sends the map extent and marker to [OpenStreetMap](https://osmfoundation.org/wiki/Privacy_Policy). © OpenStreetMap contributors. Use public test locations.

**A local session still makes external requests.** If the location is sensitive, leave Google views off.

- **Interactive views.** When you request Google Maps 3D or interactive Street View, your browser connects to Google with the selected coordinates and view settings. Google may receive your IP address, browser information and interactions.
- **Static Street View.** On request, the local server sends coordinates and viewing angles to Google and relays the original image to your browser without caching it. An availability check also sends coordinates to Google.
- **Retention.** The local app holds the active case in memory. The viewer writes no case history to disk. Stop the server to end the session. Google may retain request data under its [privacy policy](https://policies.google.com/privacy). Separate live searches can send the location to [imagery](IMAGERY.md), [address](ADDRESSES.md) and business providers.

For privacy questions, contact the operator who supplied your instance. Keep private details out of public GitHub issues.

## Before sharing or publishing an instance

Operators must provide public terms and a privacy policy for their deployment. Link both in the viewer footer, identify the operator and contact channel, explain any additional logging or sharing, and obtain required consent. Review the applicable [Google Maps Platform terms](https://cloud.google.com/maps-platform/terms) and [service-specific terms](https://cloud.google.com/maps-platform/terms/maps-service-terms).

Keep the full image, logos, copyright notices and provider attribution legible and unobscured. Follow the [Street View Static](https://developers.google.com/maps/documentation/streetview/policies) and [Maps JavaScript](https://developers.google.com/maps/documentation/javascript/policies) display policies. Use separate [restricted keys](https://developers.google.com/maps/api-security-best-practices) for browser and server requests. The browser key is visible to users. Keep server credentials private and monitor usage and charges.
