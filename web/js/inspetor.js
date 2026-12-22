// Clique num bloco da linha do tempo para mudar o texto ou o tempo e renderizar de novo.
import { S } from './store.js';
import { $, el, tempo, escala } from './util.js';
import { api } from './api.js';
import { marcarSelecionado } from './timeline.js';

const caixa = $('#inspetor');
const NOMES = { cenas: 'Cena', apresentador: 'Apresentador', legendas: 'Legenda', destaques: 'Destaque', audio: 'Trilha' };

export function fecharInspetor() {
  caixa.hidden = true;
  marcarSelecionado(null);
}

document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !caixa.hidden) fecharInspetor(); });
document.addEventListener('pointerdown', (e) => {
  if (!caixa.hidden && !caixa.contains(e.target) && !e.target.closest('.bloco')) fecharInspetor();
});

export function abrirInspetor(faixaId, clipe, origem, { aoRenderizar }) {
  marcarSelecionado(faixaId, clipe.id);
  const rodando = S.exec === 'rodando' || S.exec === 'preparando';
  const campos = [];
  const erro = el('p', { class: 'erro', hidden: true });
  const efeito = faixaId === 'audio' && clipe.tipo === 'efeito';
  const somenteLeitura = faixaId === 'apresentador' || (faixaId === 'audio' && !efeito);
  let texto = null; let tipo = null; let midia = null; let ganho = null;
  if (faixaId === 'legendas' || (faixaId === 'destaques' && ['selo', 'carimbo', 'titulo', 'gancho'].includes(clipe.tipo))) {
    texto = el('textarea', {}, clipe.texto || '');
    campos.push(el('label', {}, 'Texto', texto));
  }
  if (faixaId === 'destaques') {
    tipo = el('select', {}, ...Object.entries(S.meta.estilos.fx).map(([id, f]) => el('option', { value: id, selected: id === clipe.tipo }, f.nome)));
    campos.push(el('label', {}, 'Tipo', tipo));
  }
  if (faixaId === 'cenas') {
    const acervo = (S.tl.fontes.broll || []);
    midia = el('select', {}, ...acervo.map((m) => el('option', { value: m.id, selected: clipe.midia && m.id === clipe.midia.id }, m.label)));
    campos.push(el('label', {}, 'Mídia', midia));
  }
  const ini = el('input', { type: 'number', step: '0.05', min: '0', value: clipe.inicio.toFixed(2), disabled: somenteLeitura });
  const fim = el('input', { type: 'number', step: '0.05', min: '0', value: clipe.fim.toFixed(2), disabled: somenteLeitura });
  campos.push(el('div', { class: 'linha2' }, el('label', {}, 'Início (s)', ini), el('label', {}, 'Fim (s)', fim)));
  if (faixaId === 'apresentador') campos.push(el('p', { style: { color: 'var(--apagado)', margin: '0 0 8px' }, text: `Trecho do vídeo bruto a partir de ${tempo(clipe.fonte_in)}. Os cortes saem do roteiro; refaça a edição para mudar.` }));
  if (efeito) {
    ganho = el('input', { type: 'number', step: '1', min: '-20', max: '12', value: String(clipe.ganho_db || 0) });
    campos.push(el('label', {}, 'Mais alto ou mais baixo (dB)', ganho));
  } else if (faixaId === 'audio') campos.push(el('p', { style: { color: 'var(--apagado)', margin: '0 0 8px' }, text: 'A trilha é mixada sozinha e abaixa quando alguém fala.' }));

  const mudancas = () => {
    const m = { inicio: Number(ini.value), fim: Number(fim.value) };
    if (texto) m.texto = texto.value.trim();
    if (tipo) m.tipo = tipo.value;
    if (ganho) m.ganho_db = Math.min(12, Math.max(-20, Number(ganho.value) || 0));
    if (midia) {
      const escolhida = S.tl.fontes.broll.find((x) => x.id === midia.value);
      if (escolhida) { m.midia = { id: escolhida.id, url: escolhida.url, tipo: escolhida.tipo, caminho: escolhida.caminho, duracao: escolhida.duracao, thumb: escolhida.thumb }; m.label = escolhida.label; }
    }
    return m;
  };
  const salvar = async (renderizar) => {
    erro.hidden = true;
    try {
      await api.editar(faixaId, clipe.id, mudancas());
      fecharInspetor();
      if (renderizar) aoRenderizar();
    } catch (e) { erro.textContent = e.message; erro.hidden = false; }
  };
  const apagar = async () => {
    try { await api.apagar(faixaId, clipe.id); fecharInspetor(); } catch (e) { erro.textContent = e.message; erro.hidden = false; }
  };
  const botoes = somenteLeitura ? [el('button', { type: 'button', class: 'botao', onclick: fecharInspetor }, 'Fechar')] : [
    el('button', { type: 'button', class: 'botao principal', disabled: rodando, onclick: () => salvar(false) }, 'Salvar'),
    el('button', { type: 'button', class: 'botao', disabled: rodando, onclick: () => salvar(true) }, 'Salvar e renderizar'),
    el('button', { type: 'button', class: 'botao perigo', disabled: rodando, onclick: apagar }, 'Excluir'),
  ];
  caixa.replaceChildren(el('h3', { text: `${efeito ? 'Efeito sonoro' : NOMES[faixaId]} · ${tempo(clipe.inicio)}–${tempo(clipe.fim)}` }), ...campos, erro,
    ...(rodando ? [el('p', { style: { color: 'var(--aviso)', margin: '0 0 6px', fontSize: '12px' }, text: 'Espere a edição terminar para mudar.' })] : []),
    el('div', { class: 'botoes' }, ...botoes));
  caixa.hidden = false;
  const r = origem.getBoundingClientRect();
  const e = escala(); const w = caixa.offsetWidth * e; const h = caixa.offsetHeight * e;
  caixa.style.left = `${Math.min(window.innerWidth - w - 10, Math.max(10, r.left)) / e}px`;
  caixa.style.top = `${Math.max(10, r.top - h - 10) / e}px`;
  (texto || ini).focus();
}
