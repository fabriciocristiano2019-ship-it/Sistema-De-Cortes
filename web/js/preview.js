// A prévia 9:16: monta a edição ao vivo a partir da linha do tempo (apresentador
// enquadrado no rosto, cenas com o apresentador num cartão, legendas com a
// palavra falada acesa, selos, carimbos, título, barra de progresso, música abaixando na fala).
// Depois do render, também toca o .mp4 final.
import { S, faixa, duracao } from './store.js';
import { $, el, tempo, clamp, dbParaGanho } from './util.js';

const tela = $('#tela');
let T = 0;
let tocando = false;
let ultimoQuadro = 0;
let modoFinal = false;
let analise = false;
let rotulo = null;
const camadas = { cenas: true, apresentador: true, legendas: true, destaques: true, audio: true };
let aoTempo = () => {};

const base = el('div', { class: 'camada', id: 'camada-base' });
const mainVideo = el('video', { class: 'midia-cheia', muted: true, playsinline: true, preload: 'auto' });
base.append(mainVideo);
const cenaCamada = el('div', { class: 'camada', hidden: true });
const cenaVideo = el('video', { class: 'cena-midia', muted: true, playsinline: true, preload: 'auto' });
const cenaImg = el('img', { class: 'cena-midia', alt: '' });
cenaCamada.append(cenaVideo, cenaImg);
const pip = el('div', { class: 'pip', hidden: true });
// a webcam (ou o cartão) é desenhada a partir do mesmo vídeo: um 2K a 60 quadros aberto duas vezes pesava no PC
const pipTela = el('canvas');
pip.append(pipTela);
let deslocamento = 0;         // segundo do arquivo original em que o corte começa
const fxCamada = el('div', { class: 'camada' });
const legCamada = el('div', { class: 'camada' });
const flash = el('div', { class: 'flash' });
const barra = el('div', { class: 'barra-prog' });
const finalVideo = el('video', { class: 'cena-midia', controls: true, playsinline: true, hidden: true, style: { objectFit: 'contain', background: '#000' } });
const musica = new Audio();
let volumeGeral = 1;          // "Volume da prévia" (Configurações)
export function volume(v) { volumeGeral = clamp(Number(v), 0, 1); finalVideo.volume = volumeGeral; aplicarVolumeMusica(); }
function aplicarVolumeMusica() {
  const db = (S.tl && S.tl.audio && S.tl.audio.musica_db) ?? -16;
  musica.volume = clamp(dbParaGanho(db + 10) * volumeGeral, 0, 1);
}
musica.loop = true;

// Efeitos sonoros da edição: tocam quando a agulha passa por eles, no volume que o render vai usar.
const fxSom = { ctx: null, sons: new Map(), tocando: new Set(), ultimo: 0 };
async function somDoEfeito(url) {
  if (!fxSom.sons.has(url)) {
    fxSom.sons.set(url, fetch(url).then((r) => r.arrayBuffer()).then((b) => fxSom.ctx.decodeAudioData(b)).catch(() => null));
  }
  return fxSom.sons.get(url);
}
const clipesDeEfeito = () => ((faixa('audio') || { clipes: [] }).clipes).filter((c) => c.tipo === 'efeito' && c.midia && c.midia.url);
function calarEfeitos() {
  for (const n of fxSom.tocando) { try { n.stop(); } catch { /* já tinha acabado */ } }
  fxSom.tocando.clear();
}
async function tocarEfeito(c) {
  const buf = await somDoEfeito(c.midia.url);
  if (!buf || !tocando) return;
  const n = fxSom.ctx.createBufferSource();
  const g = fxSom.ctx.createGain();
  g.gain.value = clamp(dbParaGanho((c.previa_db ?? -6) + (c.ganho_db || 0)) * volumeGeral, 0, 1.5);
  n.buffer = buf;
  n.connect(g).connect(fxSom.ctx.destination);
  n.onended = () => fxSom.tocando.delete(n);
  fxSom.tocando.add(n);
  n.start();
}
function efeitosAte(t) {
  if (camadas.audio && t > fxSom.ultimo && t - fxSom.ultimo < 0.5) {
    for (const c of clipesDeEfeito()) if (c.inicio > fxSom.ultimo && c.inicio <= t) tocarEfeito(c);
  }
  fxSom.ultimo = t;
}
const etiqueta = el('div', { class: 'etiqueta-tela', hidden: true }, el('i'), el('span'));
const varredura = el('div', { class: 'varredura', hidden: true });

