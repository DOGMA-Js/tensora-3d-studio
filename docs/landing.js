'use strict';
const all = selector => Array.from(document.querySelectorAll(selector));
const video = document.querySelector('video');
const player = document.querySelector('#player');
const play = document.querySelector('#play');
const expand = document.querySelector('#expand');
const seek = document.querySelector('input[type=range]');
const elapsed = document.querySelector('#elapsed');
const duration = document.querySelector('#duration');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const ko = () => document.documentElement.lang === 'ko';
const inApp = document.body.hasAttribute('data-welcome');
const localeKey = 'gnm-studio.language.v1';
if (inApp) {
  const credits = document.querySelector('#credits');
  const dialog = document.createElement('dialog');
  dialog.setAttribute('aria-labelledby', 'credits-title');
  const close = document.createElement('button');
  close.type = 'button';
  close.dataset.ko = '닫기';
  close.textContent = 'Close';
  credits.querySelector('h2').id = 'credits-title';
  dialog.append(credits, close);
  document.body.append(dialog);
  document.querySelector('a[href="#credits"]').addEventListener('click', event => {
    event.preventDefault();
    dialog.showModal();
  });
  close.addEventListener('click', () => dialog.close());
}
const labels = [
  ...all('[data-ko]').map(node => [node, 'textContent', node.dataset.ko, node.textContent]),
  ...all('[data-alt]').map(node => [node, 'alt', node.dataset.alt, node.alt]),
  ...all('[data-label]').map(node => [node, 'ariaLabel', node.dataset.label, node.ariaLabel])
];

function setLanguage(lang) {
  document.documentElement.lang = lang;
  for (const [node, property, korean, english] of labels) node[property] = ko() ? korean : english;
  for (const button of all('[data-lang]')) button.ariaPressed = String(button.dataset.lang === lang);
  refreshPlayer();
}
for (const button of all('[data-lang]')) {
  button.addEventListener('click', () => {
    setLanguage(button.dataset.lang);
    if (inApp) {
      try { localStorage.setItem(localeKey, button.dataset.lang); } catch {}
    }
  });
}

if (inApp) {
  try { if (localStorage.getItem(localeKey) === 'ko') setLanguage('ko'); } catch {}
}

for (const button of all('[data-view]')) {
  button.addEventListener('click', () => {
    const view = button.dataset.view;
    for (const choice of button.parentElement.querySelectorAll('button')) {
      choice.ariaPressed = String(choice === button);
      const key = choice.dataset.view;
      document.querySelector('[data-image="' + key + '"]').hidden = key !== view;
      const caption = document.getElementById(key);
      if (caption) caption.hidden = key !== view;
    }
  });
}

function clock(seconds) {
  const n = Math.max(0, Math.floor(seconds));
  return Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0');
}
function refreshPlayer() {
  play.classList.toggle('on', !video.paused);
  play.ariaLabel = video.paused ? (ko() ? '재생' : 'Play') : (ko() ? '일시 정지' : 'Pause');
  expand.ariaLabel = document.fullscreenElement
    ? (ko() ? '전체 화면 종료' : 'Exit fullscreen')
    : (ko() ? '전체 화면' : 'Fullscreen');
}
function updateTime() {
  if (Number.isFinite(video.duration)) {
    seek.max = String(video.duration);
    duration.textContent = clock(Math.round(video.duration));
  }
  seek.value = video.currentTime;
  elapsed.textContent = clock(video.currentTime);
  seek.ariaValueText = elapsed.textContent + ' / ' + duration.textContent;
}
function resume() {
  video.play().catch(refreshPlayer);
}
function toggle() {
  if (video.paused) resume();
  else video.pause();
}
function nativeControls() {
  video.controls = true;
  document.querySelector('.controls').hidden = true;
  video.removeEventListener('click', toggle);
}
video.addEventListener('play', refreshPlayer);
video.addEventListener('pause', refreshPlayer);
video.addEventListener('loadedmetadata', updateTime);
video.addEventListener('timeupdate', updateTime);
video.addEventListener('error', nativeControls);
video.addEventListener('click', toggle);
play.addEventListener('click', toggle);
seek.addEventListener('input', () => { video.currentTime = Number(seek.value); });
if (document.fullscreenEnabled) {
  document.addEventListener('fullscreenchange', refreshPlayer);
  expand.addEventListener('click', async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await player.requestFullscreen();
    } catch { nativeControls(); }
  });
} else {
  expand.hidden = true;
}
reduced.addEventListener('change', event => { if (event.matches) video.pause(); });
if (!video.error) {
  video.controls = false;
  document.querySelector('.controls').hidden = false;
  updateTime();
  refreshPlayer();
  if (!reduced.matches) resume();
} else nativeControls();