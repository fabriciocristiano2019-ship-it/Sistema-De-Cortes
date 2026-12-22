// Aba "Cérebro do sistema": o índice do CodeGraph desenhado como uma esfera girando devagar.
// Cada bolinha é um arquivo, classe ou função; cada linha é uma chamada, um import ou um "contém".
// Arraste para girar, roda do mouse para aproximar, passe o mouse para ler o nome, clique para acender as ligações.
import { $, aviso, escala } from './util.js';
import { api } from './api.js';

const CORES = {            // RGB de cada parte do sistema
  etapas: [255, 45, 149],
  servidor: [0, 229, 255],
  tela: [124, 77, 255],
  testes: [57, 255, 20],
  raiz: [255, 179, 0],
};
const NOMES = { etapas: 'Etapas (agentes)', servidor: 'Servidor', tela: 'Tela do sistema', testes: 'Testes', raiz: 'Instalação' };
const TAMANHO = { file: 4.2, class: 3.4, route: 3.2, function: 2.2, method: 2.0 };

let G = null;          // { nos, arestas, fonte, grupos }
let P = [];            // posição 3D de cada peça na esfera de raio 1
let viz = [];          // vizinhos de cada peça
let rot = { x: -0.35, y: 0 };
let vel = { x: 0, y: 0.0025 };
let zoom = 1;
let arrastando = null;
let sobre = -1;
let fixo = -1;
let filtro = '';
let animando = false;
let canvas, ctx;

