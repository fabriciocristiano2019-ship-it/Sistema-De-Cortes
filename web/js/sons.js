// Sons do sistema: cliques e passadas enquanto os agentes trabalham na tela.
// Inspirados no vídeo de referência do editor com IA: clique curto e agudo (~2 kHz, 20–30 ms)
// e uma passada leve de ar (~3 kHz, 250–330 ms) quando algo voa pela tela.
// Tudo é gerado na hora pelo navegador (Web Audio): não há arquivo de som para baixar.
// O volume fica em Configurações > Áudio > "Sons do sistema" (0 desliga).

let ctx = null;
let saida = null;
let volumeSons = 0.6;
let calado = false;          // durante o "replay" de uma edição antiga, sem som
const ultimo = {};           // para não empilhar o mesmo som muitas vezes por segundo

function audio() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
    saida = ctx.createGain();
    saida.gain.value = volumeSons;
    saida.connect(ctx.destination);
  }
  if (ctx.state === 'suspended') ctx.resume().catch(() => {});
  return ctx;
}

// O navegador só deixa tocar som depois que a pessoa interage com a página.
export function montarSons() {
  const liberar = () => { audio(); };
  window.addEventListener('pointerdown', liberar, { capture: true });
  window.addEventListener('keydown', liberar, { capture: true });
  // clique em qualquer botão da tela
  document.addEventListener('click', (e) => {
    if (e.target.closest('button, [role="button"], .botao, summary, select, input[type="radio"], input[type="checkbox"]')) tocar('clique');
  }, { capture: true });
}

export function volume(v) {
  volumeSons = Math.max(0, Math.min(1, Number(v)));
  if (saida) saida.gain.value = volumeSons;
}

export function silenciar(sim) { calado = !!sim; }

function pode(nome, intervaloMs) {
  if (calado || volumeSons <= 0 || document.hidden) return false;
  const agora = performance.now();
  if (ultimo[nome] && agora - ultimo[nome] < intervaloMs) return false;
  ultimo[nome] = agora;
  return !!audio() && ctx.state === 'running';
}

function ruido(segundos) {
  const n = Math.max(1, Math.floor(ctx.sampleRate * segundos));
  const buf = ctx.createBuffer(1, n, ctx.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < n; i += 1) d[i] = Math.random() * 2 - 1;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  return src;
}

function envelope(no, t, ataque, pico, solta) {
  const g = ctx.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(pico, t + ataque);
  g.gain.exponentialRampToValueAtTime(0.0001, t + ataque + solta);
  no.connect(g);
  g.connect(saida);
  return g;
}

// clique curto de interface (~2 kHz, 25 ms)
function clique(t, forca = 1) {
  const s = ruido(0.03);
  const f = ctx.createBiquadFilter();
  f.type = 'bandpass'; f.frequency.value = 2100; f.Q.value = 3;
  s.connect(f);
  envelope(f, t, 0.001, 0.55 * forca, 0.025);
  const o = ctx.createOscillator();
  o.type = 'triangle'; o.frequency.setValueAtTime(1900, t); o.frequency.exponentialRampToValueAtTime(900, t + 0.03);
  envelope(o, t, 0.001, 0.12 * forca, 0.03);
  s.start(t); s.stop(t + 0.04); o.start(t); o.stop(t + 0.05);
}

// passada de ar quando algo voa pela tela (~3 kHz, 250–330 ms)
function passada(t, dur = 0.3) {
  dur = Math.max(0.18, Math.min(0.6, dur));
  const s = ruido(dur + 0.05);
  const f = ctx.createBiquadFilter();
  f.type = 'bandpass'; f.Q.value = 1.6;
  f.frequency.setValueAtTime(1400, t);
  f.frequency.exponentialRampToValueAtTime(3400, t + dur * 0.55);
  f.frequency.exponentialRampToValueAtTime(2200, t + dur);
  s.connect(f);
  const g = ctx.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(0.22, t + dur * 0.5);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  f.connect(g); g.connect(saida);
  s.start(t); s.stop(t + dur + 0.05);
}

// "pop" quando um bloco cai na linha do tempo
function pop(t) {
  const o = ctx.createOscillator();
  o.type = 'sine';
  o.frequency.setValueAtTime(620, t); o.frequency.exponentialRampToValueAtTime(240, t + 0.09);
  envelope(o, t, 0.003, 0.35, 0.1);
  o.start(t); o.stop(t + 0.12);
  clique(t, 0.5);
}

// tesoura: dois estalos rápidos e secos
function tesoura(t) {
  clique(t, 1.1);
  clique(t + 0.06, 0.8);
}

// tique bem leve, para as palavras aparecendo na transcrição
function tique(t) {
  const o = ctx.createOscillator();
  o.type = 'square'; o.frequency.value = 3200;
  const f = ctx.createBiquadFilter(); f.type = 'highpass'; f.frequency.value = 2500;
  o.connect(f);
  envelope(f, t, 0.001, 0.035, 0.012);
  o.start(t); o.stop(t + 0.02);
}

// começo da edição: subida curta
function inicio(t) {
  [523.25, 783.99].forEach((hz, i) => {
    const o = ctx.createOscillator(); o.type = 'sine'; o.frequency.value = hz;
    envelope(o, t + i * 0.09, 0.01, 0.16, 0.25);
    o.start(t + i * 0.09); o.stop(t + i * 0.09 + 0.3);
  });
}

// vídeo pronto: acorde curto de "feito"
function pronto(t) {
  [523.25, 659.25, 783.99, 1046.5].forEach((hz, i) => {
    const o = ctx.createOscillator(); o.type = 'sine'; o.frequency.value = hz;
    envelope(o, t + i * 0.07, 0.01, 0.14, 0.6);
    o.start(t + i * 0.07); o.stop(t + i * 0.07 + 0.7);
  });
}

const SONS = { clique: [clique, 40], passada: [passada, 120], pop: [pop, 60], tesoura: [tesoura, 90],
  tique: [tique, 70], inicio: [inicio, 500], pronto: [pronto, 1000] };

// tocar('passada', 0.4) — o segundo valor é a duração (só para a passada)
export function tocar(nome, dur) {
  const s = SONS[nome];
  if (!s || !pode(nome, s[1])) return;
  try { s[0](ctx.currentTime + 0.005, dur); } catch { /* som é enfeite: nunca atrapalha o sistema */ }
}
