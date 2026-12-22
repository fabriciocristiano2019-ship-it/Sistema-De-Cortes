// Biblioteca: todos os vídeos prontos (output/), com o título e a legenda do post.
// Cada vídeo tem: assistir, baixar, copiar título, copiar legenda (descrição + hashtags) e abrir a pasta.
import { api } from './api.js';
import { $, el, aviso, copiar } from './util.js';
import { acompanhar, linkNoGithub, montarNuvem } from './nuvem.js';

let videos = [];
let aba = 'revisar';          // Para revisar · Aprovados · Publicados
const NOMES_ABA = { revisar: 'Para revisar', aprovado: 'Aprovados', publicado: 'Publicados' };

async function mudarSituacao(v, situacao, aviso_texto) {
  try {
    await api.situacao(v.chave, situacao);
    v.situacao = situacao;
    v.marcado_em = new Date().toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }).replace(',', '');
    aviso(aviso_texto);
    desenhar();
  } catch (e) {
    aviso(typeof api.situacao !== 'function' || /not a function/i.test(e.message)
      ? 'O navegador está com uma versão antiga do programa. Aperte Ctrl+F5 para atualizar a página.' : e.message, true, 8000);
  }
}

function botoesDaSituacao(v) {
  const b = (texto, classe, fn) => el('button', { type: 'button', class: `botao ${classe}`, text: texto, onclick: fn });
  if (v.situacao === 'aprovado') {
    return [b('✓ Marcar como publicado', 'aprovar', () => mudarSituacao(v, 'publicado', 'Vídeo foi para a aba Publicados.')),
      b('Voltar para revisar', 'discreto', () => mudarSituacao(v, 'revisar', 'Vídeo voltou para Para revisar.'))];
  }
  if (v.situacao === 'publicado') {
    return [b('Voltar para aprovados', 'discreto', () => mudarSituacao(v, 'aprovado', 'Vídeo voltou para Aprovados.'))];
  }
  return [b('✓ Aprovar', 'aprovar', () => mudarSituacao(v, 'aprovado', 'Aprovado! O vídeo foi para a aba Aprovados.'))];
}

function nomeDoGrupo(g) {
  if (!g) return 'Vídeos soltos (versões antigas)';
  const m = g.match(/^(.*)_(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})$/);
  const nome = (m ? m[1] : g).replace(/-/g, ' ');
  return m ? `${nome} · ${m[4]}/${m[3]}/${m[2]} ${m[5]}:${m[6]}` : nome;
}

function legenda(v) {
  return [v.descricao, v.hashtags].filter(Boolean).join('\n\n');
}

function cartao(v) {
  const capa = el('video', { src: `${v.url}#t=1`, preload: 'metadata', muted: true, playsinline: true });
  capa.addEventListener('mouseenter', () => capa.play().catch(() => {}));
  capa.addEventListener('mouseleave', () => { capa.pause(); });
  const situacao = el('div', { class: 'jb-situacao' }, ...botoesDaSituacao(v),
    v.situacao !== 'revisar' && v.marcado_em ? el('small', { text: `${NOMES_ABA[v.situacao].replace(/s$/, '')} em ${v.marcado_em}` }) : null);
  const botoes = el('div', { class: 'jb-botoes' },
    el('a', { class: 'botao', href: v.url, target: '_blank', rel: 'noopener', text: 'Assistir' }),
    el('a', { class: 'botao principal', href: v.url, download: v.nome, text: 'Baixar' }),
    el('button', { type: 'button', class: 'botao', text: 'Copiar título', onclick: () => copiar(v.titulo, 'Título') }),
    v.instagram ? el('button', { type: 'button', class: 'botao', text: 'Copiar Instagram', onclick: () => copiar(v.instagram, 'Descrição do Instagram') }) : null,
    v.youtube ? el('button', { type: 'button', class: 'botao', text: 'Copiar YouTube', onclick: () => copiar(v.youtube, 'Descrição do YouTube') }) : null,
    v.tiktok ? el('button', { type: 'button', class: 'botao', text: 'Copiar TikTok', onclick: () => copiar(v.tiktok, 'Descrição do TikTok') }) : null,
    !v.instagram && legenda(v) ? el('button', { type: 'button', class: 'botao', text: 'Copiar legenda', onclick: () => copiar(legenda(v), 'Legenda') }) : null,
    v.pasta ? el('button', { type: 'button', class: 'botao discreto', text: 'Abrir pasta',
      onclick: () => api.abrirPasta('output', v.pasta).catch((e) => aviso(e.message, true)) }) : null,
    el('a', { class: 'botao discreto', target: '_blank', rel: 'noopener', text: 'No GitHub', 'data-github': v.chave, hidden: true }));
  const rede = (nome, t) => t ? el('p', { class: 'jb-desc' }, el('b', { text: `${nome}: ` }), t) : null;
  return el('article', { class: 'jb-video' },
    el('div', { class: 'jb-capa' }, capa, v.corte ? el('span', { class: 'jb-num', text: `Corte ${v.corte}` }) : null),
    el('div', { class: 'jb-info' },
      el('b', { class: 'jb-titulo-video', text: v.titulo }),
      rede('Instagram', v.instagram),
      rede('YouTube', v.youtube),
      rede('TikTok', v.tiktok),
      !v.instagram && v.descricao ? el('p', { class: 'jb-desc', text: v.descricao }) : null,
      !v.instagram && v.hashtags ? el('p', { class: 'jb-tags', text: v.hashtags }) : null,
      el('small', { text: `${v.data} · ${v.tamanho_mb} MB` }),
      situacao,
      botoes));
}

