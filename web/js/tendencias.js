// Tendências: o que o G.R.I.O.T. achou que estão procurando do jogo, já em forma de título, descrição e hashtags para copiar.
import { api } from './api.js';
import { S } from './store.js';
import { $, el, aviso, copiar } from './util.js';

let pesquisando = false;

const numero = (n) => Number(n || 0).toLocaleString('pt-BR');
const botaoCopiar = (nome, texto, rotulo) => (texto ? el('button', { type: 'button', class: 'botao', text: nome, onclick: () => copiar(texto, rotulo) }) : null);
const secao = (titulo, nota, ...filhos) => el('section', { class: 'tn-secao' }, el('h3', { text: titulo }), nota ? el('p', { class: 'tn-nota', text: nota }) : null, ...filhos);

function cartaoDoTema(t) {
  return el('article', { class: 'tn-tema' },
    el('div', { class: 'tn-busca' }, el('span', { class: 'tn-lupa', 'aria-hidden': 'true', text: '⌕' }), el('b', { text: t.busca }), el('small', { text: t.situacao })),
    el('p', { class: 'tn-titulo', text: t.titulo }),
    el('p', { class: 'tn-desc', text: t.youtube }),
    el('div', { class: 'jb-botoes' },
      botaoCopiar('Copiar título', t.titulo, 'Título'),
      botaoCopiar('Instagram', t.instagram, 'Descrição do Instagram'),
      botaoCopiar('YouTube', t.youtube, 'Descrição do YouTube'),
      botaoCopiar('TikTok', t.tiktok, 'Descrição do TikTok')));
}

function quandoFoi(segundos) {
  if (!segundos) return '';
  const min = Math.max(0, Math.round((Date.now() / 1000 - segundos) / 60));
  if (min < 1) return 'agora mesmo';
  if (min < 60) return `há ${min} min`;
  return min < 48 * 60 ? `há ${Math.round(min / 60)} h` : `há ${Math.round(min / 1440)} dias`;
}

function desenhar(i) {
  const redes = [['Instagram', i.hashtags.instagram], ['YouTube', i.hashtags.youtube], ['TikTok', i.hashtags.tiktok]];
  $('#tn-resumo').textContent = [i.aviso, i.quando ? `Pesquisado ${quandoFoi(i.quando)} no YouTube Brasil. Os cortes novos já usam o que combina com eles.` : '']
    .filter(Boolean).join(' ');
  $('#tn-corpo').replaceChildren(
    secao('Hashtags', 'Poucas e certas: de 4 a 5 por vídeo. No YouTube, as 3 primeiras aparecem perto do título.',
      el('div', { class: 'tn-redes' }, ...redes.map(([nome, tags]) => el('div', { class: 'tn-rede' }, el('b', { text: nome }), el('p', { text: tags }),
        botaoCopiar('Copiar', tags, `Hashtags do ${nome}`))))),
    i.temas.length ? secao(`O que mais procuram de ${i.jogo}`,
      'Use só o que aparece no vídeo. O YouTube pode remover vídeo com título ou hashtag que não combina.',
      el('div', { class: 'tn-grade' }, ...i.temas.map(cartaoDoTema))) : null,
    i.vistos.length ? secao('Shorts mais vistos da semana', 'Para ver o que está funcionando. Os títulos são de outros criadores: use como ideia, sem copiar.',
      el('ol', { class: 'tn-lista' }, ...i.vistos.map((v) => el('li', {}, el('a', { href: v.url, target: '_blank', rel: 'noopener noreferrer', text: v.titulo }),
        el('small', { text: `${numero(v.vistas)} visualizações${v.hashtags.length ? ` · ${v.hashtags.join(' ')}` : ''}` }))))) : null,
    secao('Títulos prontos', 'Um para cada tipo de momento, sem palavrão e com até 100 caracteres.',
      el('ul', { class: 'tn-lista' }, ...i.titulos.map((t) => el('li', { class: 'tn-linha' }, el('span', {}, t.titulo, el('small', { text: t.situacao })),
        botaoCopiar('Copiar', t.titulo, 'Título'))))),
    i.alta.length ? secao('Em alta no Google Brasil', null, el('p', { class: 'tn-desc', text: i.alta.join(' · ') })) : null,
    i.outras.length ? secao('Também procuram', 'Só para dar ideia: pode ter nome de outro criador, então não vai sozinho para o título.',
      el('p', { class: 'tn-desc', text: i.outras.join(' · ') })) : null);
}

