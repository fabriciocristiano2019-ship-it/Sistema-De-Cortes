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