// O botão "No GitHub" aparece em cada vídeo assim que ele termina de ser salvo, sem redesenhar a lista.
function mostrarSalvos() {
  document.querySelectorAll('#jb-lista [data-github]').forEach((a) => {
    const link = linkNoGithub(a.dataset.github);
    a.hidden = !link;
    if (link) a.href = link;
  });
}

function desenhar() {
  const busca = $('#jb-busca').value.trim().toLowerCase();
  const contagem = { revisar: 0, aprovado: 0, publicado: 0 };
  for (const v of videos) contagem[v.situacao || 'revisar'] = (contagem[v.situacao || 'revisar'] || 0) + 1;
  document.querySelectorAll('.jb-abas [data-aba]').forEach((t) => {
    t.setAttribute('aria-selected', String(t.dataset.aba === aba));
    t.querySelector('b').textContent = contagem[t.dataset.aba] || 0;
  });
  const lista = videos.filter((v) => (v.situacao || 'revisar') === aba).filter((v) => !busca || `${v.titulo} ${v.instagram} ${v.youtube} ${v.tiktok} ${v.descricao} ${v.hashtags} ${v.grupo}`.toLowerCase().includes(busca));
  $('#jb-resumo').textContent = videos.length
    ? `${videos.length} vídeo(s) pronto(s)${busca ? ` · ${lista.length} na busca` : ''}. Clique em Baixar ou copie o título e as descrições do Instagram, do YouTube e do TikTok.`
    : 'Nenhum vídeo pronto ainda. Quando um corte terminar, ele aparece aqui.';
  if (videos.length && !lista.length) {
    $('#jb-lista').replaceChildren(el('p', { class: 'jb-vazio', text: busca ? 'Nada encontrado nesta aba.'
      : { revisar: 'Nenhum vídeo para revisar. Os cortes novos aparecem aqui.', aprovado: 'Nenhum vídeo aprovado ainda. Aprove na aba Para revisar.',
        publicado: 'Nenhum vídeo publicado ainda. Marque na aba Aprovados depois de postar.' }[aba] }));
    return;
  }
  const grupos = new Map();
  for (const v of lista) {
    if (!grupos.has(v.grupo)) grupos.set(v.grupo, []);
    grupos.get(v.grupo).push(v);
  }
  $('#jb-lista').replaceChildren(...[...grupos].map(([g, vs]) => el('section', { class: 'jb-grupo' },
    el('h3', { text: `${nomeDoGrupo(g)} — ${vs.length} vídeo(s)` }),
    el('div', { class: 'jb-grade' }, ...vs.sort((a, b) => (a.corte || 0) - (b.corte || 0)).map(cartao)))));
  mostrarSalvos();
}

export async function abrirBiblioteca() {
  const j = $('#janela-biblioteca');
  if (!j.open) j.showModal();
  $('#jb-resumo').textContent = 'Carregando os vídeos prontos…';
  try {
    videos = (await api.biblioteca()).videos || [];
  } catch (e) {
    videos = [];
    aviso(e.message, true);
  }
  desenhar();
  acompanhar();
}

export function montarBiblioteca() {
  $('#abrir-biblioteca').addEventListener('click', abrirBiblioteca);
  montarNuvem(mostrarSalvos);
  $('#jb-fechar').addEventListener('click', () => $('#janela-biblioteca').close());
  $('#jb-busca').addEventListener('input', desenhar);
  document.querySelectorAll('.jb-abas [data-aba]').forEach((t) => t.addEventListener('click', () => { aba = t.dataset.aba; desenhar(); }));
  $('#jb-pasta').addEventListener('click', () => api.abrirPasta('output').catch((e) => aviso(e.message, true)));
}