export function montarPreview({ mudouTempo }) {
  aoTempo = mudouTempo;
  tela.prepend(base, cenaCamada, pip, fxCamada, legCamada, flash, barra, varredura, etiqueta, finalVideo);
  new ResizeObserver(() => desenhar()).observe(tela);
  mainVideo.addEventListener('loadedmetadata', () => { sincronizar(true); desenhar(); });
  for (const ev of ['loadeddata', 'seeked']) mainVideo.addEventListener(ev, () => desenhar());
  $('#play').addEventListener('click', () => (tocando ? pausar() : tocar()));
  $('#scrub').addEventListener('input', (e) => irPara((Number(e.target.value) / 1000) * duracao()));
  document.querySelectorAll('.camadas [data-camada]').forEach((b) => b.addEventListener('click', () => {
    camadas[b.dataset.camada] = !camadas[b.dataset.camada];
    b.setAttribute('aria-pressed', String(camadas[b.dataset.camada]));
    desenhar();
  }));
  requestAnimationFrame(passo);
}

export function carregarFonte(fonte) {
  if (!fonte || !fonte.url) return;
  deslocamento = fonte.deslocamento || 0;
  if (mainVideo.dataset.src !== fonte.url) {
    mainVideo.dataset.src = fonte.url;
    mainVideo.src = fonte.url;
  }
  sincronizar(true);
  $('#vazio').hidden = true;
}

export function carregarMusica() {
  const m = faixa('audio') && faixa('audio').clipes.find((c) => c.tipo === 'musica');
  const url = m && m.midia && m.midia.url;
  if (url && musica.dataset.src !== url) { musica.dataset.src = url; musica.src = url; }
}

export function mostrarFinal(ligar) {
  modoFinal = ligar && !!(S.saida && S.saida.url);
  finalVideo.hidden = !modoFinal;
  if (modoFinal) {
    pausar();
    if (finalVideo.dataset.src !== S.saida.url) { finalVideo.dataset.src = S.saida.url; finalVideo.src = `${S.saida.url}?v=${Date.now()}`; }
  } else finalVideo.pause();
  $('#ver-final').textContent = modoFinal ? 'Voltar à composição' : 'Ver vídeo final';
}

export function marcarAnalise(ligado, texto) {
  analise = ligado;
  varredura.hidden = !ligado;
  rotular(ligado ? texto : null);
}

export function rotular(texto) {
  rotulo = texto;
  etiqueta.hidden = !texto;
  if (texto) etiqueta.querySelector('span').textContent = texto;
}

export const tempoAtual = () => T;

export function irPara(t) {
  T = clamp(t, 0, Math.max(0, duracao()));
  calarEfeitos();
  fxSom.ultimo = T - 0.001;
  sincronizar(true);
  desenhar();
  aoTempo(T);
}

export function tocar() {
  if (!duracao()) return;
  if (T >= duracao() - 0.05) T = 0;
  tocando = true;
  fxSom.ultimo = T - 0.001;
  try {
    fxSom.ctx = fxSom.ctx || new AudioContext();
    fxSom.ctx.resume();
    clipesDeEfeito().forEach((c) => somDoEfeito(c.midia.url));      // já deixa todos prontos
  } catch { /* navegador sem Web Audio: a prévia fica só com voz e trilha */ }
  ultimoQuadro = performance.now();
  $('#play').textContent = '❚❚';
  $('#play').setAttribute('aria-label', 'Pausar');
  sincronizar(true);
}

export function pausar() {
  tocando = false;
  $('#play').textContent = '▶';
  $('#play').setAttribute('aria-label', 'Tocar');
  mainVideo.pause(); cenaVideo.pause(); musica.pause();
  calarEfeitos();
}

