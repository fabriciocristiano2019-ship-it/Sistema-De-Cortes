// Cartões de trabalho flutuantes: cada agente abre um sobre o sistema enquanto trabalha
// (o take bruto, a transcrição ao vivo, os assuntos, os takes, a conferência...),
// e os agentes tiram itens deles para colocar na linha do tempo.
import { S } from './store.js';
import { $, el, escala } from './util.js';

const mesa = $('#mesa');
const abertos = [];
const GRADE = new Set(['cenas']);

function vaga(n) {
  const palco = $('#palco').getBoundingClientRect();
  const cel = $('#celular').getBoundingClientRect();
  const e = escala();
  const largura = 258 * e;
  const esquerda = cel.left - palco.left;
  const direita = palco.right - cel.right;
  const lados = [];
  if (esquerda >= largura + 16) lados.push({ x: cel.left - largura - 14, base: palco.top + 8 });
  if (direita >= largura + 16) lados.push({ x: cel.right + 14, base: palco.top + 8 });
  if (!lados.length) lados.push({ x: Math.max(8, cel.left + 10), base: palco.top + 30 });
  const lado = lados[n % lados.length];
  const y = lado.base + Math.floor(n / lados.length) * 180 * e;
  // à esquerda do celular o cartão para antes do J.A.R.V.I.S., que fica ali embaixo com o nome e a tarefa
  return { x: lado.x, y, alto: lado.x < cel.left ? Math.max(110 * e, cel.bottom - 98 * e - y) : 0 };
}

function reposicionar() {
  abertos.forEach((c, i) => {
    const v = vaga(i);
    const e = escala();
    c.style.left = `${v.x / e}px`;
    c.style.top = `${v.y / e}px`;
    c.style.maxHeight = v.alto ? `min(46vh / ${e}, ${v.alto / e}px)` : '';
  });
}
window.addEventListener('resize', reposicionar);

export function abrir(id, titulo, agenteId, de) {
  fecharJa(id);
  const ag = S.meta.agentes[agenteId] || { cor: '#22d3ee', nome: '' };
  const corpo = id === 'transcricao' ? el('div', { class: 'transcricao' })
    : id === 'render' ? el('div', { class: 'contador' }, el('b', { text: 'quadro 0 / 0' }), el('small', { text: 'preparando' }), el('div', { class: 'barra' }, el('i')))
      : el('div', { class: `itens${GRADE.has(id) ? ' grade' : ''}` });
  const c = el('section', { class: 'cartao', 'data-cartao': id, '--cor': ag.cor },
    el('header', {}, el('i'), titulo, el('span', { text: ag.nome })), corpo);
  mesa.append(c);
  abertos.push(c);
  reposicionar();
  if (de) {
    const r = c.getBoundingClientRect();
    c.animate([
      { transform: `translate(${(de.x - r.left - r.width / 2) / escala()}px, ${(de.y - r.top - 20) / escala()}px) scale(.15)`, opacity: 0 },
      { transform: 'none', opacity: 1 },
    ], { duration: 380, easing: 'cubic-bezier(.2,.9,.3,1.15)' });
  }
  return c;
}

function fecharJa(id) {
  const i = abertos.findIndex((c) => c.dataset.cartao === id);
  if (i >= 0) { abertos[i].remove(); abertos.splice(i, 1); }
}

export function fechar(id, instantaneo = false) {
  const i = abertos.findIndex((c) => c.dataset.cartao === id);
  if (i < 0) return;
  const c = abertos[i];
  abertos.splice(i, 1);
  if (instantaneo) { c.remove(); reposicionar(); return; }
  c.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translateY(-10px) scale(.96)' }], { duration: 260 })
    .finished.then(() => { c.remove(); reposicionar(); }).catch(() => c.remove());
}

export function fecharTodos(suave = false) { [...abertos].forEach((c) => fechar(c.dataset.cartao, !suave)); }

export const cartao = (id) => abertos.find((c) => c.dataset.cartao === id) || null;

export function adicionar(id, item) {
  const c = cartao(id);
  if (!c) return null;
  const lista = c.querySelector('.itens');
  if (!lista) return null;
  const marca = item.ok === undefined ? null : el('span', { style: { color: item.ok ? 'var(--ok)' : 'var(--aviso)', fontWeight: 700 }, text: item.ok ? '✓' : '!' });
  const e = el('div', { class: 'item', 'data-item': item.id },
    marca, item.thumb ? el('img', { src: item.thumb, alt: '' }) : null,
    el('div', { style: { minWidth: 0 } }, el('b', { text: item.label || '' }), item.detalhe ? el('small', { text: item.detalhe }) : null));
  lista.append(e);
  lista.scrollTop = lista.scrollHeight;
  return e;
}

export function itemEl(id, itemId) {
  const c = cartao(id);
  return c ? c.querySelector(`[data-item="${CSS.escape(String(itemId))}"]`) : null;
}

export function marcarUsado(id, itemId) {
  const e = itemEl(id, itemId);
  if (e) e.classList.add('usado');
}

export function transcrever(palavras) {
  const c = cartao('transcricao');
  if (!c) return null;
  const box = c.querySelector('.transcricao');
  box.querySelectorAll('.agora').forEach((s) => s.classList.remove('agora'));
  let ultimo = null;
  for (const w of palavras) {
    ultimo = el('span', { class: 'agora', text: `${w.p} ` });
    box.append(ultimo);
  }
  box.scrollTop = box.scrollHeight;
  return ultimo;
}

export function contador(r) {
  const c = cartao('render');
  if (!c) return;
  c.querySelector('b').textContent = `quadro ${r.quadro.toLocaleString('pt-BR')} / ${r.quadros.toLocaleString('pt-BR')}`;
  c.querySelector('small').textContent = r.fase;
  c.querySelector('.barra i').style.width = `${r.quadros ? (r.quadro / r.quadros) * 100 : 0}%`;
}
