// O diretor: toca os eventos dos agentes um por um como animações. Cada
// evento primeiro move o agente (até a linha da etapa, um item de cartão, a linha do tempo)
// e depois grava a mudança no estado, para a edição se montar na sua frente.
// Quando a fila cresce ou a tela fica para trás do trabalho de verdade, ele acelera sozinho.
import { S, aplicar } from './store.js';
import { $, sleep, reduzMovimento, tempo } from './util.js';
import * as ag from './agentes.js';
import * as cards from './cartoes.js';
import * as lt from './timeline.js';
import * as pv from './preview.js';
import * as pn from './paineis.js';
import * as cortes from './cortes.js';
import * as sons from './sons.js';

const fila = [];
let ocupado = false;
let velBase = 1;
let pularAte = 0;
let ui = null;
let animouCortes = 0;
let replay = false;
let legendasNaTela = 0;

// onde uma peça aparece na tela 9:16 (o diretor leva ela voando até lá)
function pontoNaTela(faixaId, c) {
  const r = $('#tela').getBoundingClientRect();
  const lay = S.meta.estilos.layout;
  if (faixaId === 'cenas') return { x: r.left + r.width / 2, y: r.top + r.height * 0.5 };
  if (faixaId === 'legendas') return { x: r.left + r.width / 2, y: r.top + r.height * lay.legenda_y };
  if (faixaId !== 'destaques') return null;
  if (c.tipo === 'selo') return { x: r.left + r.width / 2, y: r.top + r.height * lay.selo_y };
  if (c.tipo === 'carimbo') return { x: r.left + r.width / 2, y: r.top + r.height * 0.47 };
  if (c.tipo === 'titulo') return { x: r.left + r.width / 2, y: r.top + r.height * (lay.titulo_y + 0.03) };
  return null;
}

export function iniciarDiretor(funcoes) { ui = funcoes; }
export function velocidade(v) { velBase = v; }
export function pular() { pularAte = fila.length ? fila[fila.length - 1].id : 0; }
export const emReplay = () => replay;
export const pendentes = () => fila.length;

// Segundos entre um evento chegar e a tela mostrar ele. A revisão da edição não tem atraso: é no ritmo escolhido.
const atraso = () => (fila.length && fila[0].chegou ? (performance.now() - fila[0].chegou) / 1000 : 0);

function vel() {
  if (reduzMovimento()) return Infinity;
  const n = fila.length;
  let v = velBase;
  const a = atraso();
  if (a > 20) return Infinity;                 // muito atrás (ex.: a aba ficou escondida): mostra direto
  if (a > 2) v *= 1 + (a - 2) / 2;             // 4 s atrás = 2x, 10 s atrás = 5x
  if (n > 25) v *= 1.6;
  if (n > 80) v *= 2.2;
  if (n > 250) v *= 3;
  return v;
}
const D = (ms) => { const v = vel(); return v === Infinity ? 0 : ms / v; };

export function enfileirar(ev) {
  fila.push({ ...ev, chegou: performance.now() });
  if (!ocupado) processar();
}

export async function reproduzir(eventos) {
  fila.length = 0;
  replay = true;
  sons.silenciar(true);
  cards.fecharTodos();
  $('#terminal').replaceChildren();
  for (const ev of eventos) fila.push(ev);
  if (!ocupado) processar();
}

async function processar() {
  ocupado = true;
  while (fila.length) {
    const ev = fila.shift();
    const instantaneo = ev.id <= pularAte;
    try {
      if (instantaneo) { aplicarSemAnimar(ev); } else await tocar(ev);
    } catch (e) {
      console.error('animação falhou', ev, e);
      aplicarSemAnimar(ev);
    }
    if (!fila.length || ev.id === pularAte) ui.tudo();
  }
  ocupado = false;
  if (replay) { replay = false; sons.silenciar(false); ui.tudo(); }
  ag.repousar();
}

function aplicarSemAnimar(ev) {
  aplicar(ev);
  if (ev.tipo === 'log') pn.logTerminal(ev);
  if (ev.tipo === 'cartao') { if (ev.estado === 'abrir') cards.abrir(ev.cartao, ev.titulo, ev.agente); else cards.fechar(ev.cartao, true); }
  if (ev.tipo === 'item') cards.adicionar(ev.cartao, ev.item);
  if (ev.tipo === 'palavras') cards.transcrever(ev.palavras);
  if (ev.tipo === 'agente') ag.tarefa(ev.agente, ev.tarefa, ev.estado !== 'livre');
  if (ev.tipo === 'execucao' && ev.estado === 'inicio' && (ev.etapas || [])[0] === 'audio') { cards.fecharTodos(); }
}

