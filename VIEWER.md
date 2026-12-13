# Sightline viewer · Terms of use and privacy policy

13 December 2026 · Local prototype · Applies to `/immersive` and the map in `/views`

## Terms of use

Sightline includes Google Maps features and content. Your use of these features is subject to the current [Google Terms of Service](https://policies.google.com/terms), [Google Maps End User Additional Terms of Service](https://www.google.com/help/terms_maps/) and [Google Privacy Policy](https://policies.google.com/privacy).

Use the viewer for orientation only. Imagery may be outdated or incomplete. Verify the premises independently. A map or street view cannot establish that a camera operated or recorded an event.

You are responsible for having permission to share the location. Do not enter confidential case details or use the viewer to identify or track individuals. Do not scrape, save, crop, redistribute or analyse Google imagery with a model. Keep all Google Maps and third-party credits visible. Sightline keeps these views out of camera detection, evidence reports and video exports.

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
