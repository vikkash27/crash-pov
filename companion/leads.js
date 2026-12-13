"use strict";

const byId = id => document.getElementById(id);
const form = byId("planner");
const statusLine = byId("status");
const initialStatus = statusLine.textContent;
const rows = Array.from(document.querySelectorAll("#sources li"), row => ({
  link: row.querySelector("a"),
  text: row.querySelector("p"),
  hint: row.querySelector("p").textContent,
}));
const checks = [...document.querySelectorAll("#criteria input")];

// Keep even the state selector independent of any case or provider API.
const states = "AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC District of Columbia|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming|AS American Samoa|GU Guam|MP Northern Mariana Islands|PR Puerto Rico|VI U.S. Virgin Islands";
for (const item of states.split("|")) {
  byId("state").add(new Option(item.slice(3), item.slice(0, 2)));
}

function progress() {
  const missing = checks.filter(box => !box.checked).map(box => box.value);
  byId("missing").textContent = missing.length
    ? "Still unverified — " + missing.join(", ") + "."
    : "All four checks marked. This lead alone cannot establish that footage exists.";
}

function clearChecks() {
  for (const box of checks) box.checked = false;
  progress();
}

function clearPlan() {
  for (const {link, text, hint} of rows) {
    link.removeAttribute("href");
    text.textContent = hint;
  }
  statusLine.textContent = initialStatus;
  document.querySelector(".searches").classList.remove("ready");
  clearChecks();
}

// Restrict free text to place names. Allow ordinal streets and route numbers
// only in road position, never a house number, phone number or coordinate.
const place = /^[\p{L}]+(?:[ ’'\-][\p{L}]+){0,6}$/u;
const suffix = / (street|st|road|rd|avenue|ave|av|boulevard|blvd|drive|dr|lane|ln|way|parkway|pkwy|pike|court|ct|circle|cir|place|pl|terrace|ter|trail|trl|highway|hwy|freeway|fwy|expressway|expy|square|sq|plaza|bridge|turnpike|loop|pass|path|crossing|route|row|alley|aly|walk)( (n|s|e|w|ne|nw|se|sw))?$/i;
function isRoad(value) {
  if (/^(i|interstate|us|sr|state route|highway|hwy|route|county road)[ -]\d{1,4}$/i.test(value)) return true;
  const named = value.replace(/^((?:[nsew]|north|south|east|west) )?\d{1,3}(st|nd|rd|th) /i, "$1Ordinal ");
  return place.test(named) && (suffix.test(named) || /^(the )?broadway$/i.test(named));
}

function locationField(id, valid, help) {
  const field = byId(id);
  const value = field.value.trim().normalize("NFC").replace(/ +/g, " ").replace(/\.(?= |$)/g, "");
  field.setCustomValidity(!field.required && !value || valid(value) ? "" : help);
  return value;
}

form.addEventListener("input", event => {
  event.target.setCustomValidity("");
  if (event.target.id !== "confirm") byId("confirm").checked = false;
  if (rows[0].link.hasAttribute("href")) clearPlan();
});
form.addEventListener("reset", () => {
  for (const field of form.elements) field.setCustomValidity("");
  clearPlan();
});
form.addEventListener("submit", event => {
  event.preventDefault();
  const roadHint = "Use a public road with its type, such as Main Street, 5th Avenue or I-95. Omit building numbers.";
  const road = locationField("road", isRoad, roadHint);
  const cross = locationField("cross", isRoad, roadHint);
  const city = locationField("city", value => place.test(value), "Enter only the city name, without numbers or contact details.");
  if (!form.reportValidity()) return;
  const day = byId("date").valueAsDate;
  const date = day ? day.toLocaleDateString("en-US", {dateStyle:"medium", timeZone:"UTC"}) : "";
  const terms = [road, cross, city, byId("state").value, date].filter(Boolean).join(" ");
  const searches = [
    ["https://news.google.com/search?q=", terms + " crash"],
    ["https://www.google.com/search?q=", "site:gov " + terms + " crash witnesses"],
    ["https://www.youtube.com/results?search_query=", terms + " crash dashcam"],
    ["https://www.reddit.com/search/?type=posts&q=", terms + " crash"],
  ];
  searches.forEach(([url, query], i) => {
    const {link, text} = rows[i];
    text.textContent = query;
    link.rel = "noopener noreferrer";
    link.referrerPolicy = "no-referrer";
    link.target = "_blank";
    link.href = url + encodeURIComponent(query);
  });
  document.querySelector(".searches").classList.add("ready");
  statusLine.textContent = "Review each query. Opening a link sends the terms shown to that site in a new tab. No search has run here.";
  byId("searchTitle").focus();
});

byId("criteria").addEventListener("change", progress);
byId("restart").addEventListener("click", clearChecks);
progress();
