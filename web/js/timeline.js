// A linha do tempo com várias faixas: régua, assuntos, cinco faixas, agulha e zoom.
import { S, faixa, duracao } from './store.js';
import { $, el, tempo, clamp, escala } from './util.js';

const nomes = $('#lt-nomes');
const rolagem = $('#lt-rolagem');
const conteudo = $('#lt-conteudo');
const regua = $('#regua');
const capitulos = $('#capitulos');
const faixasEl = $('#faixas');
const agulhaEl = $('#agulha');
let zoom = 1;
let aoClicar = () => {};
let aoBuscar = () => {};
let marcaCorte = null;

export function montarTimeline({ clicar, buscar }) {
  aoClicar = clicar;
  aoBuscar = buscar;
  nomes.replaceChildren(...S.meta.faixas.map((f) => {
    const ag = { cenas: 'edith', apresentador: 'karen', legendas: 'jocasta', destaques: 'vision', audio: 'veronica' }[f.id];
    return el('div', { '--cor': f.cor }, el('b', {}, el('i'), f.label), el('small', { text: S.meta.agentes[ag].nome }));
  }));
  faixasEl.replaceChildren(...S.meta.faixas.map((f) => el('div', { class: 'faixa', 'data-faixa': f.id, '--cor': f.cor })));
  $('#zoom').addEventListener('input', (e) => { zoom = Number(e.target.value); desenharTimeline(); });
  $('#encaixar').addEventListener('click', () => { zoom = 1; $('#zoom').value = 1; desenharTimeline(); });
  rolagem.addEventListener('wheel', (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    zoom = clamp(zoom * (e.deltaY < 0 ? 1.15 : 0.87), 1, 12);
    $('#zoom').value = zoom;
    desenharTimeline();
  }, { passive: false });
  const buscarEm = (e) => {
    const r = conteudo.getBoundingClientRect();
    const d = duracao();
    if (d) aoBuscar(clamp((e.clientX - r.left) / r.width, 0, 1) * d);
  };
  regua.addEventListener('pointerdown', buscarEm);
  capitulos.addEventListener('pointerdown', buscarEm);
  new ResizeObserver(() => desenharTimeline()).observe(rolagem);
}

const largura = () => Math.max(rolagem.clientWidth, 200) * zoom;
export const pxPorSeg = () => largura() / Math.max(0.1, duracao());
export const posX = (t) => t * pxPorSeg();

// ponto da tela do tempo t numa faixa (usado pelos agentes voando)
export function pontoNaFaixa(faixaId, t, garantirVisivel = true) {
  const x = posX(t);
  if (garantirVisivel && (x < rolagem.scrollLeft + 20 || x > rolagem.scrollLeft + rolagem.clientWidth - 20)) {
    rolagem.scrollLeft = Math.max(0, x - rolagem.clientWidth / 3);
  }
  const lane = faixaId === 'capitulos' ? capitulos : faixasEl.querySelector(`[data-faixa="${faixaId}"]`);
  const r = lane.getBoundingClientRect();
  const c = conteudo.getBoundingClientRect();
  return { x: c.left + x * escala(), y: r.top + r.height / 2 };
}

export function blocoEl(faixaId, id) {
  return faixasEl.querySelector(`[data-faixa="${faixaId}"] [data-id="${CSS.escape(id)}"]`);
}

function passoRegua(pps) {
  for (const p of [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]) if (p * pps >= 64) return p;
  return 1200;
}

function desenharRegua() {
  const d = duracao();
  const pps = pxPorSeg();
  const passo = passoRegua(pps);
  const marcas = [];
  for (let t = 0; t <= d + 1e-6; t += passo) marcas.push(el('span', { style: { left: `${t * pps}px` }, text: tempo(t, passo < 1) }));
  regua.replaceChildren(...marcas);
}

function blocoBase(f, c, extra = {}) {
  const left = posX(c.inicio);
  const w = Math.max(3, posX(c.fim) - left - 1);
  return el('button', {
    type: 'button', class: `bloco ${extra.class || ''}`, 'data-id': c.id, '--cor': f.cor,
    style: { left: `${left}px`, width: `${w}px`, ...(extra.style || {}) },
    title: extra.title || `${c.label || c.texto || ''} (${tempo(c.inicio)}–${tempo(c.fim)})`,
    onclick: (e) => { e.stopPropagation(); aoClicar(f.id, c, e.currentTarget); },
  }, ...(extra.filhos || []));
}

