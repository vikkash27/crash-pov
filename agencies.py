"""Agency-specific leads for the operator to verify. No calls, deadlines or case data."""
import public_sources
from state_directory import DIRECTORY, SOURCE_URL
from state_hint import suggest

REVIEWED = "2026-12-13"
# Policy statements are scoped to named systems. A state is an index, never a finding.
NOTES = {
    "TX": [
        ("Austin Transportation and Public Works", "Daily traffic monitoring is live only. The city says it does not retain this video.",
         "https://data.austintexas.gov/Transportation-and-Mobility/Traffic-Cameras/b4k4-adkb"),
        ("Houston TranStar", "The agency says these traffic cameras record no video and save no stills.",
         "https://www.houstontranstar.org/faq/webfaq.aspx"),
    ],
    "AZ": [
        ("Arizona DOT", "In 2016 ADOT described its traffic images as unrecorded. Verify current practice with the operator.",
         "https://azdot.gov/blog-article/new-hi-def-cameras-give-motorists-better-picture-traffic"),
    ],
    "GA": [
        ("Georgia DOT · 511", "The state service says its cameras do not record and cannot supply footage.",
         "https://511ga.org/about/faq"),
        ("Atlanta DOT", "The city describes real-time monitoring. Recording and retention remain unverified.",
         "https://atldot.atlantaga.gov/newsroom/atldot-opens-integrated-command-center-to-monitor-traffic/"),
    ],
    "OH": [
        ("Ohio DOT · Highway cameras", "Check promptly. Schedule 770-2481 describes a rolling three days for recorded highway video, subject to equipment and network availability.",
         "https://rims.das.ohio.gov/Schedule/Details/36240"),
        ("City of Columbus", "The city directs records enquiries to the department holding them. Municipal traffic-video retention remains unverified.",
         "https://www.columbus.gov/Government/Columbus-City-Attorney/Public-Records-Requests"),
    ],
}


def options(state):
    """Expose a tentative state and agency references, never the actual input."""
    code = suggest(state.get("lat"), state.get("lng")) if state.get("mode") == "live" else ""
    # Multiple postal states or disagreement are reasons to ask the reviewer.
    postal_states = set(public_sources._states(state))
    if postal_states and postal_states != {code}:
        code = ""
    entries = {key: dict(value, policies=[]) for key, value in DIRECTORY.items()}
    for key, rows in NOTES.items():
        for agency, policy, link in rows:
            entries[key]["policies"].append(dict(agency=agency, text=policy, url=link))
    for key, source in public_sources._SOURCES.items():
        entries[key]["policies"].append(dict(agency=source["agency"], text=source["retention"],
                                              url=source["policy_url"]))
    return {"states": entries, "suggestion": code, "reviewed": REVIEWED, "directory": SOURCE_URL}
