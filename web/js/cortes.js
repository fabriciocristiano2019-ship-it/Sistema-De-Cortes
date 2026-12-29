// Modo cortes: o painel "Vídeo longo → cortes" e os eventos da A.I.D.A.
// Com mais de um corte, a A.I.D.A. ouve o vídeo longo inteiro, escolhe os melhores
// momentos e os outros agentes editam um corte de cada vez.
import { S } from './store.js';
import { $, el, tempo, blocoPostagem } from './util.js';

const CHAVE = 'estudio.cortes';

export const MAX_CORTES = 30;

export function opcoes() {
  return { quantidade: Number($('#cortes-qtd').value), duracao: Number($('#cortes-dur').value) };
}

// A lista do painel da direita só tem os valores comuns; um valor diferente (ex.: 7) ganha a sua opção.
function definirQuantidade(n) {
  const sel = $('#cortes-qtd');
  n = Math.max(1, Math.min(MAX_CORTES, Math.round(n) || 1));
  if (![...sel.options].some((o) => Number(o.value) === n)) {
    sel.append(el('option', { value: String(n), text: `${n} cortes` }));
    [...sel.options].sort((a, b) => Number(a.value) - Number(b.value)).forEach((o) => sel.append(o));
  }
  sel.value = String(n);
}

function hms(s) {
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${h}h${String(m).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`;
}

function duracaoDoArquivo(arquivo) {
  return new Promise((ok) => {
    const v = document.createElement('video');
    const url = URL.createObjectURL(arquivo);
    let feito = false;
    const fim = (d) => {
      if (feito) return;
      feito = true;
      v.removeAttribute('src'); v.load();          // para de ler o arquivo antes de liberar
      URL.revokeObjectURL(url);
      ok(d);
    };
    v.preload = 'metadata';
    v.onloadedmetadata = () => fim(Number.isFinite(v.duration) ? v.duration : 0);
    v.onerror = () => fim(0);
    setTimeout(() => fim(0), 4000);
    v.src = url;
  });
}

// Nome do jogo pelo nome do arquivo (ex.: "live-gta6-parte2.mp4" -> "GTA 6"); o dono pode trocar.
const JOGOS = [[/gta[\s_-]*(6|vi)\b/i, 'GTA 6'], [/gta[\s_-]*(5|v)\b|gta[\s_-]*rp/i, 'GTA 5'], [/minecraft/i, 'Minecraft'],
  [/fortnite/i, 'Fortnite'], [/free[\s_-]*fire/i, 'Free Fire'], [/valorant/i, 'Valorant'], [/\bcs[\s_-]*2\b|counter/i, 'CS2'],
  [/roblox/i, 'Roblox'], [/warzone/i, 'Warzone'], [/\bfifa\b|ea[\s_-]*fc/i, 'EA FC'], [/red[\s_-]*dead|rdr2/i, 'Red Dead Redemption 2']];
function adivinharJogo(nome) {
  const achado = JOGOS.find(([re]) => re.test(nome));
  return achado ? achado[1] : '';
}

// Abre a janela "Novo vídeo" e devolve {quantidade, duracao}, ou null se cancelar.
export async function perguntar(arquivo) {
  const jan = $('#janela-video');
  const dur = await duracaoDoArquivo(arquivo);
  let qtd = dur >= 600 ? Math.max(3, opcoes().quantidade) : opcoes().quantidade;
  let seg = opcoes().duracao;
  $('#jv-nome').textContent = arquivo.name;
  let jogoSalvo = '';
  try { jogoSalvo = localStorage.getItem('estudio.jogo') || ''; } catch { /* sem armazenamento */ }
  $('#jv-jogo').value = adivinharJogo(arquivo.name) || jogoSalvo;
  $('#jv-info').textContent = [dur ? `duração ${hms(dur)}` : null, `${(arquivo.size / 1048576).toFixed(0)} MB`].filter(Boolean).join(' · ');
  const resumo = () => {
    jan.querySelectorAll('[data-qtd]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.qtd) === qtd)));
    jan.querySelectorAll('[data-seg]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.seg) === seg)));
    $('#jv-outro').value = String(qtd);
    $('#jv-seg').hidden = qtd <= 1;
    let txt = qtd <= 1 ? 'O vídeo inteiro vira um vídeo só, sem os silêncios.'
      : `A A.I.D.A. ouve o vídeo inteiro, escolhe os ${qtd} melhores trechos de ~${seg} s e os agentes editam um de cada vez.`;
    if (qtd > 1 && dur && qtd * seg > dur * 0.9) txt += ` Atenção: ${qtd} × ${seg} s passa do tamanho do vídeo; vão sair menos cortes.`;
    else if (qtd > 1 && dur > 1800) txt += ' Num vídeo longo assim, ouvir tudo leva alguns minutos antes do primeiro corte.';
    $('#jv-resumo').textContent = txt;
  };
  resumo();
  return new Promise((ok) => {
    const fechar = (valor) => {
      jan.close();
      jan.onclick = null; jan.oncancel = null; $('#jv-outro').oninput = null;
      ok(valor);
    };
    jan.onclick = (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.qtd) { qtd = Number(b.dataset.qtd); resumo(); }
      else if (b.dataset.seg) { seg = Number(b.dataset.seg); resumo(); }
      else if (b.id === 'jv-comecar') {
        definirQuantidade(qtd);
        $('#cortes-dur').value = String(seg);
        lembrar();
        const jogo = $('#jv-jogo').value.trim();
        try { localStorage.setItem('estudio.jogo', jogo); } catch { /* sem armazenamento */ }
        fechar({ quantidade: qtd, duracao: seg, jogo });
      } else if (b.id === 'jv-cancelar') fechar(null);
    };
    $('#jv-outro').oninput = (e) => {
      const n = Number(e.target.value);
      if (n >= 1 && n <= MAX_CORTES) { qtd = Math.round(n); resumo(); }
    };
    jan.oncancel = (e) => { e.preventDefault(); fechar(null); };
    jan.showModal();
    $('#jv-comecar').focus();
  });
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
  definirQuantidade(padrao.quantidade || 1);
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
    const estado = c.erro ? 'erro' : c.url ? 'pronto' : (c.n === atual ? 'editando' : 'fila');
    const rotulo = { pronto: 'pronto', editando: 'editando agora', fila: 'na fila', erro: 'deu erro (os outros seguem)' }[estado];
    const li = el('li', { class: `corte ${estado}`, 'data-n': String(c.n) },
      c.thumb ? el('img', { src: c.thumb, alt: '' }) : el('span'),
      el('div', {},
        el('b', { text: `Corte ${c.n} · ${c.titulo}` }),
        el('small', { text: `${tempo(c.ini, false)}–${tempo(c.fim, false)} · ${rotulo}` })));
    if (c.url) li.append(el('a', { href: c.url, target: '_blank', rel: 'noopener', text: 'Abrir' }));
    const post = blocoPostagem(c.postagem);
    if (post) li.append(post);
    return li;
  }));
}

export function evento(ev) {
  if (ev.tipo === 'cortes_inicio') { S.cortes = []; lista([]); return `Vou garimpar ${ev.quantidade} cortes de ~${Math.round(ev.duracao)} s neste vídeo.`; }
  if (ev.tipo === 'cortes_plano') { S.cortes = ev.cortes.map((c) => ({ ...c })); lista(S.cortes); return `Escolhi ${ev.cortes.length} momentos. Agora a equipe edita um de cada vez.`; }
  if (ev.tipo === 'corte_inicio') { S.corteAtual = ev.n; lista(S.cortes || [], ev.n); return `Corte ${ev.n} de ${ev.total}: ${ev.titulo}.`; }
  if (ev.tipo === 'corte_pronto') {
    const c = (S.cortes || []).find((x) => x.n === ev.n);
    if (c) { c.url = ev.url; c.postagem = ev.postagem; c.erro = !!ev.erro; }
    lista(S.cortes || [], 0);
    return null;
  }
  if (ev.tipo === 'cortes_prontos' || ev.tipo === 'cortes_fim') {
    S.cortes = ev.cortes;
    lista(S.cortes);
    const prontos = ev.cortes.filter((c) => !c.erro).length;
    return prontos === ev.cortes.length ? `Os ${prontos} cortes estão prontos na pasta output.` : `${prontos} de ${ev.cortes.length} cortes ficaram prontos na pasta output. Os outros deram erro.`;
  }
  return null;
}
