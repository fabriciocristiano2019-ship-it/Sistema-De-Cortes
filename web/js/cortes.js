// Modo cortes: the "Vídeo longo → cortes" panel and A.I.D.A.'s events.
// With more than one cut, A.I.D.A. hears the whole long video, picks the best
// moments, and the other agents edit each cut in turn.
import { S } from './store.js';
import { $, el, tempo } from './util.js';

const CHAVE = 'estudio.cortes';

export function opcoes() {
  return { quantidade: Number($('#cortes-qtd').value), duracao: Number($('#cortes-dur').value) };
}

function lembrar() {
  try { localStorage.setItem(CHAVE, JSON.stringify(opcoes())); } catch { /* sem armazenamento: tudo bem */ }
  dica();
}

function dica() {
  const { quantidade, duracao } = opcoes();
  $('#cortes-dica').textContent = quantidade > 1
    ? `A A.I.D.A. ouve o vídeo inteiro, escolhe os ${quantidade} melhores trechos de ~${duracao} s e os agentes editam um de cada vez.`
    : 'O vídeo inteiro vira um vídeo só (sem os silêncios).';
}

export function montarCortes({ rodar }) {
  let salvo = null;
  try { salvo = JSON.parse(localStorage.getItem(CHAVE) || 'null'); } catch { salvo = null; }
  const padrao = salvo || (S.projeto && S.projeto.cortes) || { quantidade: 1, duracao: 45 };
  $('#cortes-qtd').value = String(padrao.quantidade || 1);
  $('#cortes-dur').value = String(padrao.duracao || 45);
  $('#cortes-qtd').addEventListener('change', lembrar);
  $('#cortes-dur').addEventListener('change', lembrar);
  $('#cortes-rodar').addEventListener('click', () => rodar());
  dica();
  if (S.cortes && S.cortes.length) lista(S.cortes);
}

function lista(cortes, atual = 0) {
  const ol = $('#lista-cortes');
  ol.hidden = !cortes.length;
  ol.replaceChildren(...cortes.map((c) => {
    const estado = c.url ? 'pronto' : (c.n === atual ? 'editando' : 'fila');
    const rotulo = { pronto: 'pronto', editando: 'editando agora', fila: 'na fila' }[estado];
    const li = el('li', { class: `corte ${estado}`, 'data-n': String(c.n) },
      c.thumb ? el('img', { src: c.thumb, alt: '' }) : el('span'),
      el('div', {},
        el('b', { text: `Corte ${c.n} · ${c.titulo}` }),
        el('small', { text: `${tempo(c.ini, false)}–${tempo(c.fim, false)} · ${rotulo}` })));
    if (c.url) li.append(el('a', { href: c.url, target: '_blank', rel: 'noopener', text: 'Abrir' }));
    return li;
  }));
}

export function evento(ev) {
  if (ev.tipo === 'cortes_inicio') { S.cortes = []; lista([]); return `Vou garimpar ${ev.quantidade} cortes de ~${Math.round(ev.duracao)} s neste vídeo.`; }
  if (ev.tipo === 'cortes_plano') { S.cortes = ev.cortes.map((c) => ({ ...c })); lista(S.cortes); return `Escolhi ${ev.cortes.length} momentos. Agora a equipe edita um de cada vez.`; }
  if (ev.tipo === 'corte_inicio') { S.corteAtual = ev.n; lista(S.cortes || [], ev.n); return `Corte ${ev.n} de ${ev.total}: ${ev.titulo}.`; }
  if (ev.tipo === 'corte_pronto') {
    const c = (S.cortes || []).find((x) => x.n === ev.n);
    if (c) c.url = ev.url;
    lista(S.cortes || [], 0);
    return null;
  }
  if (ev.tipo === 'cortes_fim') { S.cortes = ev.cortes; lista(S.cortes); return `Os ${ev.cortes.length} cortes estão prontos na pasta output.`; }
  return null;
}
