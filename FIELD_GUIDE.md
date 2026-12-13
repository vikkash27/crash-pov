# Evaluating an accident footage lead

**US prototype · Reviewed 13 December 2026.** Use public practice inputs. A law firm should check the applicable court, jurisdiction, client authorisation, provider terms and security arrangements before a pilot. The prototype runs one shared in-memory case and lacks multi-user separation. Keep it off the public internet.

## Make two separate decisions

1. **Business contact**. Within the 100 m search, check the exact branch, complete postal fields, phone and website or email. A domain or a building number alone can match several tenants. Confirm units and street direction. A missing ZIP stays missing until a source supports it. [USPS address lookup](https://tools.usps.com/zip-code-lookup.htm?byaddress=) helps check postal formatting. It cannot establish who occupies a building.
2. **Visible camera**. Open the unmarked crop and full photo. Check source, licence, photographer, capture date and placement on the premises. Distinguish street furniture from building fixtures. Verify the address against an independent source and explain the link. An image can show a housing without establishing its current condition, custodian, recording, field of view or retention. Leave uncertain suggestions pending.
3. **Operational follow-up**. A reviewer should record incident time and timezone separately in the firm's approved case system, identify the correct custodian and promptly check its current retention policy. Keep the original file, provenance and acquisition record if footage is later lawfully obtained. The report here is a lead sheet. The program sends no preservation letters or records requests. Do not contact anyone during the challenge.

## Nationwide coverage

Coverage → Who manages the road? offers a changeable state index, available even if a live search returns no photos. The [approximate map hint](STATE_HINT.md) uses offline [U.S. Census Bureau 2025 boundaries](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.2025.html). Near boundaries, on inconsistent postal states or without data, choose the state manually. Check neighbouring jurisdictions where relevant. [FHWA's directory](https://fhwaapps.fhwa.dot.gov/foisp/staffnetStateDOT.do) is a starting point. Cities, counties, transit operators, toll authorities and private businesses may run independent systems.

There is no retention value inferred from the state alone. For example, [Ohio DOT schedule 770-2481](https://rims.das.ohio.gov/Schedule/Details/36240) describes three days of rolling storage for available recorded highway-camera video. [Iowa DOT](https://iowadot.gov/travel-tools/iowa-511/traffic-camera-video-requests) describes seven days where recording is supported. [Houston TranStar](https://www.houstontranstar.org/faq/webfaq.aspx), [Austin's traffic service](https://data.austintexas.gov/Transportation-and-Mobility/Traffic-Cameras/b4k4-adkb) and [Georgia 511](https://511ga.org/about/faq) describe monitoring without traffic archives. Recheck each named programme. Do not extend these statements to other cameras in a city.

## Federal reference points for counsel

| Topic | Practical consequence |
|---|---|
| [Civil Rule 37(e)](https://www.law.cornell.edu/rules/frcp/rule_37) | Addresses loss of electronically stored information a party should have preserved for litigation when reasonable steps were missing and the information cannot be restored or replaced. It sets no general retention period for nearby shops. |
| [Civil Rule 45](https://www.law.cornell.edu/rules/frcp/rule_45) | A request to preserve differs from compulsory production. Counsel assesses lawful process, objections and burden for nonparty materials. |
| [Evidence Rule 107](https://www.law.cornell.edu/rules/fre/rule_107), effective December 2024 | A court controls use of illustrative aids. The replay is a generic hypothetical with assumed contact, no case photographs, no measured trajectories and no fault conclusion. It stays outside the report. Other standards can apply to material offered as proof. |
| [Current federal rules](https://www.uscourts.gov/forms-rules/current-rules-practice-procedure) and [October 2026 evidence committee materials](https://www.uscourts.gov/sites/default/files/document/2026-10-evidence-rules-agenda-book.pdf#page=173) | Proposed Evidence Rule 707 on machine-generated material remains a proposal in the materials reviewed. Do not present it as effective law. Verify current rules, local orders and state procedure again before any litigation use. |
| [ABA Formal Opinion 512](https://www.americanbar.org/content/dam/aba/administrative/professional_responsibility/ethics-opinions/aba-formal-opinion-512.pdf) | Guidance for lawyers using generative AI covers competence and confidentiality among other duties. The firm must review vendor access and independently verify outputs. State rules control professional obligations. |

These are selected federal references and operator policies, not a survey of every state's law. This reference is static. To update a programme, verify the operator's current first-party publication and scope, update the source link and reviewed date in `agencies.py`, and rerun the agency tests. Keep unknowns explicit.

## What leaves the machine

The live engine sends the search point to enabled imagery, public record and business services. Coverage checks are separate, user-initiated calls. Map links disclose the selected point to the provider when opened. Street View metadata can locate a panorama for visual inspection. Google imagery is excluded from model analysis and evidence export. External web checks use only an operator-approved independent public storefront. A matched public address can be checked on West Kite when configured. The replay description stays in the browser. Never upload privileged material, private recordings, identities, case notes or access tokens.