function desenharApresentador(lane, f) {
  if (S.bruto) {
    const pps = pxPorSeg();
    const removidos = [...S.bruto.removidos].sort((a, b) => a[0] - b[0]);
    let t = 0;
    const pedacos = [];
    for (const [a, b] of removidos) { if (a > t) pedacos.push([t, a]); t = Math.max(t, b); }
    if (t < S.bruto.duracao) pedacos.push([t, S.bruto.duracao]);
    lane.replaceChildren(...pedacos.map(([a, b], i) => el('div', {
      class: 'bloco bruto', 'data-id': `raw${i}`, style: { left: `${a * pps}px`, width: `${Math.max(2, (b - a) * pps - 1)}px` },
    }, i === 0 ? 'vídeo bruto' : '')));
    if (marcaCorte) lane.append(el('div', { class: 'corte-marca', style: { left: `${marcaCorte[0] * pps}px`, width: `${Math.max(3, (marcaCorte[1] - marcaCorte[0]) * pps)}px` } }));
    return;
  }
  const cenas = (faixa('cenas') || { clipes: [] }).clipes;
  lane.replaceChildren(...f.clipes.map((c, i) => blocoBase(f, c, {
    title: `Apresentador: ${tempo(c.inicio)}–${tempo(c.fim)} (do bruto ${tempo(c.fonte_in)})`,
    filhos: [i === 0 ? 'Apresentador' : ''],
  })));
  for (const c of cenas) {
    lane.append(el('div', { class: 'corte-marca', title: 'Apresentador no cartão (cena na tela)',
      style: { left: `${posX(c.inicio)}px`, width: `${Math.max(3, posX(c.fim) - posX(c.inicio))}px`, background: 'rgba(155,123,255,.28)', border: '1px solid #9b7bff', top: '24px', height: '4px' } }));
  }
}

function ondaCanvas(picos, durOnda, mapa, cor, alto) {
  const w = Math.max(10, Math.round(largura()));
  const cv = el('canvas', { class: 'onda-faixa', width: w, height: alto });
  const g = cv.getContext('2d');
  g.fillStyle = cor;
  const d = duracao();
  for (let x = 0; x < w; x += 2) {
    const tOut = (x / w) * d;
    const tSrc = mapa ? mapa(tOut) : tOut;
    if (tSrc === null) continue;
    const i = Math.floor((tSrc / durOnda) * picos.length);
    const v = (picos[Math.min(picos.length - 1, Math.max(0, i))] || 0) / 100;
    const h = Math.max(1, v * (alto - 4));
    g.fillRect(x, (alto - h) / 2, 1.4, h);
  }
  return cv;
}

function mapaSaidaParaFonte() {
  const cortes = (S.tl && S.tl.cortes) || [];
  if (!cortes.length) return (t) => t;
  const inicios = [];
  let acc = 0;
  for (const [a, b] of cortes) { inicios.push(acc); acc += b - a; }
  return (t) => {
    for (let k = 0; k < cortes.length; k++) {
      const [a, b] = cortes[k];
      if (t >= inicios[k] && t <= inicios[k] + (b - a)) return a + (t - inicios[k]);
    }
    return null;
  };
}