async function pesquisar() {
  const jogo = $('#tn-jogo').value.trim();
  if (pesquisando) return;
  if (jogo.length < 2) { aviso('Escreva o nome do jogo.', true); return; }
  pesquisando = true;
  $('#tn-pesquisar').disabled = true;
  $('#tn-resumo').textContent = `G.R.I.O.T. pesquisando o que procuram de ${jogo}…`;
  try {
    desenhar((await api.pesquisarTendencias(jogo)).ideias);
  } catch (e) {
    $('#tn-resumo').textContent = 'A pesquisa não deu certo.';
    aviso(e.message, true);
  } finally {
    pesquisando = false;
    $('#tn-pesquisar').disabled = false;
  }
}

async function verCanal() {
  const link = $('#tn-canal').value.trim();
  if (!link) { aviso('Cole o link do seu canal do YouTube.', true); return; }
  const alvo = $('#tn-canal-lista');
  alvo.replaceChildren(el('p', { class: 'tn-nota', text: 'Lendo os últimos vídeos do canal…' }));
  try {
    const c = await api.canalTendencias(link);
    alvo.replaceChildren(
      el('p', { class: 'tn-canal-nome' }, el('b', { text: c.nome }), ` · últimos ${c.videos.length} vídeos, do que mais rende por dia para o que menos rende`),
      ...c.leitura.map((f) => el('p', { class: 'tn-leitura', text: f })),
      el('ol', { class: 'tn-lista' }, ...c.videos.map((v) => el('li', {}, el('a', { href: v.url, target: '_blank', rel: 'noopener noreferrer', text: v.titulo }),
        el('small', { text: `${numero(v.vistas)} visualizações · ${numero(Math.round(v.por_dia))} por dia` }),
        v.restrito ? el('small', { class: 'tn-restrito', text: 'restrição de idade' }) : null))));
  } catch (e) {
    alvo.replaceChildren(el('p', { class: 'tn-nota', text: e.message }));
  }
}

export async function abrirTendencias() {
  const j = $('#janela-tendencias');
  if (!j.open) j.showModal();
  try {
    const d = await api.tendencias($('#tn-jogo').value.trim());
    $('#tn-jogos').replaceChildren(...d.jogos.map((n) => new Option(n, n)));
    if (!$('#tn-jogo').value) $('#tn-jogo').value = d.jogo;
    if (!$('#tn-canal').value) $('#tn-canal').value = d.canal || '';
    if (d.ideias) desenhar(d.ideias);
    if (!d.ideias || Date.now() / 1000 - d.ideias.quando > 12 * 3600) await pesquisar();
  } catch (e) {
    $('#tn-resumo').textContent = 'Não consegui abrir as tendências.';
    aviso(/not a function/i.test(e.message) ? 'O navegador está com uma versão antiga do programa. Aperte Ctrl+F5 para atualizar a página.' : e.message, true, 8000);
  }
}

export function montarTendencias() {
  $('#abrir-tendencias').addEventListener('click', () => {
    if (!$('#tn-jogo').value && S.projeto && S.projeto.jogo) $('#tn-jogo').value = S.projeto.jogo;
    abrirTendencias();
  });
  $('#tn-fechar').addEventListener('click', () => $('#janela-tendencias').close());
  $('#tn-form').addEventListener('submit', (e) => { e.preventDefault(); pesquisar(); });
  $('#tn-form-canal').addEventListener('submit', (e) => { e.preventDefault(); verCanal(); });
}
