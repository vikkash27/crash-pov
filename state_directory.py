"""Official starting points for transportation enquiries by postal abbreviation.

These links do not establish camera ownership, recording or retention. Use
DIRECTORY.get(code) and fall back to SOURCE_URL for an unknown jurisdiction.
The FHWA field directory supplies the agency list. For legacy URLs and state
portal links we use the agency's current HTTPS landing page.
"""

SOURCE_URL = "https://fhwaapps.fhwa.dot.gov/foisp/staffnetStateDOT.do"

DIRECTORY = {
    "AL": {"name": "Alabama", "url": "https://www.dot.state.al.us/"},
    "AK": {"name": "Alaska", "url": "https://dot.alaska.gov/"},
    "AZ": {"name": "Arizona", "url": "https://azdot.gov/"},
    "AR": {"name": "Arkansas", "url": "https://www.ardot.gov/"},
    "CA": {"name": "California", "url": "https://dot.ca.gov/"},
    "CO": {"name": "Colorado", "url": "https://www.codot.gov/"},
    "CT": {"name": "Connecticut", "url": "https://portal.ct.gov/dot"},
    "DE": {"name": "Delaware", "url": "https://www.deldot.gov/"},
    "DC": {"name": "District of Columbia", "url": "https://ddot.dc.gov/"},
    "FL": {"name": "Florida", "url": "https://www.fdot.gov/"},
    "GA": {"name": "Georgia", "url": "https://www.dot.ga.gov/"},
    "HI": {"name": "Hawaii", "url": "https://hidot.hawaii.gov/"},
    "ID": {"name": "Idaho", "url": "https://itd.idaho.gov/"},
    "IL": {"name": "Illinois", "url": "https://idot.illinois.gov/"},
    "IN": {"name": "Indiana", "url": "https://www.in.gov/indot/"},
    "IA": {"name": "Iowa", "url": "https://iowadot.gov/"},
    "KS": {"name": "Kansas", "url": "https://ksdot.gov/"},
    "KY": {"name": "Kentucky", "url": "https://transportation.ky.gov/"},
    "LA": {"name": "Louisiana", "url": "https://www.dotd.la.gov/"},
    "ME": {"name": "Maine", "url": "https://www.maine.gov/mdot/"},
    "MD": {"name": "Maryland", "url": "https://mdot.maryland.gov/"},
    "MA": {
        "name": "Massachusetts",
        "url": "https://www.mass.gov/orgs/massachusetts-department-of-transportation",
    },
    "MI": {"name": "Michigan", "url": "https://www.michigan.gov/mdot"},
    "MN": {"name": "Minnesota", "url": "https://www.dot.state.mn.us/"},
    "MS": {"name": "Mississippi", "url": "https://mdot.ms.gov/portal"},
    "MO": {"name": "Missouri", "url": "https://www.modot.org/"},
    "MT": {"name": "Montana", "url": "https://www.mdt.mt.gov/"},
    "NE": {"name": "Nebraska", "url": "https://dot.nebraska.gov/"},
    "NV": {"name": "Nevada", "url": "https://www.dot.nv.gov/home"},
    "NH": {"name": "New Hampshire", "url": "https://www.dot.nh.gov/"},
    "NJ": {"name": "New Jersey", "url": "https://www.nj.gov/transportation/"},
    "NM": {"name": "New Mexico", "url": "https://www.dot.nm.gov/"},
    "NY": {"name": "New York", "url": "https://www.dot.ny.gov/index"},
    "NC": {"name": "North Carolina", "url": "https://www.ncdot.gov/"},
    "ND": {"name": "North Dakota", "url": "https://www.dot.nd.gov/"},
    "OH": {"name": "Ohio", "url": "https://www.transportation.ohio.gov/"},
    "OK": {"name": "Oklahoma", "url": "https://oklahoma.gov/odot.html"},
    "OR": {"name": "Oregon", "url": "https://www.oregon.gov/ODOT/"},
    "PA": {"name": "Pennsylvania", "url": "https://www.pa.gov/agencies/penndot"},
    "RI": {"name": "Rhode Island", "url": "https://www.dot.ri.gov/"},
    "SC": {"name": "South Carolina", "url": "https://www.scdot.org/"},
    "SD": {"name": "South Dakota", "url": "https://dot.sd.gov/"},
    "TN": {"name": "Tennessee", "url": "https://www.tn.gov/tdot.html"},
    "TX": {"name": "Texas", "url": "https://www.txdot.gov/"},
    "UT": {"name": "Utah", "url": "https://www.udot.utah.gov/"},
    "VT": {"name": "Vermont", "url": "https://vtrans.vermont.gov/"},
    "VA": {"name": "Virginia", "url": "https://www.vdot.virginia.gov/"},
    "WA": {"name": "Washington", "url": "https://wsdot.wa.gov/"},
    "WV": {"name": "West Virginia", "url": "https://transportation.wv.gov/"},
    "WI": {"name": "Wisconsin", "url": "https://wisconsindot.gov/"},
    "WY": {"name": "Wyoming", "url": "https://www.dot.state.wy.us/"},
    # Territorial public works departments with verified official sites.
    "GU": {"name": "Guam", "url": "https://dpw.guam.gov/"},
    "MP": {"name": "Northern Mariana Islands", "url": "https://dpw.gov.mp/"},
    "PR": {"name": "Puerto Rico", "url": "https://www.dtop.pr.gov/"},
    "VI": {"name": "U.S. Virgin Islands", "url": "https://dpw.vi.gov/"},
}
