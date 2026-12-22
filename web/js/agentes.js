// Os agentes na tela: esferas brilhantes com o nome e a tarefa embaixo,
// voando pelo sistema, pegando coisas e soltando no lugar.
// Agente parado fica preso num ponto da tela (a âncora): se a coluna rola ou uma etapa abre, ele vai junto.
import * as sons from './sons.js';
import { S } from './store.js';
import { $, el, sleep, centro, escala } from './util.js';

const voo = $('#voo');
const orbs = {};
const EXTRA = {
  voce: { nome: 'Você', papel: 'Edição manual', cor: '#ffffff' },
  claude: { nome: 'Claude Code', papel: 'Pedido no chat', cor: '#f0a37b' },
};

export function montarAgentes() {
  const todos = { ...S.meta.agentes, ...EXTRA };
  for (const [id, a] of Object.entries(todos)) {
    const wrap = el('div', { class: `agente dormindo${id === 'jarvis' ? ' jarvis' : ''}`, '--cor': a.cor, 'data-agente': id },
      el('div', { class: 'esfera' }), el('div', { class: 'placa' }, el('b', { text: a.nome }), el('small', { text: a.papel })));
    if (id === 'voce' || id === 'claude') wrap.style.display = 'none';
    voo.append(wrap);
    orbs[id] = { el: wrap, x: 0, y: 0, ancora: null };
  }
  repousar(true);
  window.addEventListener('resize', () => {
    for (const [id, o] of Object.entries(orbs)) if (!o.ancora && id !== 'voce' && id !== 'claude') voltar(id, 0);
    acertar();
  });
  document.addEventListener('scroll', acompanhar, { capture: true, passive: true });
  const olho = new ResizeObserver(acertar);                // roda antes de a tela ser pintada: sem atraso de um quadro
  document.querySelectorAll('.coluna, .etapa, #palco, #celular').forEach((e) => olho.observe(e));
}

// O ponto calculado dentro de um elemento, ou null se ele está fora da vista porque a coluna foi rolada.
export function pontoEm(elm, calcular) {
  if (!elm) return null;
  const p = calcular(elm.getBoundingClientRect());
  const coluna = elm.closest('.coluna');
  if (!coluna) return p;
  const c = coluna.getBoundingClientRect();
  return p.y >= c.top + 5 && p.y <= c.bottom - 5 ? p : null;
}
const meio = (r) => ({ x: r.left + r.width / 2, y: r.top + r.height / 2 });

// Onde cada agente descansa.
function casa(id) {
  if (id === 'jarvis') return pontoEm($('#celular'), (r) => ({ x: r.left - 44 * escala(), y: r.bottom - 70 * escala() }));
  const etapa = S.meta.etapas.find((e) => e.agente === id);
  if (etapa) {             // parado, o agente fica no ponto da sua etapa no pipeline
    const dot = document.querySelector(`.etapa[data-etapa="${etapa.id}"] .ponto`);
    if (dot) return pontoEm(dot, meio);
  }
  // sem etapa própria (A.I.D.A. e G.R.I.O.T.): na linha do título "Etapas", à direita
  return pontoEm($('#titulo-etapas'), (r) => ({ x: r.right - (id === 'griot' ? 34 : 12) * escala(), y: r.top + r.height / 2 }));
}

// Ponto da tela -> translate do CSS.
const levar = (x, y) => `translate(${x / escala()}px, ${y / escala()}px)`;
function colocar(o, x, y) {
  o.x = x; o.y = y;
  o.el.style.transform = levar(x, y);
}

// Põe cada agente preso de volta no ponto dele, só quando algo mudou de lugar.
function acertar() {
  const presos = Object.values(orbs).filter((o) => o.ancora);
  const pontos = presos.map((o) => o.ancora());              // primeiro lê tudo, depois escreve
  presos.forEach((o, i) => ajustar(o, pontos[i]));
}
let pedido = 0;
function acompanhar() {                                      // na rolagem: no máximo uma vez por quadro
  if (!pedido) pedido = requestAnimationFrame(() => { pedido = 0; acertar(); });
}
function ajustar(o, p) {
  o.el.classList.toggle('longe', !p);                        // o lugar dele saiu da vista: some junto
  if (p) colocar(o, p.x, p.y);
}

export function repousar(instantaneo = false) {
  for (const id of Object.keys(orbs)) {
    if (id === 'voce' || id === 'claude') continue;
    if (orbs[id].el.classList.contains('ativo') && !instantaneo) continue;
    voltar(id, instantaneo ? 0 : 600);
  }
}

// Quem está parado, mas ficou longe de casa (ex.: num cartão que fechou), volta.
export function recolher() {
  for (const [id, o] of Object.entries(orbs)) {
    if (id !== 'voce' && id !== 'claude' && !o.ancora && !o.el.classList.contains('ativo')) voltar(id);
  }
}

// O agente volta para o lugar dele.
export const voltar = (id, dur = 600) => seguir(id, () => casa(id), dur);

