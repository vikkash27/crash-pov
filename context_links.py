"""Build optional external map links for human orientation. No network I/O.

Opening a link shares the point with its provider. These links belong outside
the evidence report. Their existence says nothing about image availability.
"""


def links(lat: float, lng: float) -> list[dict[str, str]]:
    """Return map links in latitude, longitude order for a valid point."""
    if (isinstance(lat, bool) or isinstance(lng, bool)
            or not isinstance(lat, (int, float)) or not isinstance(lng, (int, float))
            or not (-90 <= lat <= 90 and -180 <= lng <= 180)):
        raise ValueError("Invalid coordinates")

    y, x = f"{lat:.6f}", f"{lng:.6f}"
    point = f"{y}%2C{x}"
    google = "https://www.google.com/maps/@?api=1"
    return [
        dict(title="OpenStreetMap",
             url=f"https://www.openstreetmap.org/?mlat={y}&mlon={x}#map=19/{y}/{x}",
             description="Use the pin to check street names and the layout of the junction."),
        dict(title="Google Street View",
             url=f"{google}&map_action=pano&viewpoint={point}",
             description="Check the image date and position. The closest panorama may be on another street."),
        dict(title="Google Maps satellite",
             url=f"{google}&map_action=map&center={point}&zoom=19&basemap=satellite",
             description="Compare road approaches and building outlines from above."),
        dict(title="Mapillary",
             url=f"https://www.mapillary.com/app/?lat={y}&lng={x}&z=17",
             description="Select a green dot to explore street photos where available."),
        dict(title="Panoramax",
             url=f"https://api.panoramax.xyz/?focus=map&map=17/{y}/{x}",
             description="Open a street-photo map without signing in. Check local coverage and each image licence."),
        dict(title="USGS topoView",
             url=f"https://ngmdb.usgs.gov/topoview/viewer/#15/{y}/{x}",
             description="Select the location to compare dated USGS maps of the area."),
    ]
