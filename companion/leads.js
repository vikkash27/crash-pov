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

// The incident directory can suggest a state, but never edits the planner.
const directoryState=byId("incidentState");
const scope=byId("incidentScope");
const directory=byId("incidentSources");
const retryDirectory=byId("retryDirectory");
const stateNames=new Map(states.split("|").map(item=>[item.slice(0,2),item.slice(3)]));
let requestNumber=0;
let inFlight;
function incidentTiming(){
  const date=byId("date").value, time=byId("incidentTime").value;
  const warning=byId("incidentTiming");
  warning.classList.toggle("specified",Boolean(date&&time));
  if(date&&time){
    warning.textContent="Date and local time entered. Check the time zone and distinguish incident time from publication time.";
  }else{
    const missing=date?"time":time?"date":"date and time";
    warning.textContent="Incident "+missing+" unknown. Confirm the local event time before matching any report or video.";
  }
}
function agencyRecord(source){
  if(!source?.agency || !source.url)return;
  let url;
  try{url=new URL(source.url)}catch{return}
  if(url.protocol!=="https:" || url.username || url.password)return;
  const li=document.createElement("li");
  const link=document.createElement("a");
  link.textContent=source.agency+" ↗";
  link.href=url.href;
  link.target="_blank";
  link.rel="noopener noreferrer nofollow";
  link.referrerPolicy="no-referrer";
  const kind=document.createElement("span");
  kind.textContent=source.kind||"Public record";
  const note=document.createElement("p");
  note.textContent=source.limit||"Verify the jurisdiction and date before relying on this source.";
  li.append(link,kind,note);
  directory.append(li);
}
async function loadDirectory(){
  const code=directoryState.value;
  if(code&&!stateNames.has(code))return;
  const token=++requestNumber;
  inFlight?.abort();
  const request=inFlight=new AbortController();
  const timeout=setTimeout(()=>request.abort(),9000);
  scope.textContent="Loading the local directory…";
  directory.replaceChildren();
  retryDirectory.hidden=true;
  try{
    const path="/api/incident-sources"+(code?"?state="+encodeURIComponent(code):"");
    const response=await fetch(path,{cache:"no-store",redirect:"error",signal:request.signal});
    if(!response.ok)throw Error();
    const result=await response.json();
    if(token!==requestNumber)return;
    if(!Array.isArray(result.states)||!Array.isArray(result.sources)||
       (code&&result.state!==code))throw Error();
    const available=[...new Set(result.states)].filter(key=>stateNames.has(key));
    if(code&&!available.includes(code))available.push(code);
    available.sort((a,b)=>stateNames.get(a).localeCompare(stateNames.get(b)));
    directoryState.replaceChildren(new Option("Use current case",""));
    for(const key of available)directoryState.add(new Option(stateNames.get(key)+" · "+key,key));
    directoryState.value=code;
    const name=stateNames.get(result.state);
    const region=code?name+" · selected manually":name?name+" · approximate state, verify jurisdiction":"State unknown · choose a state to check local sources";
    result.sources.forEach(agencyRecord);
    const count=directory.childElementCount;
    scope.textContent=region+" · "+(count?count+" listed source"+(count===1?"":"s"):"No sources listed for this selection.");
  }catch{
    if(token!==requestNumber)return;
    scope.textContent="The local directory is unavailable. You can still prepare search links below.";
    retryDirectory.hidden=false;
  }finally{
    clearTimeout(timeout);
    if(token===requestNumber)inFlight=null;
  }
}
directoryState.addEventListener("change",()=>{
  clearChecks();
  loadDirectory();
});
retryDirectory.addEventListener("click",loadDirectory);
form.addEventListener("input",event=>{
  if(event.target.id!=="confirm")clearChecks();
  incidentTiming();
});
form.addEventListener("reset",()=>queueMicrotask(incidentTiming));
incidentTiming();
loadDirectory();
