// Coluna da esquerda (pipeline, código, terminal) e da direita (áudio, estilo, exportação).
import { S, faixa } from './store.js';
import { $, $$, el, tempo, sleep, blocoPostagem } from './util.js';
import { api } from './api.js';

const ESTADOS = { aguardando: 'aguardando', processando: 'processando', concluido: 'concluído', erro: 'erro', parado: 'parado' };
const codigoCache = {};

// ---- pipeline ---------------------------------------------------------------
export function montarPipeline() {
  $('#etapas').replaceChildren(...S.meta.etapas.map((e, i) => {
    const ag = S.meta.agentes[e.agente];
    const li = el('li', { class: 'etapa', 'data-etapa': e.id, '--cor': ag.cor, 'aria-expanded': 'false' },
      el('button', { type: 'button', onclick: () => li.setAttribute('aria-expanded', li.getAttribute('aria-expanded') === 'true' ? 'false' : 'true') },
        el('span', { class: 'n', text: String(i + 1).padStart(2, '0') }), el('span', { class: 'ponto' }),
        el('span', { class: 'nome', text: e.titulo, title: `${e.titulo} — ${ag.nome}` }), el('span', { class: 'pilula', text: 'aguardando' })),
      el('div', { class: 'detalhes' }));
    return li;
  }));
  $$('.abas [data-aba]').forEach((b) => b.addEventListener('click', () => abrirAba(b.dataset.aba)));
}