function layout() {
  const n = G.nos.length;
  // começo: esfera de Fibonacci, peças ordenadas por grupo para cada parte formar uma faixa
  const ordem = G.nos.map((no, i) => i).sort((a, b) => (G.nos[a].grupo + G.nos[a].arquivo).localeCompare(G.nos[b].grupo + G.nos[b].arquivo));
  P = new Array(n);
  const ouro = Math.PI * (3 - Math.sqrt(5));
  ordem.forEach((i, k) => {
    const y = 1 - (k / Math.max(1, n - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    P[i] = [Math.cos(k * ouro) * r, y, Math.sin(k * ouro) * r];
  });
  viz = G.nos.map(() => []);
  for (const [a, b] of G.arestas) { viz[a].push(b); viz[b].push(a); }
  // algumas rodadas puxando as peças ligadas uma para a outra, depois de volta para a esfera
  for (let it = 0; it < 25; it++) {
    const novo = P.map((p) => p.slice());
    for (const [a, b] of G.arestas) {
      for (let d = 0; d < 3; d++) {
        const m = (P[b][d] - P[a][d]) * 0.006;
        novo[a][d] += m; novo[b][d] -= m;
      }
    }
    for (let i = 0; i < n; i++) {   // uma repulsão leve com uma amostra mantém tudo espalhado
      for (let s = 0; s < 6; s++) {
        const j = (i * 7 + s * 131 + it * 17) % n;
        if (j === i) continue;
        const dx = P[i][0] - P[j][0], dy = P[i][1] - P[j][1], dz = P[i][2] - P[j][2];
        const d2 = dx * dx + dy * dy + dz * dz + 1e-4;
        const f = 0.004 / d2;
        novo[i][0] += dx * f; novo[i][1] += dy * f; novo[i][2] += dz * f;
      }
      const p = novo[i];
      const len = Math.hypot(p[0], p[1], p[2]) || 1;
      P[i] = [p[0] / len, p[1] / len, p[2] / len];
    }
  }
}

function projetar(p, w, h) {
  const cy = Math.cos(rot.y), sy = Math.sin(rot.y), cx = Math.cos(rot.x), sx = Math.sin(rot.x);
  const x1 = p[0] * cy - p[2] * sy;
  const z1 = p[0] * sy + p[2] * cy;
  const y2 = p[1] * cx - z1 * sx;
  const z2 = p[1] * sx + z1 * cx;
  const raio = Math.min(w, h) * 0.38 * zoom;
  const persp = 2.6 / (2.6 - z2);
  return { x: w / 2 + x1 * raio * persp, y: h / 2 + y2 * raio * persp, z: z2, s: persp };
}

function combina(no) {
  return !filtro || [no.rotulo || no.nome, no.nome, no.arquivo].some((t) => t.toLowerCase().includes(filtro));
}

function desenhar() {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (!G) return;
  // brilho em volta
  const raio = Math.min(w, h) * 0.38 * zoom;
  const halo = ctx.createRadialGradient(w / 2, h / 2, raio * 0.2, w / 2, h / 2, raio * 1.25);
  halo.addColorStop(0, 'rgba(124,77,255,0.10)');
  halo.addColorStop(0.7, 'rgba(0,229,255,0.05)');
  halo.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = halo;
  ctx.fillRect(0, 0, w, h);

  const pr = P.map((p) => projetar(p, w, h));
  const foco = fixo >= 0 ? fixo : sobre;
  const ligados = new Set(foco >= 0 ? [foco, ...viz[foco]] : []);
  const temFiltro = !!filtro;

  // linhas
  ctx.lineWidth = 0.7;
  for (const [a, b] of G.arestas) {
    const A = pr[a], B = pr[b];
    const destaque = foco >= 0 && (a === foco || b === foco);
    if (foco >= 0 && !destaque) continue;
    const prof = (A.z + B.z) / 2;
    const alfa = destaque ? 0.85 : 0.05 + 0.13 * (prof + 1) / 2;
    const c = CORES[G.nos[a].grupo] || CORES.raiz;
    ctx.strokeStyle = `rgba(${c[0]},${c[1]},${c[2]},${alfa})`;
    ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(B.x, B.y); ctx.stroke();
  }
  // bolinhas, de trás para a frente
  const ordem = pr.map((p, i) => i).sort((a, b) => pr[a].z - pr[b].z);
  for (const i of ordem) {
    const p = pr[i];
    const no = G.nos[i];
    const c = CORES[no.grupo] || CORES.raiz;
    let alfa = 0.25 + 0.75 * (p.z + 1) / 2;
    if (foco >= 0 && !ligados.has(i)) alfa *= 0.18;
    if (temFiltro && !combina(no)) alfa *= 0.12;
    const r = (TAMANHO[no.tipo] || 2) * p.s * Math.sqrt(zoom) * (i === foco ? 1.8 : 1);
    ctx.shadowColor = `rgba(${c[0]},${c[1]},${c[2]},${alfa})`;
    ctx.shadowBlur = no.tipo === 'file' || i === foco ? 12 : 5;
    ctx.fillStyle = `rgba(${c[0]},${c[1]},${c[2]},${alfa})`;
    ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, Math.PI * 2); ctx.fill();
  }
  ctx.shadowBlur = 0;
  // nomes: a peça em foco, as vizinhas e os arquivos do lado da frente
  ctx.font = '600 11px Inter, system-ui, sans-serif';
  ctx.textBaseline = 'middle';
  for (const i of ordem) {
    const p = pr[i];
    const no = G.nos[i];
    const mostra = i === foco || (foco >= 0 && ligados.has(i) && p.z > -0.3)
      || (foco < 0 && !temFiltro && no.tipo === 'file' && p.z > 0.55)
      || (temFiltro && combina(no) && p.z > -0.2);
    if (!mostra) continue;
    ctx.fillStyle = i === foco ? '#ffffff' : 'rgba(236,238,251,0.78)';
    ctx.fillText(no.rotulo || no.nome, p.x + 7, p.y);
  }
  canvas._pr = pr;
}

function quadro() {
  if (!animando) return;
  if (!arrastando) {
    rot.y += vel.y; rot.x += vel.x;
    vel.x *= 0.95;
    vel.y = vel.y * 0.98 + 0.0025 * 0.02;
  }
  desenhar();
  requestAnimationFrame(quadro);
}

function maisPerto(ev) {
  const pr = canvas._pr;
  if (!pr) return -1;
  const r = canvas.getBoundingClientRect();
  const x = (ev.clientX - r.left) / escala(), y = (ev.clientY - r.top) / escala();
  let melhor = -1, dist = 14 * 14;
  for (let i = 0; i < pr.length; i++) {
    if (pr[i].z < -0.2) continue;
    const d = (pr[i].x - x) ** 2 + (pr[i].y - y) ** 2;
    if (d < dist) { dist = d; melhor = i; }
  }
  return melhor;
}

function detalhe(i) {
  const box = $('#grafo-detalhe');
  if (i < 0) { box.hidden = true; return; }
  const no = G.nos[i];
  const tipos = { file: 'arquivo', class: 'classe', function: 'função', method: 'método', route: 'rota da API' };
  box.hidden = false;
  box.innerHTML = '';
  const t = document.createElement('b'); t.textContent = no.rotulo || no.nome;
  const s = document.createElement('span'); s.textContent = `${tipos[no.tipo] || no.tipo} · ${no.arquivo}:${no.linha}`;
  const l = document.createElement('span'); l.textContent = `${viz[i].length} ligações`;
  const c = document.createElement('span'); c.textContent = (no.rotulo && no.rotulo !== no.nome) ? `nome no código: ${no.nome}` : '';
  box.append(t, s, l, c);
}

function legenda() {
  const ul = $('#grafo-legenda');
  ul.replaceChildren(...G.grupos.map((g) => {
    const li = document.createElement('li');
    const c = CORES[g] || CORES.raiz;
    li.style.setProperty('--cor', `rgb(${c.join(',')})`);
    li.textContent = `${NOMES[g] || g} · ${G.nos.filter((n) => n.grupo === g).length}`;
    return li;
  }));
  $('#grafo-fonte').textContent = G.fonte === 'codegraph'
    ? `CodeGraph · ${G.nos.length} peças · ${G.arestas.length} ligações`
    : `Varredura do sistema (sem CodeGraph) · ${G.nos.length} peças · ${G.arestas.length} ligações`;
}

async function carregar(novo) {
  try {
    G = novo || await api.grafo();
    layout();
    legenda();
  } catch (e) { aviso(`Não consegui ler o grafo: ${e.message}`, true); }
}

export function montarGrafo() {
  canvas = $('#grafo-canvas');
  ctx = canvas.getContext('2d');
  $('#abrir-grafo').addEventListener('click', () => abrir(!animando));
  $('#fechar-grafo').addEventListener('click', () => abrir(false));
  $('#grafo-busca').addEventListener('input', (e) => { filtro = e.target.value.trim().toLowerCase(); });
  $('#grafo-atualizar').addEventListener('click', async (e) => {
    const b = e.currentTarget;
    b.disabled = true; b.textContent = 'Atualizando…';
    try { await carregar(await api.grafoAtualizar()); aviso('Cérebro atualizado.'); } catch (err) { aviso(err.message, true, 8000); }
    b.disabled = false; b.textContent = 'Atualizar cérebro';
  });
  canvas.addEventListener('pointerdown', (e) => { arrastando = { x: e.clientX, y: e.clientY, moveu: false }; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', (e) => {
    if (arrastando) {
      const dx = e.clientX - arrastando.x, dy = e.clientY - arrastando.y;
      if (Math.abs(dx) + Math.abs(dy) > 2) arrastando.moveu = true;
      rot.y += dx * 0.006; rot.x += dy * 0.006;
      vel = { x: dy * 0.0006, y: dx * 0.0006 };
      arrastando.x = e.clientX; arrastando.y = e.clientY;
    } else {
      sobre = maisPerto(e);
      canvas.style.cursor = sobre >= 0 ? 'pointer' : 'grab';
      if (fixo < 0) detalhe(sobre);
    }
  });
  canvas.addEventListener('pointerup', (e) => {
    if (arrastando && !arrastando.moveu) { const i = maisPerto(e); fixo = i === fixo ? -1 : i; detalhe(fixo >= 0 ? fixo : -1); }
    arrastando = null;
  });
  canvas.addEventListener('wheel', (e) => { e.preventDefault(); zoom = Math.min(3.5, Math.max(0.5, zoom * (e.deltaY < 0 ? 1.1 : 0.9))); }, { passive: false });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && animando) abrir(false); });
}

export async function abrir(sim) {
  $('#grafo').hidden = !sim;
  $('#abrir-grafo').setAttribute('aria-pressed', String(sim));
  animando = sim;
  if (!sim) return;
  if (!G) await carregar();
  requestAnimationFrame(quadro);
}