function passo(agora) {
  if (tocando) {
    T += (agora - ultimoQuadro) / 1000;
    if (T >= duracao()) { T = duracao(); pausar(); } else if (fxSom.ctx && !S.bruto) efeitosAte(T);
    sincronizar(false);
    desenhar();
    aoTempo(T);
  }
  ultimoQuadro = agora;
  requestAnimationFrame(passo);
}

// ---- conversão de tempo --------------------------------------------------------
function clipeEm(lista, t) {
  for (const c of lista) if (t >= c.inicio && t < c.fim) return c;
  return null;
}

function tempoFonte(t) {
  if (!S.tl || S.bruto) return t;
  const ap = faixa('apresentador');
  if (!ap || !ap.clipes.length) return t;
  const c = clipeEm(ap.clipes, t) || ap.clipes[ap.clipes.length - 1];
  return c.fonte_in + Math.min(t, c.fim) - c.inicio;
}

function sincronizar(forcar) {
  if (!mainVideo.src) return;
  const alvo = tempoFonte(T) + deslocamento;
  const tol = forcar ? 0.04 : 0.3;
  if (Math.abs(mainVideo.currentTime - alvo) > tol && mainVideo.readyState > 0) mainVideo.currentTime = alvo;
  if (tocando && mainVideo.paused) mainVideo.play().catch(() => {});
  mainVideo.muted = !tocando || !camadas.apresentador;
  mainVideo.volume = clamp(dbParaGanho((S.tl && S.tl.audio && S.tl.audio.voz_db) || 0) * volumeGeral, 0, 1);
  aplicarVolumeMusica();
  const cena = S.tl && !S.bruto && faixa('cenas') ? clipeEm(faixa('cenas').clipes, T) : null;
  if (cena && cena.midia && cena.midia.tipo === 'video') {
    const ct = (cena.fonte_in || 0) + (T - cena.inicio);
    if (Math.abs(cenaVideo.currentTime - ct) > (forcar ? 0.05 : 0.35) && cenaVideo.readyState > 0) cenaVideo.currentTime = ct;
    if (tocando && cenaVideo.paused) cenaVideo.play().catch(() => {});
  }
  if (tocando && camadas.audio && musica.src) {
    if (Math.abs(musica.currentTime - (T % (musica.duration || 1e9))) > 0.4) musica.currentTime = T % (musica.duration || 1e9);
    if (musica.paused) musica.play().catch(() => {});
  } else if (!musica.paused) musica.pause();
}

// ---- enquadramento (a mesma conta do render) --------------------------------
function enquadrar(sw, sh, r) {
  const fx = (r[0] + r[2] / 2) * sw;
  const fy = (r[1] + r[3] / 2) * sh;
  if (sw / sh > 9 / 16) {
    const ch = sh; const cw = Math.min(sw, sh * 9 / 16);
    return { cw, ch, cx: clamp(fx - cw / 2, 0, sw - cw), cy: 0 };
  }
  const cw = sw; const ch = Math.min(sh, sw * 16 / 9);
  return { cw, ch, cx: 0, cy: clamp(fy - ch * 0.42, 0, sh - ch) };
}

// a caixa da webcam no bruto (achada pelo sistema) ou, sem ela, um recorte justo no rosto
function caixaWebcam(r, cam) {
  if (cam) return cam;
  const x0 = Math.max(0, r[0] - r[2] * 1.1); const y0 = Math.max(0, r[1] - r[3] * 0.8);
  const x1 = Math.min(1, r[0] + r[2] * 2.1); const y1 = Math.min(1, r[1] + r[3] * 2.1);
  return [x0, y0, x1 - x0, y1 - y0];
}