export function abrirAba(aba) {
  $$('.abas [data-aba]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.aba === aba)));
  $$('.aba-corpo').forEach((c) => { c.hidden = c.dataset.aba !== aba; });
}

export const linhaEtapa = (id) => $(`.etapa[data-etapa="${id}"]`);

export function atualizarEtapas() {
  for (const e of S.meta.etapas) {
    const li = linhaEtapa(e.id);
    const st = (S.etapas[e.id] && S.etapas[e.id].estado) || 'aguardando';
    li.dataset.estado = st;
    const seg = S.etapas[e.id] && S.etapas[e.id].segundos;
    li.querySelector('.pilula').textContent = ESTADOS[st] + (st === 'concluido' && seg ? ` · ${seg}s` : '');
    li.querySelector('.detalhes').replaceChildren(...detalhes(e.id));
  }
}

function detalhes(id) {
  const tl = S.tl;
  const st = S.etapas[id] || {};
  const out = [];
  if (st.detalhe) out.push(el('div', { text: st.detalhe }));
  if (!tl) return out;
  if (id === 'audio' && S.palavras.length) out.push(el('div', { text: `“${S.palavras.slice(0, 26).map((w) => w.p).join(' ')}…”` }));
  if (id === 'roteiro' && tl.roteiro.secoes.length) out.push(el('ul', {}, ...tl.roteiro.secoes.map((s) => el('li', { text: `${s.titulo} (${tempo(s.inicio, false)})` }))));
  if (id === 'cenas') {
    const c = (faixa('cenas') || { clipes: [] }).clipes;
    if (c.length) out.push(el('div', { class: 'miniaturas' }, ...c.map((x) => el('img', { src: x.midia && x.midia.thumb, alt: x.label, title: x.label }))));
  }
  if (id === 'trilha' && S.mixagem) out.push(el('div', { text: `Voz ${S.mixagem.voz_lufs != null ? S.mixagem.voz_lufs.toFixed(1) + ' LUFS' : '–'}, trilha ${S.mixagem.musica_db} dB` }));
  if (id === 'legendas') { const n = (faixa('legendas') || { clipes: [] }).clipes.length; if (n) out.push(el('div', { text: `${n} blocos de legenda` })); }
  if (id === 'render' && S.saida) out.push(el('a', { href: S.saida.url, target: '_blank', text: S.saida.nome || 'abrir vídeo' }));
  return out;
}

// ---- painel de código: o agente "escreve" o código da etapa --------------------
const PALAVRAS = new Set('def return import from for in if elif else while with as try except raise not and or None True False class lambda continue break yield pass global'.split(' '));
function realcar(linha) {
  const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  let out = '';
  const re = /(#.*$)|("[^"]*"|'[^']*')|([A-Za-z_][A-Za-z0-9_]*)|([^#"'A-Za-z_]+)/g;
  let m;
  while ((m = re.exec(linha))) {
    if (m[1]) out += `<span class="cm">${esc(m[1])}</span>`;
    else if (m[2]) out += `<span class="st">${esc(m[2])}</span>`;
    else if (m[3]) {
      const prox = linha[re.lastIndex];
      out += PALAVRAS.has(m[3]) ? `<span class="kw">${m[3]}</span>` : prox === '(' ? `<span class="fn">${m[3]}</span>` : esc(m[3]);
    } else out += esc(m[4]);
  }
  return out;
}

let digitando = 0;
export async function digitarCodigo(etapa, rapidez = 1) {
  const minha = ++digitando;
  if (!codigoCache[etapa]) codigoCache[etapa] = await api.codigo(etapa).catch(() => ({ arquivo: '', codigo: '' }));
  const { arquivo, codigo } = codigoCache[etapa];
  $('#arquivo-codigo').textContent = arquivo;
  const linhas = codigo.split('\n');
  const inicio = Math.max(0, linhas.findIndex((l) => l.startsWith('def executar')));
  const ordem = [...linhas.slice(inicio), ...linhas.slice(0, inicio)];
  const alvo = $('#codigo code');
  const html = [];
  const cursor = '<span class="cursor"></span>';
  for (let i = 0; i < ordem.length; i++) {
    if (minha !== digitando) return;
    html.push(`<span class="ln">${(inicio + i) % linhas.length + 1}</span>${realcar(ordem[i])}`);
    if (i < 28) {
      alvo.innerHTML = html.join('\n') + cursor;
      $('#codigo').scrollTop = $('#codigo').scrollHeight;
      await sleep((14 + ordem[i].length * 0.9) / rapidez);
    }
  }
  alvo.innerHTML = html.join('\n');
  $('#codigo').scrollTop = 0;
}

// ---- terminal -----------------------------------------------------------------
let linhaRender = null;
export function logTerminal(ev) {
  const t = $('#terminal');
  if (ev.nivel === 'detalhe') return;
  const ag = ev.agente && S.meta.agentes[ev.agente];
  const linha = el('div', { class: ev.nivel || '' }, ag ? el('span', { class: 'ag', style: { color: ag.cor }, text: `${ag.nome} ` }) : '', ev.texto);
  t.append(linha);
  while (t.childElementCount > 400) t.firstChild.remove();
  t.scrollTop = t.scrollHeight;
}

export function progressoTerminal(r) {
  const t = $('#terminal');
  if (!linhaRender || !linhaRender.isConnected) { linhaRender = el('div', { class: 'render-linha' }); t.append(linhaRender); }
  linhaRender.textContent = `H.E.R.B.I.E. ${r.fase}: quadro ${r.quadro.toLocaleString('pt-BR')} / ${r.quadros.toLocaleString('pt-BR')}${r.velocidade ? ` · ${r.velocidade}×` : ''}`;
  t.scrollTop = t.scrollHeight;
  if (r.fase === 'Pronto') linhaRender = null;
}

// ---- coluna da direita ---------------------------------------------------------
let ondaRevelada = { voz: 1, musica: 1 };
export function revelarOnda(qual) { ondaRevelada[qual] = 0; }

export function desenharOnda(agulha = 0) {
  const cv = $('#onda');
  const w = cv.clientWidth; const h = cv.clientHeight;
  if (cv.width !== w * 2) { cv.width = w * 2; cv.height = h * 2; }
  const g = cv.getContext('2d');
  g.setTransform(2, 0, 0, 2, 0, 0);
  g.clearRect(0, 0, w, h);
  const ondas = (S.tl && S.tl.ondas) || {};
  const faixas = [['voz', '#3ddc97', 0], ['musica', '#ff9f43', h / 2]];
  for (const [qual, cor, y0] of faixas) {
    const o = ondas[qual];
    g.fillStyle = 'rgba(255,255,255,.04)';
    g.fillRect(0, y0 + 2, w, h / 2 - 4);
    if (!o || !o.picos || !o.picos.length) continue;
    ondaRevelada[qual] = Math.min(1, ondaRevelada[qual] + 0.035);
    const ate = w * ondaRevelada[qual];
    g.fillStyle = cor;
    for (let x = 0; x < ate; x += 2) {
      const v = (o.picos[Math.floor((x / w) * o.picos.length)] || 0) / 100;
      const hh = Math.max(1, v * (h / 2 - 8));
      g.fillRect(x, y0 + h / 4 - hh / 2, 1.3, hh);
    }
    g.fillStyle = 'rgba(236,238,251,.5)';
    g.font = '10px Inter, sans-serif';
    g.fillText(qual === 'voz' ? 'voz' : 'trilha', 6, y0 + 12);
  }
  if (S.tl && S.tl.projeto.duracao) {
    g.fillStyle = '#ff4d6d';
    g.fillRect((agulha / S.tl.projeto.duracao) * w, 0, 1.5, h);
  }
  return ondaRevelada.voz < 1 || ondaRevelada.musica < 1;
}

// Som do vídeo: medidores em pé, como os de uma mesa de som. Cada canal acende os quadradinhos de
// baixo para cima (verde, amarelo, vermelho no topo) e segura o pico por um instante.
const CANAIS = [['VOZ', 'L'], ['VOZ', 'R'], ['TRILHA', 'L'], ['TRILHA', 'R'], ['EFEITOS', ''], ['MASTER', 'L'], ['MASTER', 'R']];
const medidor = CANAIS.map(() => ({ v: 0, pico: 0, segura: 0 }));
let ultimoQuadro = 0;
export function desenharModulacao(t = 0, tocando = true) {
  const cv = $('#modulacao');
  if (!cv) return;
  const w = cv.clientWidth; const h = cv.clientHeight;
  if (!w) return;
  if (cv.width !== w * 2) { cv.width = w * 2; cv.height = h * 2; }
  const g = cv.getContext('2d');
  g.setTransform(2, 0, 0, 2, 0, 0);
  g.clearRect(0, 0, w, h);
  const ondas = (S.tl && S.tl.ondas) || {};
  const dur = (S.tl && S.tl.projeto && S.tl.projeto.duracao) || 0;
  const amostra = (qual, tt) => {
    const o = ondas[qual];
    if (!o || !o.picos || !o.picos.length || !dur) return 0;
    const i = Math.floor(Math.max(0, Math.min(0.999, tt / dur)) * o.picos.length);
    return (o.picos[i] || 0) / 100;
  };
  // efeitos: acendem quando há corte de cena, selo, carimbo ou flash perto do tempo atual
  const fx = S.tl ? (S.tl.faixas || []).filter((f) => f.id === 'destaques' || f.id === 'cenas').flatMap((f) => f.clipes) : [];
  const efeito = fx.some((c) => Math.abs(t - c.inicio) < 0.25) ? 0.85 : 0;
  const voz = amostra('voz', t);
  const mus = amostra('musica', t) * (S.tl && S.tl.audio && S.tl.audio.ducking !== false && voz > 0.2 ? 0.45 : 0.75);
  const lado = (x, k) => Math.min(1, x * (0.92 + 0.08 * Math.sin(t * 17 + k)));
  const alvos = tocando ? [lado(voz, 1), lado(voz, 2), lado(mus, 3), lado(mus, 4), efeito,
    lado(Math.max(voz, mus, efeito * 0.8), 5), lado(Math.max(voz, mus, efeito * 0.8), 6)] : CANAIS.map(() => 0);
  const agora = performance.now();
  const passo = Math.min(0.1, (agora - ultimoQuadro) / 1000 || 0.016);
  ultimoQuadro = agora;
  const n = CANAIS.length;
  const rodape = 26;
  const altura = h - rodape - 6;
  const segs = 22;
  const segH = altura / segs;
  const grupoGap = 8;
  const larg = (w - 8 - grupoGap * 3) / n;
  let x = 4;
  let soma = 0;
  CANAIS.forEach(([nome, lr], i) => {
    if (i > 0 && CANAIS[i - 1][0] !== nome) x += grupoGap;
    const m = medidor[i];
    const alvo = alvos[i];
    m.v = alvo > m.v ? alvo : Math.max(alvo, m.v - passo * 1.6);       // sobe na hora, desce devagar
    if (m.v >= m.pico) { m.pico = m.v; m.segura = 0.6; } else if ((m.segura -= passo) <= 0) m.pico = Math.max(0, m.pico - passo * 0.5);
    soma += m.v;
    const acesos = Math.round(m.v * segs);
    const picoSeg = Math.min(segs - 1, Math.round(m.pico * segs) - 1);
    for (let k = 0; k < segs; k += 1) {
      const frac = k / segs;
      const cor = frac >= 0.85 ? [255, 61, 109] : frac >= 0.65 ? [255, 210, 63] : [61, 220, 151];
      const ligado = k < acesos || (k === picoSeg && m.pico > 0.04);
      g.fillStyle = `rgba(${cor.join(',')},${ligado ? 1 : 0.1})`;
      if (ligado) { g.shadowColor = `rgba(${cor.join(',')},.6)`; g.shadowBlur = 4; } else g.shadowBlur = 0;
      g.fillRect(x + 1.5, 6 + altura - (k + 1) * segH + 1, larg - 4, segH - 2);
    }
    g.shadowBlur = 0;
    g.fillStyle = 'rgba(236,238,251,.55)';
    g.font = '9px Inter, sans-serif';
    g.textAlign = 'center';
    if (lr) g.fillText(lr, x + larg / 2 - 1, h - rodape + 10);
    if (!lr || lr === 'L') {
      g.fillStyle = 'rgba(236,238,251,.85)';
      g.font = '600 9px Inter, sans-serif';
      const centro = lr ? x + larg : x + larg / 2 - 1;
      g.fillText(nome, centro, h - 4);
    }
    x += larg;
  });
  g.textAlign = 'start';
  const nivel = $('#nivel-som');
  if (nivel) nivel.textContent = dur ? `${Math.round((medidor[5].v + medidor[6].v) * 50)}%` : '–';
}

// Os medidores continuam caindo suavemente mesmo com o vídeo parado.
let tempoMedidor = 0;
let mudouEm = 0;
export function tempoDaModulacao(t) { if (t !== tempoMedidor) mudouEm = performance.now(); tempoMedidor = t; }
(function animarMedidores() {
  requestAnimationFrame(animarMedidores);
  if (!document.hidden && $('#modulacao')) desenharModulacao(tempoMedidor, performance.now() - mudouEm < 250);   // parado: os medidores caem
})();

let ajusteTimer = null;
function enviarAjuste(grupo, chave, valor) {
  if (!S.tl) return;
  S.tl[grupo][chave] = valor;
  clearTimeout(ajusteTimer);
  ajusteTimer = setTimeout(() => api.ajustes({ [grupo]: { [chave]: valor } }).catch(() => {}), 250);
  document.dispatchEvent(new CustomEvent('estudio:ajuste'));
}

export function montarDireita({ renderizar }) {
  $$('.mixer input[type=range]').forEach((r) => {
    const out = r.parentElement.querySelector('output');
    r.addEventListener('input', () => { out.textContent = `${Number(r.value).toFixed(1)} dB`; enviarAjuste('audio', r.dataset.audio, Number(r.value)); });
  });
  $$('[data-audio][type=checkbox]').forEach((c) => c.addEventListener('change', () => enviarAjuste('audio', c.dataset.audio, c.checked)));
  $$('[data-estilo][type=checkbox]').forEach((c) => c.addEventListener('change', () => enviarAjuste('estilo', c.dataset.estilo, c.checked)));
  const est = S.meta.estilos;
  $('#presets').replaceChildren(...Object.entries(est.legendas).map(([id, st]) => {
    const amostra = el('span', { class: 'amostra' }, 'ESSA ', el('span', { text: 'IA' }), ' EDITA');
    amostra.style.fontFamily = st.fonte.startsWith('Inter') ? '"Inter", sans-serif' : '"Montserrat Black", sans-serif';
    amostra.style.fontWeight = st.fonte.startsWith('Inter') ? '700' : '900';
    const realce = amostra.querySelector('span');
    if (st.modo === 'caixa') Object.assign(realce.style, { background: st.destaque, padding: '0 3px', borderRadius: '3px' });
    else if (st.modo === 'sublinhado') realce.style.boxShadow = `inset 0 -3px 0 ${st.destaque}`;
    else realce.style.color = st.destaque;
    if (st.modo === 'brilho') amostra.style.textShadow = `0 0 8px ${st.brilho}`;
    return el('button', { type: 'button', class: 'preset', role: 'radio', 'data-preset': id, 'aria-checked': 'false',
      onclick: () => { enviarAjuste('estilo', 'legenda', id); sincronizarControles(); } }, amostra, el('span', { class: 'rotulo', text: st.nome }));
  }));
  $('#cores').replaceChildren(...Object.entries(est.cores).map(([id, c]) => el('button', { type: 'button', role: 'radio', 'data-cor': id, 'aria-checked': 'false',
    onclick: () => { enviarAjuste('estilo', 'cor', id); sincronizarControles(); } }, c.nome)));
  $('#renderizar').addEventListener('click', renderizar);
}

// Estilo, exportação e mixagem são automáticos: a tela só conta o que o sistema escolheu.
function resumoAutomatico(tl) {
  const est = S.meta && S.meta.estilos;
  const e = (tl && tl.estilo) || {};
  const a = (tl && tl.audio) || {};
  const leg = est && est.legendas[e.legenda || 'bloco'] ? est.legendas[e.legenda || 'bloco'].nome : 'Bloco';
  const cor = est && est.cores[e.cor || 'natural'] ? est.cores[e.cor || 'natural'].nome : 'Natural';
  const aEl = $('#auto-audio');
  if (aEl) aEl.textContent = `Automático: voz ${Number(a.voz_db ?? 0).toFixed(0)} dB, trilha ${Number(a.musica_db ?? -16).toFixed(0)} dB`
    + `${a.ducking !== false ? ' abaixando quando alguém fala' : ''}, volume final ${Number(a.alvo_lufs ?? -14).toFixed(0)} LUFS.`;
  const eEl = $('#auto-estilo');
  if (eEl) eEl.textContent = `Automático: legenda ${leg}${e.maiusculas !== false ? ' em maiúsculas' : ''}, cor ${cor}, `
    + `${e.barra_progresso !== false ? 'barra de progresso, ' : ''}qualidade Alta.`;
}

export function sincronizarControles() {
  resumoAutomatico(S.tl);
  const tl = S.tl;
  const desabilitar = !tl;
  $$('.mixer input, .direita [data-estilo]').forEach((i) => { i.disabled = desabilitar; });
  if (!tl) return;
  $$('.mixer input[type=range]').forEach((r) => {
    const v = tl.audio[r.dataset.audio];
    if (v !== undefined) { r.value = v; r.parentElement.querySelector('output').textContent = `${Number(v).toFixed(1)} dB`; }
  });
  $$('[data-audio][type=checkbox]').forEach((c) => { c.checked = tl.audio[c.dataset.audio] !== false; });
  $$('[data-estilo][type=checkbox]').forEach((c) => { c.checked = tl.estilo[c.dataset.estilo] !== false; });
  $$('#presets .preset').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.preset === (tl.estilo.legenda || 'bloco'))));
  $$('#cores [data-cor]').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.cor === (tl.estilo.cor || 'natural'))));
  $('#lufs-voz').textContent = tl.audio.voz_lufs != null ? `${Number(tl.audio.voz_lufs).toFixed(1)} LUFS` : '–';
  $('#lufs-alvo').textContent = `${tl.audio.alvo_lufs || -14} LUFS`;
}