const nomeAg = (id) => (S.meta.agentes[id] || {}).nome || id;

async function tocar(ev) {
  const a = ev.agente;
  // histórico de versões antigas: "cortes_fim" era também o nome do fim da rodada de cortes
  switch (ev.tipo === 'cortes_fim' && !ev.clipes ? 'cortes_prontos' : ev.tipo) {
    case 'execucao': {
      aplicar(ev);
      if (ev.estado === 'inicio') {
        sons.tocar('inicio');
        if ((ev.etapas || [])[0] === 'audio') { cards.fecharTodos(); $('#terminal').replaceChildren(); animouCortes = 0; legendasNaTela = 0; pv.mostrarFinal(false); }
        ag.falar(ev.etapas.length > 1 ? `Vou editar este vídeo em ${ev.etapas.length} etapas. Acompanhe aqui.` : 'Renderizando de novo com as suas mudanças.');
        ag.tarefa('jarvis', 'Distribuindo o trabalho', true);
      } else if (ev.estado === 'fim') {
        ag.falar(`Pronto! Vídeo editado${ev.segundos ? ` em ${tempo(ev.segundos, false)}` : ''}. Está na pasta output.`, 6000);
        setTimeout(() => cards.fecharTodos(true), 1800);
        ag.tarefa('jarvis', 'Vídeo pronto', false);
      } else if (ev.estado === 'erro') {
        ag.falar(`Parei: ${ev.erro || 'erro'}`, 8000);
        ag.tarefa('jarvis', 'Precisa de você', false);
      } else if (ev.estado === 'parado') ag.falar('Edição parada.');
      ui.status();
      ui.tudo();
      return;
    }
    case 'etapa': {
      aplicar(ev);
      pn.atualizarEtapas();
      const li = pn.linhaEtapa(ev.etapa);
      if (ev.estado === 'processando' && li) {
        const n = S.meta.etapas.findIndex((x) => x.id === ev.etapa) + 1;
        ag.tarefa('jarvis', `Etapa ${n} de ${S.meta.etapas.length}: ${nomeAg(a)}`, true);
        document.querySelectorAll('.etapa[aria-expanded="true"]').forEach((x) => x.setAttribute('aria-expanded', 'false'));
        const onde = () => ag.pontoEm(li.querySelector('button'), (r) => ({ x: r.left + 40, y: r.top + r.height / 2 }));
        ag.tarefa(a, 'Começando', true);
        await ag.seguir(a, onde, D(650));
        const p = onde();
        if (p) ag.clique(p.x, p.y, S.meta.agentes[a].cor);
        li.setAttribute('aria-expanded', 'true');
        await sleep(D(250));
      } else if (ev.estado === 'concluido' && li) {
        li.setAttribute('aria-expanded', 'false');
      }
      return;
    }
    case 'codigo': {
      pn.abrirAba('codigo');
      ag.seguir(a, () => ag.pontoEm($('#codigo'), (r) => ({ x: r.left + r.width * 0.7, y: r.top + 40 })), D(500));
      const digitar = pn.digitarCodigo(ev.etapa, vel() === Infinity ? 1000 : vel());
      await Promise.race([digitar, sleep(D(1400))]);
      return;
    }
    case 'agente': {
      aplicar(ev);
      ag.tarefa(a, ev.tarefa, ev.estado !== 'livre');
      if (ev.estado === 'livre') ag.voltar(a, D(700));
      return;
    }
    case 'log': {
      aplicar(ev);
      pn.logTerminal(ev);
      if (ev.nivel === 'erro') pn.abrirAba('terminal');
      return;
    }
    case 'fonte': {
      aplicar(ev);
      pv.carregarFonte(ev.fonte);
      pv.marcarAnalise(true, `${nomeAg(a)} lendo o vídeo bruto`);
      ui.tudo();
      await sleep(D(300));
      return;
    }
    case 'onda': {
      aplicar(ev);
      pn.revelarOnda(ev.faixa);
      ui.onda();
      await ag.seguir(a, () => ag.pontoEm($('#onda'), (r) => ({ x: r.left + 30, y: r.top + (ev.faixa === 'voz' ? 30 : 90) })), D(600));
      await sleep(D(500));
      lt.desenharTimeline();
      return;
    }
    case 'palavras': {
      aplicar(ev);
      const ultimo = cards.transcrever(ev.palavras);
      sons.tocar('tique');
      if (ultimo) { const r = ultimo.getBoundingClientRect(); ag.mover(a, r.right + 6, r.top + 6, D(220), 0.05); }
      if (!S.tl || !S.tl.cortes || !S.tl.cortes.length) { pv.irPara(ev.ate); pv.rotular(`${nomeAg(a)} ouvindo ${tempo(ev.ate, false)}`); }
      await sleep(D(Math.min(900, 60 * ev.palavras.length)));
      return;
    }
    case 'cartao': {
      aplicar(ev);
      if (ev.estado === 'abrir') {
        const p = ag.pos(a);
        cards.abrir(ev.cartao, ev.titulo, a, p);
        const c = cards.cartao(ev.cartao);
        if (c) { const r = c.getBoundingClientRect(); await ag.mover(a, r.left + r.width - 30, r.top + 16, D(420)); }
      } else { cards.fechar(ev.cartao); ag.recolher(); }
      return;
    }
    case 'item': {
      aplicar(ev);
      const e = cards.adicionar(ev.cartao, ev.item);
      if (e) { const r = e.getBoundingClientRect(); await ag.mover(a, r.right - 14, r.top + r.height / 2, D(200), 0.08); }
      await sleep(D(90));
      return;
    }
    case 'bruto': {
      const origem = cards.itemEl('bruto', 'principal');
      lt.desenharTimeline();
      aplicar(ev);
      lt.desenharTimeline();
      const destino = lt.pontoNaFaixa('apresentador', S.bruto.duracao * 0.1);
      await ag.carregar(a, origem, destino, { thumb: origem && origem.querySelector('img') && origem.querySelector('img').src }, D(900));
      lt.realcarBloco('apresentador', 'raw0');
      ui.onda();
      await sleep(D(300));
      return;
    }
    case 'corte': {
      animouCortes += 1;
      const anima = animouCortes <= 14 && vel() < 6;
      if (anima) {
        ag.ferramenta(a, '✂');
        const p = lt.pontoNaFaixa('apresentador', (ev.ini + ev.fim) / 2);
        await ag.mover(a, p.x, p.y - 4, D(320), 0.12);
        lt.mostrarCorte([ev.ini, ev.fim]);
        pv.irPara(ev.ini);
        ag.tarefa(a, `Cortando ${(ev.fim - ev.ini).toFixed(1)} s de ${ev.motivo}`, true);
        await sleep(D(260));
        sons.tocar('tesoura');
        ag.clique(p.x, p.y, S.meta.agentes[a].cor);
      }
      lt.mostrarCorte(null);
      aplicar(ev);
      lt.desenharTimeline();
      if (anima) await sleep(D(120));
      return;
    }
    case 'cortes_fim': {
      ag.ferramenta(a, null);
      const lane = document.querySelector('[data-faixa="apresentador"]');
      const antes = [...lane.querySelectorAll('.bloco.bruto')].map((b) => b.getBoundingClientRect());
      aplicar(ev);
      pv.marcarAnalise(false);
      lt.desenharTimeline();
      const depois = [...lane.querySelectorAll('.bloco')];
      const dur = D(750);
      if (dur > 0) {
        depois.forEach((b, i) => {
          const r0 = antes[i];
          if (!r0) return;
          const r1 = b.getBoundingClientRect();
          b.style.transformOrigin = '0 50%';
          b.animate([{ transform: `translateX(${r0.left - r1.left}px) scaleX(${r0.width / Math.max(1, r1.width)})` }, { transform: 'none' }],
            { duration: dur, easing: 'cubic-bezier(.3,.9,.3,1)' });
        });
        ag.tarefa(a, `Juntando os trechos: ${tempo(ev.duracao, false)} de vídeo`, true);
        await sleep(dur);
      }
      pv.irPara(0);
      ui.tudo();
      return;
    }
    case 'secao': {
      const origem = cards.itemEl('roteiro', ev.secao.id);
      const destino = lt.pontoNaFaixa('capitulos', ev.secao.inicio + Math.min(1, (ev.secao.fim - ev.secao.inicio) / 3));
      await ag.carregar(a, origem, destino, { texto: ev.secao.titulo }, D(650));
      cards.marcarUsado('roteiro', ev.secao.id);
      aplicar(ev);
      lt.desenharTimeline();
      pn.atualizarEtapas();
      ui.trechos();
      return;
    }
    case 'clipe': {
      const c = ev.clipe;
      const de = ev.de;
      const origem = de ? cards.itemEl(de.cartao, de.item) : null;
      if (origem || ev.agente === 'voce' || ev.agente === 'claude') {
        const destino = lt.pontoNaFaixa(ev.faixa, c.inicio + Math.min(0.4, (c.fim - c.inicio) / 3));
        const leve = ev.faixa === 'legendas' || c.tipo === 'efeito';
        const img = origem && origem.querySelector('img');
        await ag.carregar(a, origem, destino, img ? { thumb: img.src } : { texto: (c.texto || c.label || c.tipo || '').replace('\n', ' ').slice(0, 28) }, D(leve ? 420 : 720));
        if (de) cards.marcarUsado(de.cartao, de.item);
      }
      aplicar(ev);
      lt.desenharTimeline();
      lt.realcarBloco(ev.faixa, c.id);
      if (ev.faixa === 'audio') pv.carregarMusica();
      pv.irPara(Math.min(c.fim - 0.05, c.inicio + (ev.faixa === 'cenas' ? 0.6 : 0.12)));
      // depois ela entra no próprio vídeo: a peça voa da linha do tempo para a prévia
      const naTela = pontoNaTela(ev.faixa, c);
      const bloco = lt.blocoEl(ev.faixa, c.id);
      if (naTela && bloco && (ev.faixa !== 'legendas' || legendasNaTela++ < 3)) {
        const img = bloco.querySelector('img');
        await ag.carregar(a, bloco, naTela, img ? { thumb: img.src } : { texto: (c.texto || c.label || '').replace('\n', ' ').slice(0, 28) }, D(520));
      }
      await sleep(D(ev.faixa === 'legendas' || c.tipo === 'efeito' ? 60 : 220));
      return;
    }
    case 'clipe_mudou':
    case 'clipe_removido': {
      const id = ev.tipo === 'clipe_mudou' ? ev.clipe.id : ev.id_clipe;
      const b = lt.blocoEl(ev.faixa, id);
      if (b) { ag.tarefa(a, ev.tipo === 'clipe_mudou' ? 'Ajustando um bloco' : 'Tirando um bloco', true); await ag.visitar(a, b, D(600)); }
      aplicar(ev);
      lt.desenharTimeline();
      if (ev.tipo === 'clipe_mudou') { lt.realcarBloco(ev.faixa, id, 'mudou'); pv.irPara(ev.clipe.inicio + 0.05); }
      ui.preview();
      setTimeout(() => { ag.tarefa(a, '', false); ag.voltar(a, 600); }, 900);
      return;
    }
    case 'mixagem': {
      aplicar(ev);
      await ag.seguir(a, () => ag.pontoEm(document.querySelector('.mixer'), (r) => ({ x: r.left + r.width * 0.6, y: r.top + 20 })), D(550));
      pn.sincronizarControles();
      lt.desenharTimeline();
      await sleep(D(350));
      return;
    }
    case 'checagem': {
      aplicar(ev);
      const e = cards.adicionar('conferencia', { id: ev.checagem.id, label: ev.checagem.label, detalhe: ev.checagem.detalhe, ok: ev.checagem.ok });
      if (e) { const r = e.getBoundingClientRect(); await ag.mover(a, r.right - 16, r.top + r.height / 2, D(260), 0.06); }
      pn.atualizarExportacao();
      await sleep(D(160));
      return;
    }
    case 'render': {
      aplicar(ev);
      pn.atualizarExportacao();
      pn.progressoTerminal(ev);
      cards.contador(ev);
      if (ev.fase === 'Renderizando' && ev.quadros) {
        pv.irPara((ev.quadro / ev.quadros) * (S.tl ? S.tl.projeto.duracao : 0));
        pv.rotular(`Renderizando quadro ${ev.quadro.toLocaleString('pt-BR')} / ${ev.quadros.toLocaleString('pt-BR')}`);
      } else if (ev.fase && ev.fase !== 'Pronto') pv.rotular(ev.fase);
      return;
    }
    case 'render_fim': {
      aplicar(ev);
      pv.rotular(null);
      pn.atualizarExportacao();
      pn.atualizarEtapas();
      if (!replay) { pv.mostrarFinal(true); sons.tocar('pronto'); }
      return;
    }
    case 'estado': {
      aplicar(ev);
      ui.tudo();
      return;
    }
    case 'ajustes': {
      aplicar(ev);
      pn.sincronizarControles();
      ui.preview();
      lt.desenharTimeline();
      return;
    }
    case 'cortes_inicio':
    case 'cortes_plano':
    case 'corte_inicio':
    case 'corte_pronto':
    case 'cortes_prontos': {
      if (ev.tipo === 'cortes_inicio') { S.exec = 'rodando'; cards.fecharTodos(); ui.status(); }
      const fala = cortes.evento(ev);
      if (fala) ag.falar(fala, 5000);
      if (ev.tipo === 'cortes_inicio') ag.tarefa('jarvis', 'A.I.D.A. está garimpando o vídeo longo', true);
      return;
    }
    default:
      aplicar(ev);
  }
}

export function ocupadoAgora() { return ocupado; }