// o maior recorte com esse aspecto dentro da caixa, centrado no rosto (a mesma conta do render)
function recortePip(sw, sh, r, aspecto, cam) {
  const c = caixaWebcam(r, cam);
  const x = c[0] * sw; const y = c[1] * sh; const l = c[2] * sw; const a = c[3] * sh;
  const fx = (r[0] + r[2] / 2) * sw; const fy = (r[1] + r[3] / 2) * sh;
  let cw; let ch;
  if (l / a > aspecto) { ch = a; cw = a * aspecto; } else { cw = l; ch = l / aspecto; }
  return { cw, ch, cx: clamp(fx - cw / 2, x, x + l - cw), cy: clamp(fy - ch * 0.45, y, y + a - ch) };
}

const fracao = (f, sw, sh) => ({ cx: f[0] * sw, cy: f[1] * sh, cw: f[2] * sw, ch: f[3] * sh });

function posicionar(video, caixaW, caixaH, recorte) {
  const sw = video.videoWidth; const sh = video.videoHeight;
  if (!sw) return;
  const esc = caixaH / recorte.ch;
  const escX = caixaW / recorte.cw;
  const e = Math.max(esc, escX);
  video.style.width = `${sw * e}px`;
  video.style.height = `${sh * e}px`;
  video.style.left = `${-recorte.cx * e}px`;
  video.style.top = `${-recorte.cy * e}px`;
}

// Onde a fatia do jogo está no segundo t: a mesma conta do render (backend/acompanhar.py)
function telaNoTempo(live, t) {
  const c = live.caminho;
  if (!c || !c.length) return live.tela;
  let x = c[0][1];
  for (let k = 1; k < c.length; k += 1) {
    const [t0, x0] = c[k - 1]; const [t1, x1] = c[k];
    if (t >= t1) x = x1;
    else if (t > t0) { const p = (t - t0) / (t1 - t0); x = x0 + (x1 - x0) * p * p * (3 - 2 * p); break; } else break;
  }
  return [x, ...live.tela.slice(1)];
}

// Desenha o recorte da webcam no cartão; ``zoom`` aproxima em volta do rosto, como no render.
function desenharPip(caixaW, caixaH, recorte, rosto, zoom) {
  const sw = mainVideo.videoWidth; const sh = mainVideo.videoHeight;
  if (!sw || mainVideo.readyState < 2) return;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const w = Math.max(2, Math.round(caixaW * dpr)); const h = Math.max(2, Math.round(caixaH * dpr));
  if (pipTela.width !== w || pipTela.height !== h) { pipTela.width = w; pipTela.height = h; }
  const cw = recorte.cw / zoom; const ch = recorte.ch / zoom;
  const fy = (rosto[1] + rosto[3] / 2) * sh;
  const cx = recorte.cx + (recorte.cw - cw) / 2;
  const cy = clamp(fy - ch / 2, recorte.cy, recorte.cy + recorte.ch - ch);
  pipTela.getContext('2d').drawImage(mainVideo, cx, cy, cw, ch, 0, 0, w, h);
}

// ---- desenho ------------------------------------------------------------------
let legChave = '';
let fxChave = '';

