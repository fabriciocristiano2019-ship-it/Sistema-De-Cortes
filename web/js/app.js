// Sistema de Cortes: liga a página, ouve os agentes e deixa você editar.
import { api, ouvir } from './api.js';
import { S, iniciarMeta, reiniciar } from './store.js';
import { $, $$, aviso, el } from './util.js';
import * as ag from './agentes.js';
import * as lt from './timeline.js';
import * as pv from './preview.js';
import * as pn from './paineis.js';
import * as dr from './diretor.js';
import { abrirInspetor } from './inspetor.js';
import { montarGrafo } from './grafo.js';
import * as cortes from './cortes.js';
import { montarConfig } from './config.js';
import { montarSons } from './sons.js';
import { montarBiblioteca } from './biblioteca.js';
import { montarTendencias } from './tendencias.js';

const ESTADOS = { parado: 'Parado', preparando: 'Preparando', rodando: 'Editando ao vivo', pronto: 'Pronto', erro: 'Erro' };

function status() {
  const s = $('#status');
  s.dataset.estado = S.exec;
  s.querySelector('b').textContent = ESTADOS[S.exec] || S.exec;
  const rodando = S.exec === 'rodando' || S.exec === 'preparando';
  $('#renderizar').disabled = rodando || !S.tl || !S.tl.projeto.duracao;
  $('#demo').disabled = rodando;
  $('#novo-video').setAttribute('aria-disabled', String(rodando));
  $('#projeto-nome').textContent = (S.tl && S.tl.projeto.nome) || (S.projeto && S.projeto.nome) || '';
}

function trechos() {
  const sel = $('#trechos');
  const secoes = (S.tl && S.tl.roteiro && S.tl.roteiro.secoes) || [];
  sel.replaceChildren(new Option('Assuntos', ''), ...secoes.map((s) => new Option(s.titulo, String(s.inicio))));
}

let ondaAnimando = false;
function onda() {
  if (ondaAnimando) return;
  ondaAnimando = true;
  const quadro = () => {
    const continua = pn.desenharOnda(pv.tempoAtual());
    if (continua) requestAnimationFrame(quadro); else ondaAnimando = false;
  };
  requestAnimationFrame(quadro);
}

function tudo() {
  status();
  pn.atualizarEtapas();
  lt.desenharTimeline();
  pv.atualizarPreview();
  pn.sincronizarControles();
  pn.atualizarExportacao();
  trechos();
  onda();
  $('#vazio').hidden = !!(S.tl && S.tl.fontes && S.tl.fontes.principal) || S.exec === 'rodando' || S.exec === 'preparando';
}

async function renderizar() {
  const q = document.querySelector('input[name=qualidade]:checked');
  try { await api.render(q ? q.value : 'alta'); } catch (e) { aviso(e.message, true); }
}

async function enviar(arquivo) {
  if (!arquivo) return;
  if (!arquivo.type.startsWith('video/') && !/\.(mp4|mov|mkv|webm|m4v|avi)$/i.test(arquivo.name)) { aviso('Escolha um arquivo de vídeo.', true); return; }
  const escolha = await cortes.perguntar(arquivo);      // a janela de opções: quantos cortes, de quanto tempo
  $('#novo-video input').value = '';
  if (!escolha) return;
  aviso(`Enviando ${arquivo.name}… 0%`, false, 600000);
  try {
    await api.enviar(arquivo, 'video', (f) => aviso(`Enviando ${arquivo.name}… ${Math.round(f * 100)}%`, false, 600000));
    aviso(escolha.quantidade > 1 ? `Vídeo recebido. A A.I.D.A. vai escolher ${escolha.quantidade} cortes.` : 'Vídeo recebido. Os agentes vão começar.');
    await api.rodar({ cortes: { quantidade: escolha.quantidade, duracao: escolha.duracao }, jogo: escolha.jogo });
  } catch (e) { aviso(e.message, true, 8000); }
}

