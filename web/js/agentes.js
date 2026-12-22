// Os agentes na tela: esferas brilhantes com o nome e a tarefa embaixo,
// voando pelo sistema, pegando coisas e soltando no lugar.
import * as sons from './sons.js';
import { S } from './store.js';
import { $, el, sleep, centro } from './util.js';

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
    orbs[id] = { el: wrap, x: 0, y: 0 };
  }
  repousar(true);
  window.addEventListener('resize', () => repousar(true));
}

export function casa(id) {
  if (id === 'jarvis') {
    const r = $('#celular').getBoundingClientRect();
    return { x: r.left - 44, y: r.bottom - 70 };
  }
  const etapa = S.meta.etapas.find((e) => e.agente === id);
  if (etapa) {             // parado, o agente fica no ponto da sua etapa no pipeline
    const dot = document.querySelector(`.etapa[data-etapa="${etapa.id}"] .ponto`);
    if (dot) { const r = dot.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }
  }
  const r = $('#palco').getBoundingClientRect();
  return { x: r.right - 60, y: r.bottom - (id === 'griot' ? 110 : 40) };
}

function colocar(o, x, y) {
  o.x = x; o.y = y;
  o.el.style.transform = `translate(${x}px, ${y}px)`;
}

export function repousar(instantaneo = false) {
  for (const id of Object.keys(orbs)) {
    if (id === 'voce' || id === 'claude') continue;
    const o = orbs[id];
    if (o.el.classList.contains('ativo') && !instantaneo) continue;
    const c = casa(id);
    if (instantaneo) colocar(o, c.x, c.y); else mover(id, c.x, c.y, 600);
  }
}

export async function mover(id, x, y, dur = 600, arco = 0.18) {
  const o = orbs[id];
  if (!o) return;
  o.el.style.display = '';
  const x0 = o.x; const y0 = o.y;
  const dist = Math.hypot(x - x0, y - y0);
  if (dur <= 0 || dist < 2) { colocar(o, x, y); return; }
  if (dist > 60 && dur >= 200) sons.tocar('passada', dur / 1000);
  const mx = (x0 + x) / 2; const my = (y0 + y) / 2 - dist * arco;
  const anim = o.el.animate([
    { transform: `translate(${x0}px, ${y0}px)` },
    { transform: `translate(${mx}px, ${my}px)`, offset: 0.5 },
    { transform: `translate(${x}px, ${y}px)` },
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
  const c = el('div', { class: 'clique', '--cor': cor, style: { left: `${x}px`, top: `${y}px`, borderColor: cor } });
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
  const w = g.offsetWidth; const h = g.offsetHeight;
  const ini = `translate(${de.x - w / 2}px, ${de.y - h / 2}px) scale(.9) rotate(-2deg)`;
  const dist = Math.hypot(para.x - de.x, para.y - de.y);
  const meio = `translate(${(de.x + para.x) / 2 - w / 2}px, ${(de.y + para.y) / 2 - h / 2 - dist * 0.22}px) scale(1.12) rotate(3deg)`;
  const fim = `translate(${para.x - w / 2}px, ${para.y - h / 2}px) scale(.55) rotate(0deg)`;
  if (dur <= 0) { g.remove(); if (o) colocar(o, para.x, para.y); return; }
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