function desenhar() {
  const W = tela.clientWidth; const H = tela.clientHeight;
  if (!W) return;
  const tl = S.tl;
  const est = S.meta && S.meta.estilos;
  const rosto = (tl && tl.apresentador && tl.apresentador.rosto) || [0.4, 0.18, 0.2, 0.36];
  const filtro = tl && est ? (est.cores[tl.estilo.cor || 'natural'] || est.cores.natural).css : 'none';
  base.style.filter = filtro === 'none' ? '' : filtro;
  cenaCamada.style.filter = base.style.filter;
  // formato live: webcam em cima (só a webcam) e a tela embaixo
  const live = tl && tl.apresentador && tl.apresentador.layout === 'live' ? tl.apresentador.live : null;
  const camH = live ? live.cam_altura : 0;
  base.style.top = live ? `${camH * 100}%` : '';
  base.style.height = live ? `${(1 - camH) * 100}%` : '';
  if (mainVideo.videoWidth) {
    const sw = mainVideo.videoWidth; const sh = mainVideo.videoHeight;
    posicionar(mainVideo, W, H * (1 - camH), live ? fracao(telaNoTempo(live, T), sw, sh) : enquadrar(sw, sh, rosto));
  }
  base.style.visibility = camadas.apresentador ? 'visible' : 'hidden';
  const pronto = tl && !S.bruto && tl.cortes && tl.cortes.length;
  // zooms
  const fx = pronto ? (faixa('destaques') || { clipes: [] }).clipes : [];
  const cenas = pronto ? (faixa('cenas') || { clipes: [] }).clipes : [];
  const cena = camadas.cenas ? clipeEm(cenas, T) : null;
  const zoom = !cena && fx.find((f) => f.tipo === 'zoom' && T >= f.inicio && T < f.fim);
  const fy = rosto[1] + rosto[3] / 2;
  base.style.transformOrigin = `50% ${Math.round(fy * 100)}%`;
  base.style.transform = zoom && !live ? `scale(${zoom.escala || 1.12})` : '';
  // cena + cartão do apresentador
  cenaCamada.hidden = !cena;
  if (cena) {
    const m = cena.midia || {};
    if (m.tipo === 'video') {
      cenaImg.hidden = true; cenaVideo.hidden = false;
      if (cenaVideo.dataset.src !== m.url) { cenaVideo.dataset.src = m.url; cenaVideo.src = m.url; }
    } else {
      cenaVideo.hidden = true; cenaImg.hidden = false;
      if (cenaImg.dataset.src !== m.url) { cenaImg.dataset.src = m.url; cenaImg.src = m.url; }
      cenaImg.style.transform = `scale(${1 + 0.06 * clamp((T - cena.inicio) / (cena.fim - cena.inicio), 0, 1)})`;
    }
  } else if (!cenaVideo.paused) cenaVideo.pause();
  const lay = est && est.layout;
  const cartao = cena && lay;
  pip.hidden = !(camadas.apresentador && (cartao || live));
  pip.classList.toggle('cam-live', !pip.hidden && !cartao);
  if (!pip.hidden) {
    const cam = tl.apresentador.webcam;
    const sw = mainVideo.videoWidth; const sh = mainVideo.videoHeight;
    if (cartao) {
      const p = lay.pip;
      Object.assign(pip.style, { left: `${p.x * 100}%`, top: `${p.y * 100}%`, width: `${p.w * 100}%`, height: `${p.h * 100}%` });
      if (sw) desenharPip(p.w * W, p.h * H, recortePip(sw, sh, rosto, (p.w * 1080) / (p.h * 1920), cam), rosto, 1);
    } else {
      Object.assign(pip.style, { left: '0', top: '0', width: '100%', height: `${camH * 100}%` });
      if (sw) desenharPip(W, H * camH, fracao(live.cam, sw, sh), rosto, zoom ? zoom.escala || 1.12 : 1);
    }
  }
  // flash nas trocas de cena
  const fl = fx.find((f) => f.tipo === 'flash' && T >= f.inicio && T < f.fim);
  flash.style.opacity = fl ? String(Math.max(0, 0.85 - (T - fl.inicio) * 6)) : '0';
  // barra de progresso
  barra.hidden = !(pronto && tl.estilo.barra_progresso !== false);
  barra.style.width = `${(T / Math.max(0.1, duracao())) * 100}%`;
  desenharLegenda(W, pronto);
  desenharFx(W, H, fx, pronto);
  $('#tempo').textContent = `${tempo(T)} / ${tempo(duracao())}`;
  $('#scrub').value = String(Math.round((T / Math.max(0.1, duracao())) * 1000));
}

function estiloLegenda(W) {
  const est = S.meta.estilos;
  const nome = (S.tl.estilo && S.tl.estilo.legenda) || 'bloco';
  return { st: est.legendas[nome] || est.legendas.bloco, esc: W / 1080, nome };
}

