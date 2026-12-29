// O estado do sistema, remontado a partir dos eventos dos agentes.
// `aplicar(ev)` é o único jeito de a linha do tempo mudar nesta página: o
// diretor chama no momento em que uma animação termina (um bloco cai, um corte
// fecha), então o que você vê é sempre o que os agentes já fizeram.
export const S = {
  meta: null,            // agentes, etapas, faixas, estilos, ia
  projeto: null,
  tl: null,              // timeline.json, do jeito que está até agora
  exec: 'parado',
  etapas: {},            // id -> { estado, detalhe, segundos }
  tarefas: {},           // agente -> { tarefa, estado }
  palavras: [],          // transcrição no tempo do bruto
  bruto: null,           // { duracao, removidos: [[a, b]] } enquanto os silêncios são cortados
  cartoes: {},           // id -> { titulo, agente, itens: [] }
  render: null,          // { fase, quadro, quadros }
  saida: null,
  checagens: [],
  mixagem: null,
  log: [],
};

export function iniciarMeta(estado) {
  S.meta = {
    agentes: estado.agentes, etapas: estado.etapas, faixas: estado.faixas, estilos: estado.estilos, ia: estado.ia,
  };
  S.projeto = estado.projeto;
  S.tl = estado.timeline || null;
  S.exec = estado.estado;
  S.cortes = estado.cortes || [];
  if (S.tl) {
    for (const e of S.meta.etapas) S.etapas[e.id] = { estado: 'concluido' };
    S.checagens = S.tl.conferencia || [];
    if (S.tl.render && S.tl.render.estado === 'pronto') S.saida = S.tl.render;
  }
}

function tlVazio(fonte) {
  return {
    versao: 1,
    projeto: { nome: S.projeto ? S.projeto.nome : '', largura: 1080, altura: 1920, fps: 30, duracao: 0 },
    fontes: { principal: fonte, broll: [], musica: null },
    transcricao: { palavras: [], regioes_fala: [] },
    roteiro: { titulo: [], secoes: [] },
    cortes: [],
    faixas: S.meta.faixas.map((f) => ({ ...f, clipes: [] })),
    ondas: {},
    estilo: { ...(S.projeto && S.projeto.estilo) },
    audio: { ...(S.projeto && S.projeto.audio) },
    apresentador: { ...(S.projeto && S.projeto.apresentador) },
    conferencia: [],
    render: { estado: 'parado' },
  };
}

export const faixa = (id) => S.tl && S.tl.faixas.find((f) => f.id === id);
export const duracao = () => (S.bruto ? S.bruto.duracao : (S.tl && S.tl.projeto.duracao) || 0);

export function reiniciar() {
  S.tl = null; S.etapas = {}; S.tarefas = {}; S.palavras = []; S.bruto = null; S.cartoes = {};
  S.render = null; S.saida = null; S.checagens = []; S.mixagem = null; S.log = [];
}

export function aplicar(ev) {
  switch (ev.tipo) {
    case 'execucao':
      if (ev.estado === 'inicio') {
        const reinicia = (ev.etapas || [])[0] === 'audio';
        if (reinicia) reiniciar();
        for (const e of ev.etapas || []) S.etapas[e] = { estado: 'aguardando' };
        S.exec = 'rodando';
      } else S.exec = ev.estado === 'fim' ? 'pronto' : ev.estado;
      break;
    case 'etapa':
      S.etapas[ev.etapa] = { ...(S.etapas[ev.etapa] || {}), estado: ev.estado, detalhe: ev.detalhe, segundos: ev.segundos };
      break;
    case 'agente':
      S.tarefas[ev.agente] = { tarefa: ev.tarefa, estado: ev.estado };
      break;
    case 'log':
      S.log.push(ev);
      break;
    case 'fonte':
      S.tl = tlVazio(ev.fonte);
      break;
    case 'onda':
      if (S.tl) S.tl.ondas[ev.faixa] = { picos: ev.picos, duracao: ev.duracao };
      break;
    case 'palavras':
      S.palavras.push(...ev.palavras);
      break;
    case 'cartao':
      if (ev.estado === 'abrir') S.cartoes[ev.cartao] = { titulo: ev.titulo, agente: ev.agente, itens: [] };
      else delete S.cartoes[ev.cartao];
      break;
    case 'item':
      if (S.cartoes[ev.cartao]) S.cartoes[ev.cartao].itens.push(ev.item);
      break;
    case 'bruto':
      S.bruto = { duracao: ev.duracao, removidos: [] };
      break;
    case 'corte':
      if (S.bruto) S.bruto.removidos.push([ev.ini, ev.fim]);
      break;
    case 'cortes_fim':
      S.bruto = null;
      if (S.tl && ev.clipes) {
        S.tl.cortes = ev.cortes;
        S.tl.projeto.duracao = ev.duracao;
        faixa('apresentador').clipes = ev.clipes;
      }
      break;
    case 'secao':
      if (S.tl) S.tl.roteiro.secoes.push(ev.secao);
      break;
    case 'clipe': {
      const f = faixa(ev.faixa);
      if (f && !f.clipes.some((c) => c.id === ev.clipe.id)) { f.clipes.push(ev.clipe); f.clipes.sort((a, b) => a.inicio - b.inicio); }
      break;
    }
    case 'clipe_mudou': {
      const f = faixa(ev.faixa);
      const c = f && f.clipes.find((x) => x.id === ev.clipe.id);
      if (c) Object.assign(c, ev.clipe);
      break;
    }
    case 'clipe_removido': {
      const f = faixa(ev.faixa);
      if (f) f.clipes = f.clipes.filter((x) => x.id !== ev.id_clipe);
      break;
    }
    case 'mixagem':
      S.mixagem = ev;
      if (S.tl) { S.tl.audio.voz_lufs = ev.voz_lufs; S.tl.audio.ducking_trechos = ev.ducking; }
      break;
    case 'checagem':
      S.checagens = S.checagens.filter((c) => c.id !== ev.checagem.id).concat([ev.checagem]);
      break;
    case 'render':
      S.render = { fase: ev.fase, quadro: ev.quadro, quadros: ev.quadros, velocidade: ev.velocidade };
      break;
    case 'render_fim':
      S.saida = ev;
      S.render = null;
      if (S.tl) S.tl.render = { ...ev, estado: 'pronto' };
      break;
    case 'ajustes':
      if (S.tl) { Object.assign(S.tl.estilo, ev.estilo); Object.assign(S.tl.audio, ev.audio); }
      break;
    case 'estado':
      S.tl = ev.timeline;
      S.bruto = null;
      break;
    default:
  }
}