export function atualizarExportacao() {
  const r = S.render;
  $('#progresso').hidden = !r;
  if (r) {
    const pct = r.quadros ? Math.round((r.quadro / r.quadros) * 100) : 0;
    $('#progresso .barra i').style.width = `${pct}%`;
    $('#progresso-texto').textContent = `${r.fase}: quadro ${r.quadro.toLocaleString('pt-BR')} / ${r.quadros.toLocaleString('pt-BR')}`;
  }
  $('#checagens').replaceChildren(...S.checagens.map((c) => el('li', {},
    el('span', { class: c.ok ? 'marca-ok' : 'marca-nao', text: c.ok ? '✓' : '!' }),
    el('span', {}, el('b', { text: c.label }), c.detalhe || ''))));
  const s = S.saida;
  $('#saida').hidden = !s;
  if (s) {
    $('#saida').replaceChildren(el('div', {}, '✓ Pronto: ', el('a', { href: s.url, target: '_blank', text: s.nome || 'vídeo final' })),
      el('div', { style: { color: 'var(--apagado)', marginTop: '4px' }, text: `${s.tamanho_mb} MB · ${Number(s.duracao).toFixed(1)} s · feito em ${Math.round(s.segundos)} s` }),
      el('div', { style: { color: 'var(--apagado)' }, text: `Pasta: ${s.pasta || 'output/'} (o vídeo com legenda e o .txt com título e descrição).` }),
      blocoPostagem(s.postagem) || '');
  }
  $('#ver-final').hidden = !s;
}