function desenharLegenda(W, pronto) {
  if (!pronto || !camadas.legendas) { legCamada.replaceChildren(); legChave = ''; return; }
  const c = clipeEm(faixa('legendas').clipes, T);
  if (!c) { legCamada.replaceChildren(); legChave = ''; return; }
  const ws = c.palavras && c.palavras.length ? c.palavras : c.texto.split(' ').map((p) => ({ p, i: c.inicio, f: c.fim }));
  let ativa = -1;
  ws.forEach((w, i) => { if (T >= w.i - 0.02) ativa = i; });
  const { st, esc, nome } = estiloLegenda(W);
  const mai = S.tl.estilo.maiusculas !== false;
  const chave = `${c.id}|${ativa}|${nome}|${mai}|${W}|${c.texto}`;
  if (chave === legChave) return;
  const novo = !legChave.startsWith(`${c.id}|`);
  legChave = chave;
  const box = el('div', { class: `leg${novo ? ' pop' : ''}` });
  const fonte = st.fonte.startsWith('Inter') ? '"Inter", sans-serif' : '"Montserrat Black", sans-serif';
  Object.assign(box.style, {
    top: `${S.meta.estilos.layout.legenda_y * 100}%`, fontFamily: fonte, fontWeight: st.fonte.startsWith('Inter') ? 700 : 900,
    fontSize: `${st.tamanho * esc}px`, color: st.cor,
  });
  ws.forEach((w, i) => {
    const s = el('span', { text: mai ? w.p.toUpperCase() : w.p });
    if (st.contorno_px) { s.style.webkitTextStroke = `${st.contorno_px * esc * 2}px ${st.contorno}`; }
    if (st.sombra) s.style.textShadow = `${3 * esc}px ${5 * esc}px 0 rgba(0,0,0,.6)`;
    if (st.modo === 'brilho') s.style.textShadow = `0 0 ${14 * esc}px ${i === ativa ? st.destaque : st.brilho}`;
    if (i === ativa) {
      if (st.modo === 'caixa') { s.style.background = st.destaque; s.style.color = st.destaque_texto; }
      else if (st.modo === 'sublinhado') { s.style.boxShadow = `inset 0 -${10 * esc}px 0 ${st.destaque}`; }
      else s.style.color = st.destaque_texto;
    }
    box.append(s);
  });
  legCamada.replaceChildren(box);
}

function desenharFx(W, H, fx, pronto) {
  if (!pronto || !camadas.destaques) { fxCamada.replaceChildren(); fxChave = ''; return; }
  const ativos = fx.filter((f) => ['titulo', 'gancho', 'selo', 'carimbo'].includes(f.tipo) && T >= f.inicio && T < f.fim);
  const chave = `${ativos.map((f) => `${f.id}:${f.texto}`).join(',')}|${W}`;
  if (chave === fxChave) return;
  fxChave = chave;
  const esc = W / 1080;
  const lay = S.meta.estilos.layout;
  fxCamada.replaceChildren(...ativos.map((f) => {
    if (f.tipo === 'titulo' || f.tipo === 'gancho') {
      const dest = (f.destaque || '').toUpperCase().split(/\s+/);
      return el('div', { class: 'titulo-abertura', style: { top: `${(f.y ?? lay.titulo_y) * 100}%`, fontSize: `${58 * (f.escala || 1) * esc}px` } },
        ...(f.texto || '').split('\n').map((linha) => el('span', {}, ...linha.split(' ').flatMap((p, i) => {
          const limpo = p.replace(/[,.!?:;]/g, '').toUpperCase();
          const n = dest.includes(limpo) && limpo ? el('em', { text: p }) : p;
          return i ? [' ', n] : [n];
        }))));
    }
    if (f.tipo === 'selo') return el('div', { class: 'selo', text: f.texto, style: { top: `${lay.selo_y * 100}%`, background: f.cor || '#ffd23f', fontSize: `${62 * esc}px` } });
    return el('div', { class: 'carimbo', text: f.texto, style: { fontSize: `${190 * esc}px` } });
  }));
}

export function atualizarPreview() {
  if (S.tl && S.tl.fontes && S.tl.fontes.principal) carregarFonte(S.tl.fontes.principal);
  carregarMusica();
  if (T > duracao()) T = duracao();
  desenhar();
}

export const estaTocando = () => tocando;
export const temRotulo = () => rotulo;
