// Pequenos ajudantes usados pelos módulos do sistema.
export const $ = (sel, raiz = document) => raiz.querySelector(sel);
export const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

export function el(tag, attrs = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(e.style, v);
    else if (k.startsWith('--')) e.style.setProperty(k, v);
    else if (k.startsWith('on') && typeof v === 'function') e.addEventListener(k.slice(2), v);
    else if (k === 'text') e.textContent = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const f of filhos.flat()) if (f !== null && f !== undefined && f !== false) e.append(f.nodeType ? f : document.createTextNode(f));
  return e;
}

export const sleep = (ms) => new Promise((r) => setTimeout(r, Math.max(0, ms)));
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const dbParaGanho = (db) => Math.pow(10, db / 20);
export const reduzMovimento = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function tempo(s, decimos = true) {
  s = Math.max(0, Number(s) || 0);
  const m = Math.floor(s / 60);
  const r = s - m * 60;
  return decimos ? `${m}:${r.toFixed(1).padStart(4, '0')}` : `${m}:${String(Math.floor(r)).padStart(2, '0')}`;
}

export function centro(elm) {
  const r = elm.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2, r };
}

export function aviso(texto, erro = false, ms = 4200) {
  const a = document.getElementById('aviso');
  a.textContent = texto;
  a.classList.toggle('erro', erro);
  a.hidden = false;
  clearTimeout(aviso.t);
  aviso.t = setTimeout(() => { a.hidden = true; }, ms);
}

// Copia um texto para a área de transferência (com plano B para navegadores sem permissão).
export async function copiar(texto, rotulo = 'Texto') {
  try {
    await navigator.clipboard.writeText(texto);
  } catch {
    const area = el('textarea', { style: { position: 'fixed', opacity: '0' } });
    area.value = texto;
    document.body.append(area);
    area.select();
    try { document.execCommand('copy'); } catch { /* fica selecionado para o Ctrl+C */ }
    area.remove();
  }
  aviso(`${rotulo} copiado. É só colar no Instagram ou no YouTube.`);
}

// Bloco "Para postar": título, descrição e hashtags com botões de copiar.
export function blocoPostagem(post) {
  if (!post || !post.titulo) return null;
  return el('div', { class: 'postagem' },
    el('small', { text: 'Para postar' }),
    el('b', { class: 'postagem-titulo', text: post.titulo }),
    post.descricao ? el('p', { text: post.descricao }) : null,
    post.hashtags && post.hashtags.length ? el('p', { class: 'postagem-tags', text: post.hashtags.join(' ') }) : null,
    el('div', { class: 'postagem-botoes' },
      el('button', { type: 'button', class: 'botao', text: 'Copiar título', onclick: () => copiar(post.titulo, 'Título') }),
      el('button', { type: 'button', class: 'botao', text: 'Copiar tudo', onclick: () => copiar(post.texto || post.titulo, 'Título, descrição e hashtags') })));
}
