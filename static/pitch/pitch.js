'use strict';
const $ = sel => document.querySelector(sel);
const slides = [...document.querySelectorAll('section')];
const films = [...document.querySelectorAll('[data-animation]')];
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const last = slides.length - 1;
const total = slides.reduce((sum, slide) => sum + Number(slide.dataset.sec), 0);
let current = -1;
let auto = false;
let timer;
let touch;
let silent = reduced.matches;
function setFilm(img, moving) {
  const button = img.closest('figure').querySelector('button');
  const url = moving ? img.dataset.animation : img.dataset.still;
  if (url !== img.getAttribute('src')) img.src = url;
  button.setAttribute('aria-pressed',String(moving));
  button.textContent = moving ? 'Show still' : 'Play clip';
}
films.forEach(img => {
  img.dataset.still = img.getAttribute('src');
  const button = img.closest('figure').querySelector('button');
  button.onclick = () => {
    stop();
    silent = button.getAttribute('aria-pressed') === 'true';
    setFilm(img,!silent);
  };
  img.onerror = () => {
    if (img.getAttribute('src') === img.dataset.animation) {
      setFilm(img,false);
      button.hidden = true;
    }
  };
});
function syncFilms() {
  films.forEach(img => setFilm(img,!document.hidden && !silent && slides[current].contains(img)));
}
reduced.addEventListener('change', () => {
  silent = reduced.matches;
  syncFilms();
});
const steps = slides.map((slide, i) => {
  slide.setAttribute('aria-roledescription','slide');
  const step = document.createElement('button');
  step.title = (i+1) + '. ' + slide.dataset.name;
  step.setAttribute('aria-label',step.title);
  step.style.setProperty('--time', slide.dataset.sec + 's');
  step.onclick = () => jump(i);
  $('nav').append(step);
  return step;
});
function playLabel() {
  const seconds = current === last ? total : slides.slice(current).reduce((sum,s) => sum + Number(s.dataset.sec),0);
  $('#play span').textContent = auto ? 'Pause' : (current === last ? 'Replay' : 'Play ' + seconds + 's');
  $('#play').setAttribute('aria-label', auto ? 'Pause presentation' : (current === last ? 'Replay presentation' : 'Play '+seconds+' seconds'));
  $('#play').setAttribute('aria-pressed',String(auto));
}
function stop() {
  clearTimeout(timer);
  auto = false;
  steps[current].classList.remove('running');
  playLabel();
}
function show(i) {
  current = Math.max(0,Math.min(last,i));
  const s = slides[current];
  slides.forEach((el,n) => {
    const on = n === current;
    el.classList.toggle('active',on);
    el.inert = !on;
    if (on) steps[n].setAttribute('aria-current','step');
    else steps[n].removeAttribute('aria-current');
    steps[n].classList.toggle('past',n < current);
    steps[n].classList.toggle('running',on && auto);
  });
  syncFilms();
  $('#prev').disabled = !current;
  $('#next').setAttribute('aria-label',current === last ? 'Restart presentation' : 'Next slide');
  $('#next').title = current === last ? 'Return to start' : 'Next slide (→ or Space)';
  $('#next path').setAttribute('d',current === last ? 'M4 4v6h6M4 10a8 8 0 1 1 1 7' : 'M4 12h16m-7-7 7 7-7 7');
  $('#counter').textContent = String(current+1).padStart(2,'0') + ' / ' + String(slides.length).padStart(2,'0');
  $('#chapter').textContent = s.dataset.name;
  $('#script p').textContent = s.querySelector('template').content.textContent;
  $('#timing').textContent = s.dataset.sec + ' seconds';
  playLabel();
  if (auto) timer = setTimeout(() => current === last ? stop() : show(current+1),Number(s.dataset.sec)*1000);
  if (location.hash || current) history.replaceState(null,'','#'+(current+1));
}
function jump(i) {
  stop();
  show(i);
}
function togglePlay() {
  if (auto) return stop();
  auto = true;
  show(current === last ? 0 : current);
}
function toggleNotes() {
  $('#script').hidden = !$('#script').hidden;
  $('#notes').setAttribute('aria-pressed',String(!$('#script').hidden));
}
const full = $('#full');
full.hidden = !document.fullscreenEnabled;
async function fullscreen() {
  if (!document.fullscreenEnabled) return;
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {full.hidden = true;}
}
document.onfullscreenchange = () => {
  full.setAttribute('aria-pressed',String(!!document.fullscreenElement));
  full.setAttribute('aria-label',document.fullscreenElement ? 'Exit fullscreen' : 'Fullscreen');
};
$('#prev').onclick = () => jump(current-1);
$('#next').onclick = () => jump(current === last ? 0 : current+1);
$('#play').onclick = togglePlay;
$('#notes').onclick = toggleNotes;
$('#dismiss').onclick = () => { toggleNotes(); $('#notes').focus(); };
full.onclick = fullscreen;
document.addEventListener('keydown',event => {
  if (event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.key === ' ' && event.target.closest('button,a') && event.target.matches(':focus-visible')) return;
  switch(event.key.toLowerCase()) {
    case ' ': case 'arrowright': case 'pagedown': jump(current+1); break;
    case 'arrowleft': case 'pageup': jump(current-1); break;
    case 'home': jump(0); break;
    case 'end': jump(last); break;
    case 'f': fullscreen(); break;
    case 'p': togglePlay(); break;
    case 'n': toggleNotes(); break;
    case 'escape': if (!$('#script').hidden) toggleNotes(); else stop(); break;
    default: return;
  }
  event.preventDefault();
});
document.addEventListener('visibilitychange',() => {
  if (document.hidden) stop();
  syncFilms();
});
$('main').addEventListener('touchstart',e => {touch = e.touches.length === 1 ? e.touches[0] : null;},{passive:true});
$('main').addEventListener('touchend',e => {
  if (!touch) return;
  const dx = e.changedTouches[0].clientX - touch.clientX;
  const dy = e.changedTouches[0].clientY - touch.clientY;
  if (Math.abs(dx) > Math.max(40,Math.abs(dy)*1.4)) jump(current - Math.sign(dx));
  touch = null;
},{passive:true});
const indexFromHash = () => (parseInt(location.hash.slice(1),10)||1)-1;
window.onhashchange = () => jump(indexFromHash());
show(indexFromHash());