async function iniciar() {
  const estado = await api.estado();
  iniciarMeta(estado);
  pn.montarPipeline();
  pn.montarDireita({ renderizar });
  lt.montarTimeline({
    clicar: (faixaId, clipe, elm) => abrirInspetor(faixaId, clipe, elm, { aoRenderizar: renderizar }),
    buscar: (t) => pv.irPara(t),
  });
  pv.montarPreview({ mudouTempo: (t) => { lt.moverAgulha(t); if (!ondaAnimando) pn.desenharOnda(t); pn.tempoDaModulacao(t); } });
  ag.montarAgentes();
  montarGrafo();
  montarSons();
  montarBiblioteca();
  montarTendencias();
  montarConfig();
  cortes.montarCortes({
    rodar: async () => {
      try { await api.rodar({ cortes: cortes.opcoes() }); } catch (e) { aviso(e.message, true, 8000); }
    },
  });
  dr.iniciarDiretor({ tudo, status, onda, trechos, preview: () => pv.atualizarPreview() });
  tudo();
  ag.repousar(true);

  // fluxo ao vivo: tudo o que vier depois do que a página já mostra
  const fluxo = ouvir(estado.ultimo_evento, (ev) => dr.enfileirar(ev));

  $$('.velocidade [data-vel]').forEach((b) => b.addEventListener('click', () => {
    $$('.velocidade [data-vel]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    dr.velocidade(Number(b.dataset.vel));
  }));
  $('#pular').addEventListener('click', () => dr.pular());
  $('#rever').addEventListener('click', async () => {
    const { eventos } = await api.todos();
    if (!eventos.length) { aviso('Ainda não há edição para rever.'); return; }
    reiniciar();
    S.tl = null;
    tudo();
    dr.reproduzir(eventos);
  });
  $('#demo').addEventListener('click', async () => {
    try { await api.rodar({ demo: true }); } catch (e) { aviso(e.message, true); }
  });
  $('#novo-video input').addEventListener('change', (e) => enviar(e.target.files[0]));
  // janela de início: o sistema abre direto em "Novo vídeo"
  const inicio = $('#janela-inicio');
  const zona = $('#ji-zona');
  const escolher = (arquivo) => { if (arquivo) { inicio.close(); enviar(arquivo); } };
  $('#ji-arquivo').addEventListener('change', (e) => { escolher(e.target.files[0]); e.target.value = ''; });
  zona.addEventListener('dragover', (e) => { e.preventDefault(); zona.classList.add('arrastando'); });
  zona.addEventListener('dragleave', () => zona.classList.remove('arrastando'));
  zona.addEventListener('drop', (e) => { e.preventDefault(); zona.classList.remove('arrastando'); escolher(e.dataTransfer.files[0]); });
  $('#ji-fechar').addEventListener('click', () => inicio.close());
  $('#ji-demo').addEventListener('click', async () => {
    inicio.close();
    try { await api.rodar({ demo: true }); } catch (e) { aviso(e.message, true); }
  });
  if (S.exec !== 'rodando' && S.exec !== 'preparando') inicio.showModal();

  // botão "Fechar o programa"
  const sair = $('#janela-sair');
  $('#desligar').addEventListener('click', () => {
    const rodando = S.exec === 'rodando' || S.exec === 'preparando';
    $('#js-aviso').textContent = rodando
      ? 'Uma edição está em andamento e vai ser interrompida. Os vídeos já prontos continuam na pasta output.'
      : 'Os vídeos prontos continuam na pasta output.';
    sair.showModal();
  });
  $('#js-cancelar').addEventListener('click', () => sair.close());
  $('#js-confirmar').addEventListener('click', async () => {
    fluxo.fechar();
    try { await api.desligar(); } catch { /* o servidor já pode ter fechado */ }
    sair.close();
    document.body.append(el('div', { class: 'tela-fechada' },
      el('b', { text: 'O Sistema de Cortes foi fechado.' }),
      el('span', { text: 'Pode fechar esta aba. Para abrir de novo, use o atalho na Área de Trabalho.' })));
    setTimeout(() => window.close(), 400);
  });
  $('#ver-final').addEventListener('click', () => pv.mostrarFinal($('#ver-final').textContent.startsWith('Ver')));
  $('#trechos').addEventListener('change', (e) => { if (e.target.value !== '') pv.irPara(Number(e.target.value)); });
  const tela = $('#tela');
  tela.addEventListener('dragover', (e) => { e.preventDefault(); tela.classList.add('arrastando'); });
  tela.addEventListener('dragleave', () => tela.classList.remove('arrastando'));
  tela.addEventListener('drop', (e) => { e.preventDefault(); tela.classList.remove('arrastando'); enviar(e.dataTransfer.files[0]); });
  document.addEventListener('estudio:ajuste', () => { pv.atualizarPreview(); lt.desenharTimeline(); });
  document.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && !['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(document.activeElement.tagName)) {
      e.preventDefault();
      if (pv.estaTocando()) pv.pausar(); else pv.tocar();
    }
  });
}

window.estudio = { S };
iniciar().catch((e) => { console.error(e); aviso(`Não consegui abrir o sistema: ${e.message}`, true, 20000); });