// Vai até um ponto e fica preso nele. `onde` devolve o ponto de agora, ou null se ele está fora da vista.
export async function seguir(id, onde, dur = 600, arco = 0.18) {
  const o = orbs[id];
  if (!o) return;
  const p = onde();
  if (p) await mover(id, p.x, p.y, dur, arco, onde);
  else o.ancora = onde;
  if (o.ancora === onde) ajustar(o, onde());                  // (se outro movimento começou no caminho, não mexe)
}

export async function mover(id, x, y, dur = 600, arco = 0.18, ancora = null) {
  const o = orbs[id];
  if (!o) return;
  o.ancora = ancora;
  o.el.classList.remove('longe');
  o.el.style.display = '';
  const x0 = o.x; const y0 = o.y;
  const dist = Math.hypot(x - x0, y - y0);
  if (dur <= 0 || dist < 2) { colocar(o, x, y); return; }
  if (dist > 60 && dur >= 200) sons.tocar('passada', dur / 1000);
  const mx = (x0 + x) / 2; const my = (y0 + y) / 2 - dist * arco;
  const anim = o.el.animate([
    { transform: levar(x0, y0) },
    { transform: levar(mx, my), offset: 0.5 },
    { transform: levar(x, y) },
  ], { duration: dur, easing: 'cubic-bezier(.45,.05,.25,1)' });
  colocar(o, x, y);
  await anim.finished.catch(() => {});
}

export function tarefa(id, texto, ativo = true) {
  const o = orbs[id];
  if (!o) return;
  o.el.querySelector('small').textContent = texto || (S.meta.agentes[id] || EXTRA[id] || {}).papel || '';
  o.el.classList.toggle('ativo', ativo);
  o.el.classList.toggle('dormindo', !ativo);
}

export function ferramenta(id, simbolo) {
  const o = orbs[id];
  if (!o) return;
  o.el.querySelector('.ferramenta')?.remove();
  if (simbolo) o.el.append(el('span', { class: 'ferramenta', text: simbolo }));
}

export function clique(x, y, cor = '#22d3ee') {
  sons.tocar('clique');
  const c = el('div', { class: 'clique', '--cor': cor, style: { left: `${x / escala()}px`, top: `${y / escala()}px`, borderColor: cor } });
  voo.append(c);
  setTimeout(() => c.remove(), 600);
}

let falaTimer = null;
export function falar(texto, ms = 3800) {
  const o = orbs.jarvis;
  o.el.querySelector('.fala-jarvis')?.remove();
  if (!texto) return;
  o.el.append(el('div', { class: 'fala-jarvis', text: texto }));
  clearTimeout(falaTimer);
  falaTimer = setTimeout(() => o.el.querySelector('.fala-jarvis')?.remove(), ms);
}

// Leva uma cópia de `origem` (um elemento) até o ponto `para`, com a esfera do agente junto.
export async function carregar(id, origem, para, conteudo, dur = 700) {
  const o = orbs[id];
  const cor = (S.meta.agentes[id] || EXTRA[id] || { cor: '#fff' }).cor;
  const de = origem ? centro(origem) : { x: o.x, y: o.y };
  if (o && dur > 0) { await mover(id, de.x, de.y, Math.min(420, dur * 0.6), 0.1); clique(de.x, de.y, cor); }
  const g = el('div', { class: 'fantasma', '--cor': cor });
  if (conteudo && conteudo.thumb) g.append(el('img', { src: conteudo.thumb, alt: '' }));
  else g.textContent = (conteudo && conteudo.texto) || '';
  voo.append(g);
  const w = g.offsetWidth * escala(); const h = g.offsetHeight * escala();
  const ini = `${levar(de.x - w / 2, de.y - h / 2)} scale(.9) rotate(-2deg)`;
  const dist = Math.hypot(para.x - de.x, para.y - de.y);
  const meio = `${levar((de.x + para.x) / 2 - w / 2, (de.y + para.y) / 2 - h / 2 - dist * 0.22)} scale(1.12) rotate(3deg)`;
  const fim = `${levar(para.x - w / 2, para.y - h / 2)} scale(.55) rotate(0deg)`;
  if (dur <= 0) { g.remove(); if (o) mover(id, para.x, para.y, 0); return; }
  const a1 = g.animate([{ transform: ini, opacity: 0.4 }, { transform: meio, opacity: 1, offset: 0.5 }, { transform: fim, opacity: 0.9 }],
    { duration: dur, easing: 'cubic-bezier(.45,.05,.25,1)' });
  const a2 = o ? mover(id, para.x, para.y + 6, dur, 0.22) : Promise.resolve();
  await Promise.all([a1.finished.catch(() => {}), a2]);
  g.remove();
  sons.tocar('pop');
  clique(para.x, para.y, cor);
}

export async function visitar(id, alvo, dur = 500) {
  if (!alvo) return;
  const c = alvo.x !== undefined ? alvo : centro(alvo);
  await mover(id, c.x, c.y, dur);
}

export const pos = (id) => orbs[id] && { x: orbs[id].x, y: orbs[id].y };
export const esperar = sleep;