function desenharAudio(lane, f) {
  const filhos = [];
  const voz = S.tl && S.tl.ondas && S.tl.ondas.voz;
  if (voz && voz.picos && !S.bruto) filhos.push(ondaCanvas(voz.picos, voz.duracao, mapaSaidaParaFonte(), 'rgba(61,220,151,.55)', 34));
  for (const c of f.clipes.filter((x) => x.tipo === 'efeito')) {
    filhos.push(blocoBase(f, c, { class: `efeito som-${String(c.som).split('-')[0]}`, filhos: [c.label || 'efeito'],
      title: `Efeito sonoro: ${c.label || ''} (${tempo(c.inicio)})` }));
  }
  for (const c of f.clipes.filter((x) => x.tipo !== 'efeito')) {
    const b = blocoBase(f, c, { class: 'musica', filhos: [`♪ ${c.label || 'trilha'}`], style: { top: '20px', height: '15px', lineHeight: '15px', opacity: 0.92 } });
    filhos.push(b);
    const duck = (S.tl.audio && S.tl.audio.ducking_trechos) || [];
    if (S.tl.audio && S.tl.audio.ducking !== false) {
      for (const [a, z] of duck) {
        filhos.push(el('div', { class: 'corte-marca', title: 'A trilha abaixa na fala', style: {
          left: `${posX(a)}px`, width: `${Math.max(2, posX(z) - posX(a))}px`, top: '20px', height: '15px',
          background: 'rgba(0,0,0,.28)', border: 0, pointerEvents: 'none' } }));
      }
    }
  }
  lane.replaceChildren(...filhos);
}

export function desenharTimeline() {
  conteudo.style.width = `${largura()}px`;
  desenharRegua();
  if (!S.tl) {
    faixasEl.querySelectorAll('.faixa').forEach((l) => l.replaceChildren());
    capitulos.replaceChildren();
    $('#lt-tempo').textContent = '';
    return;
  }
  const d = duracao();
  $('#lt-titulo').textContent = `Linha do tempo · ${S.tl.projeto.nome || ''}`.trim();
  $('#lt-tempo').textContent = S.bruto ? `bruto ${tempo(d)}` : `${tempo(d)} · 1080×1920 · 30 fps`;
  capitulos.replaceChildren(...(S.bruto ? [] : S.tl.roteiro.secoes.map((s) => el('div', {
    class: 'capitulo', 'data-id': s.id, title: s.resumo || s.titulo,
    style: { left: `${posX(s.inicio)}px`, width: `${Math.max(8, posX(s.fim) - posX(s.inicio) - 2)}px` },
  }, s.titulo))));
  for (const f of S.tl.faixas) {
    const lane = faixasEl.querySelector(`[data-faixa="${f.id}"]`);
    if (!lane) continue;
    if (f.id === 'apresentador') { desenharApresentador(lane, f); continue; }
    if (f.id === 'audio') { desenharAudio(lane, f); continue; }
    if (S.bruto) { lane.replaceChildren(); continue; }
    lane.replaceChildren(...f.clipes.map((c) => {
      if (f.id === 'cenas') {
        return blocoBase(f, c, { filhos: [c.midia && c.midia.thumb ? el('img', { class: 'thumb', src: c.midia.thumb, alt: '' }) : '', c.label || 'cena'] });
      }
      if (f.id === 'legendas') return blocoBase(f, c, { class: 'legenda', filhos: [c.texto] });
      return blocoBase(f, c, { class: `fx-${c.tipo}`, filhos: [c.tipo === 'flash' ? '' : (c.texto || c.label || c.tipo).replace('\n', ' ')] });
    }));
  }
  if (selecionado) marcarSelecionado(selecionado.faixa, selecionado.id);
}

let selecionado = null;
export function marcarSelecionado(faixaId, id) {
  selecionado = faixaId ? { faixa: faixaId, id } : null;
  faixasEl.querySelectorAll('.bloco[aria-selected]').forEach((b) => b.removeAttribute('aria-selected'));
  if (selecionado) { const b = blocoEl(faixaId, id); if (b) b.setAttribute('aria-selected', 'true'); }
}

export function realcarBloco(faixaId, id, classe = 'solto') {
  const b = blocoEl(faixaId, id);
  if (!b) return;
  b.classList.remove(classe);
  void b.offsetWidth;
  b.classList.add(classe);
}

export function mostrarCorte(intervalo) {
  marcaCorte = intervalo;
  const lane = faixasEl.querySelector('[data-faixa="apresentador"]');
  if (lane && S.tl) desenharApresentador(lane, faixa('apresentador'));
}

export function moverAgulha(t) {
  const d = duracao();
  agulhaEl.style.transform = `translateX(${d ? posX(clamp(t, 0, d)) : 0}px)`;
}
