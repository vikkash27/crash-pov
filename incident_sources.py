"""Public incident and time references, reviewed 13 December 2026.

State codes select a reading list only. The caller must verify the road,
investigating agency, local date and time zone. No queries or requests are sent.
"""
if __package__:
    from .state_directory import DIRECTORY, SOURCE_URL
else:
    from state_directory import DIRECTORY, SOURCE_URL


_NATIONAL = (
    ("NHTSA · FARS", "Fatal crashes only",
     "https://www.nhtsa.gov/crash-data-systems/fatality-analysis-reporting-system",
     "Historical motor vehicle crashes on public trafficways with a death within 30 days. Excludes nonfatal crashes."),
    ("NOAA · Local Climatological Data", "Hourly weather observations",
     "https://www.ncei.noaa.gov/access/search/datasets/local-climatological-data/",
     "Check the station, observation time and time zone. Weather at a station can differ from conditions at the scene."),
)

_BY_STATE = {
    "TX": (
        ("City of Austin · Austin–Travis County", "Traffic incident feed",
         "https://data.austintexas.gov/d/dx9v-zd7x",
         "Updates every five minutes. Publication and status times may differ from the collision time."),
        ("City of Austin", "Crash records",
         "https://data.austintexas.gov/d/y2wy-tgr5",
         "Last ten years within current full-purpose city limits. Records appear at least two weeks after the crash."),
        ("Houston TranStar", "Speed map archive",
         "https://traffic.houstontranstar.org/map_archive/",
         "Speed and travel-time maps every 15 minutes since January 2012. Traffic conditions alone cannot establish a crash."),
        ("Houston Police Department", "Crash reports and dispatch records",
         "https://www.houstontx.gov/police/public-information",
         "Allow 5–8 days for HPD crash reports. Houston Emergency Center keeps 911 audio for six months and dispatch transcripts for one year."),
        ("Texas DOT · CRIS", "Public crash data",
         "https://www.txdot.gov/data-maps/crash-reports-records/crash-data-analysis-statistics.html",
         "Query reported Texas crashes. Public data excludes personal identifiers and may lag recent reports."),
    ),
    "GA": (
        ("Atlanta Police Department", "Crash report access",
         "https://www.atlantapd.org/services/central-records-unit",
         "For reports created by Atlanta police. Online accident reports require purchase."),
        ("Georgia DOT", "Crash dashboard and report requests",
         "https://www.dot.ga.gov/GDOT/Pages/CrashReporting.aspx",
         "Filter five years of public-road crashes by city or county. Individual reports follow a separate request process."),
        ("Georgia DOT · 511GA", "Live traffic only",
         "https://511ga.org/about/faq",
         "511GA says its cameras do not record. The service cannot provide past footage."),
    ),
    "OH": (
        ("Columbus Division of Police", "Police records requests",
         "https://www.columbus.gov/files/sharedassets/city/public-safety/police/publicrecordsoffice.pdf#page=1",
         "The city lists 911 audio, dispatch logs, body camera and dash camera video. Availability depends on what police hold."),
        ("Columbus Division of Police", "Crash report access",
         "https://www.columbus.gov/Services/Public-Safety/Find-a-Police-Report/Find-an-Accident-Report",
         "Columbus police submit electronic reports to the state. Check the investigating agency for an official copy."),
        ("Ohio Department of Public Safety", "Crash report search",
         "https://publicsafety.ohio.gov/what-we-do/crash-reports/crash_report_search",
         "Public-road reports can take up to six weeks to appear. State search copies are unofficial."),
        ("Ohio DOT", "Traffic camera footage requests",
         "https://www.transportation.ohio.gov/about/contact",
         "Select Request Traffic Camera Footage for ODOT roads. Check Coverage promptly for the rolling storage period."),
    ),
    "AZ": (
        ("Phoenix Fire Department", "Incident history",
         "https://mapportal.phoenix.gov/pfd/apps/experiencebuilder/experience/?id=3f9b6783278a4414bc8da056d64d6812",
         "Phoenix, Laveen and Paradise Valley. Filter 30 days by date and type. Data trails by two days and locations are approximate."),
        ("Phoenix Police Department", "Police records requests",
         "https://www.phoenix.gov/administration/departments/police/crime-stats-data/public-records-crime-stats.html",
         "Phoenix police records include crash reports, 911 audio and body camera footage. The portal requires login and fees may apply."),
        ("Arizona Department of Public Safety", "State investigation records",
         "https://www.azdps.gov/services/public-services-portal/records-request",
         "Check state trooper investigations on interstates and state highways. The one-year period covers dispatch and 911 audio only."),
    ),
}


def for_state(code: str) -> list[dict[str, str]]:
    """Return fresh rows with local options first and nationwide checks for all."""
    key = code.strip().upper() if isinstance(code, str) else ""
    state = DIRECTORY.get(key)
    road = (state["name"] + " · Transportation agency" if state else "FHWA · State DOT directory",
            "Road jurisdiction", state["url"] if state else SOURCE_URL,
            "Confirm whether the city, county, state or another operator manages the road. Check Coverage for agency policies.")
    return [dict(agency=agency, kind=kind, url=url, limit=limit)
            for agency, kind, url, limit in (*_BY_STATE.get(key, ()), road, *_NATIONAL)]
