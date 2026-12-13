"""Live US commercial candidates for one explicit 100 m search.

Display with Google Maps and any supplied provider attribution. Do not cache,
export, or log rows. "complete" checks field presence and basic syntax only.
Sources:
https://developers.google.com/maps/documentation/places/web-service/policies
https://developers.google.com/maps/documentation/places/web-service/place-types
https://developers.google.com/maps/documentation/places/web-service/reference/rest/v1/places/searchNearby
"""
from concurrent.futures import ThreadPoolExecutor
import logging
import re
from urllib.parse import urlsplit

if __package__:
    from . import places
else:
    import places


# Table A types only. Each request uses the same circle and distance ranking.
_FOOD = tuple("""
    restaurant cafe coffee_shop bakery bar pub deli meal_takeaway meal_delivery
    sandwich_shop ice_cream_shop donut_shop food_court pizza_restaurant
    fast_food_restaurant tea_house night_club
""".split())
_RETAIL_SERVICES = tuple("""
    store supermarket grocery_store convenience_store shopping_mall gas_station
    car_dealer car_repair car_rental car_wash lodging hotel motel pharmacy
    drugstore bank laundry florist gym fitness_center hair_salon hair_care
    barber_shop beauty_salon nail_salon spa dentist doctor medical_clinic
    veterinary_care lawyer real_estate_agency insurance_agency accounting
    corporate_office travel_agency movie_theater storage locksmith
    electronics_store clothing_store department_store liquor_store
    furniture_store hardware_store jewelry_store gift_shop pet_store
""".split())

# Generic POIs, residential buildings, ATMs, transit stops, civic institutions
# and attractions alone don't establish that a commercial operator is present.
_BUSINESS_TYPES = set(_FOOD + _RETAIL_SERVICES).union("""
    general_contractor plumber painter electrician roofing_contractor
    moving_company tailor consultant manufacturer wholesaler supplier
    shipping_service courier_service tour_agency catering_service
    funeral_home child_care_agency pet_care art_gallery art_studio
    bowling_alley casino amusement_park event_venue live_music_venue
    physiotherapist chiropractor massage medical_lab parking_garage
    bed_and_breakfast hostel inn guest_house brewery winery steak_house
    bistro diner market food_delivery confectionery bar_and_grill
""".split())
_SUFFIXES = ("_restaurant", "_store", "_shop", "_hotel", "_salon", "_bar", "_clinic")
_STATES = set("""
    AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN
    MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA
    WV WI WY AS GU MP PR VI
""".split())


def _address(place):
    """Keep the source address, including suites. Avoid relying on locality alone."""
    fields = places.address_fields(place) if place.get("addressComponents") else {}
    raw = (place.get("formattedAddress") or "").strip()
    number = fields.get("street_number") or ""
    street = fields.get("route") or ""
    state = fields.get("administrative_area_level_1") or ""
    zipcode = fields.get("postal_code") or ""
    country = fields.get("country") or "US"
    if (country not in {"US", "USA", "United States", "PR", "GU", "VI", "AS", "MP"}
            or not re.search(r"[0-9]", number) or not street.strip()
            or state not in _STATES or not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", zipcode)):
        return raw, False

    # In NYC, the locality can be missing or differ from the postal city.
    # Prefer the printed city (e.g. Astoria) over the borough (Queens).
    if raw:
        tail = re.search(
            r",\s*([^,]+),\s*([A-Z]{2})\s+([0-9]{5})(?:-[0-9]{4})?"
            r"(?:,\s*(?:USA|US|United States))?$", raw)
        valid = bool(tail and any(c.isalpha() for c in tail[1])
                     and not re.match(r"(?:suite|ste|unit|floor|apt)\s*#?\d", tail[1], re.I)
                     and tail[2] == state and tail[3] == zipcode[:5]
                     and re.search(r"(?<![\w-])" + re.escape(number) + r"\s+[^,\s]",
                                   raw[:tail.start()]))
        return raw, valid

    # Rare responses supply only components. Never infer city from a ZIP or
    # neighborhood, and preserve apartment/suite identifiers if supplied.
    city = fields.get("postal_town") or fields.get("locality")
    if not city and state == "NY":
        city = fields.get("sublocality_level_1")
        if city == "Manhattan":
            city = "New York"
    if not city:
        return "", False
    unit = fields.get("subpremise")
    line = f"{number} {street}" + (f" #{unit}" if unit else "")
    return f"{line}, {city}, {state} {zipcode}", True


def _url(value):
    if not isinstance(value, str) or re.search(r"[\s\x00-\x1f\x7f\\]", value):
        return ""
    try:
        parts = urlsplit(value)
        # Even an empty username can introduce a password. Reading .port also
        # validates the port number, which urlsplit otherwise leaves unchecked.
        if (parts.scheme not in ("http", "https") or parts.username is not None
                or parts.password is not None or parts.netloc.endswith(":") or parts.port == 0):
            return ""
        host = (parts.hostname or "").encode("idna").decode("ascii")
    except ValueError:
        return ""
    if "." not in host or not all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?", label)
                                  for label in host.split(".")):
        return ""
    return value


def _candidate(place):
    status = place.get("businessStatus") or ""
    if status and status not in {"OPERATIONAL", "CLOSED_TEMPORARILY"}:
        return None
    name = ((place.get("displayName") or {}).get("text") or "").strip()
    types = place.get("types") or ()
    if not name or not any(t in _BUSINESS_TYPES or t.endswith(_SUFFIXES) for t in types):
        return None

    address, postal = _address(place)
    phone = (place.get("nationalPhoneNumber") or "").strip()
    digits = re.sub(r"[()\s.-]", "", phone)
    if not re.fullmatch(r"(?:\+?1)?[2-9][0-9]{2}[2-9][0-9]{6}(?:(?:ext|x)[0-9]+)?", digits, re.I):
        phone = ""
    website = _url(place.get("websiteUri"))
    return dict(name=name, address=address, phone=phone, website=website, email="",
                source_url=_url(place.get("googleMapsUri")), status=status,
                attributions=[dict(provider=a.get("provider", ""),
                                   providerUri=_url(a.get("providerUri")))
                              for a in place.get("attributions") or ()],
                complete=bool(postal and phone and website))


class BusinessResults(list):
    """List-compatible rows with a per-lookup flag for failed optional requests."""

    def __init__(self, rows=(), *, partial=False):
        super().__init__(rows)
        self.partial = partial


def lookup(lat, lng):
    """Return fresh rows. The primary failure propagates, unlike optional passes."""
    found = list(places.nearby(lat, lng))
    partial = False
    if len(found) >= 20:
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(places.nearby, lat, lng, group)
                    for group in (_FOOD, _RETAIL_SERVICES)]
            for job in jobs:
                try:
                    found.extend(job.result())
                except Exception:
                    # An optional request cannot invalidate the other pages.
                    partial = True
                    logging.getLogger(__name__).warning(
                        "Supplementary Places request failed. Business coverage is partial.")

    # Keep branches and tenants separate, even with a shared phone or street.
    # Choose a whole source row, never splice contacts across listings.
    rows = {}
    for place in found:
        row = _candidate(place)
        if row is None:
            continue
        key = place.get("id") or row["source_url"] or (row["name"], row["address"])
        if key not in rows or (row["complete"] and not rows[key]["complete"]):
            rows[key] = row
    return BusinessResults(rows.values(), partial=partial)
