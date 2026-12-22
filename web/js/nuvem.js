// Biblioteca salva no GitHub: o painel que liga o repositório do dono e mostra o andamento.
// A chave é digitada aqui, vai só para o .env deste computador e o servidor nunca a devolve.
import { api } from './api.js';
import { $, el, aviso } from './util.js';

let estado = null;             // o que o servidor contou (exemplo: true na demonstração da internet, que não pede chave)
let relogio = null;
let aoSalvar = () => {};       // a Biblioteca mostra o botão "No GitHub" nos vídeos que já foram
let trocando = false;          // formulário aberto para trocar a chave

export const linkNoGithub = (chave) => (estado && estado.links && estado.links[chave]) || '';

const botao = (texto, classe, fn) => el('button', { type: 'button', class: `botao ${classe}`, text: texto, onclick: fn });

async function fazer(acao, corpo, texto) {
  try {
    const novo = await api.mudarNuvem(acao, corpo);
    if (novo.confirmar_publico) return novo;     // repositório público: quem decide é o dono
    receber(novo);
    clearTimeout(relogio);
    relogio = setTimeout(acompanhar, 500);       // o envio começa logo depois: mostra o andamento sem esperar
    if (texto) aviso(texto);
    return true;
  } catch (e) {
    aviso(e.message, true, 9000);
    return false;
  }
}

// O repositório está público: explica o que isso quer dizer e deixa o dono escolher. A chave fica só na memória da página.
function perguntar(chave, ajustes) {
  const tentar = async (publico) => {
    const r = await fazer('ligar', { chave, publico }, 'Ligado! A Biblioteca está sendo salva no GitHub.');
    if (r === true) { trocando = false; desenhar(true); } else if (r && r.confirmar_publico) aviso('O repositório ainda está público.', true);
  };
  $('#jb-nuvem').replaceChildren(el('div', { class: 'nv-publico', role: 'alert' },
    el('b', { text: 'Seu repositório está público.' }),
    el('p', { text: 'Qualquer pessoa vai poder ver e baixar todos os vídeos da Biblioteca, até os que você ainda não aprovou. Para só você ver, abra o GitHub, vá até o fim da página (Danger Zone), clique em “Change visibility” e escolha “Make private”.' }),
    el('div', { class: 'nv-linha' },
      el('a', { class: 'botao', href: ajustes, target: '_blank', rel: 'noopener', text: 'Abrir no GitHub' }),
      botao('Já deixei privado', 'principal', () => tentar(false)),
      botao('Salvar assim mesmo, público', 'discreto', () => tentar(true)),
      botao('Cancelar', 'discreto', () => desenhar(true)))));
}

function formulario(comPassos) {
  const campo = el('input', { type: 'password', id: 'nv-chave', placeholder: 'Cole a chave aqui (começa com github_pat_)', 'aria-label': 'Chave do GitHub',
    autocomplete: 'off', spellcheck: 'false', maxlength: '300' });
  const ligar = el('button', { type: 'submit', class: 'botao principal', text: 'Ligar' });
  const form = el('form', { class: 'nv-form' }, campo, ligar);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const chave = campo.value.trim();
    if (!chave) { campo.focus(); return; }
    ligar.disabled = true;
    ligar.textContent = 'Conferindo…';
    const certo = await fazer('ligar', { chave }, 'Ligado! A Biblioteca está sendo salva no GitHub.');
    if (certo === true) { trocando = false; desenhar(true); return; }
    if (certo && certo.confirmar_publico) { perguntar(chave, certo.ajustes); return; }
    ligar.disabled = false;
    ligar.textContent = 'Ligar';
  });
  return el('ol', { class: 'nv-passos' },
    el('li', {}, el('a', { class: 'botao', href: estado.criar_chave, target: '_blank', rel: 'noopener', text: comPassos ? 'Criar a chave' : 'Criar outra chave' }),
      el('span', { text: 'Em “Repository access”, escolha “Only select repositories” e marque Sistema-De-Cortes. Clique em “Generate token” e copie a chave.' })),
    el('li', {}, form, el('span', { text: 'A chave fica só neste computador e só mexe nesse repositório. Não mande ela para ninguém.' })));
}

function andamento() {
  const { salvos, total, fase, video, feito, erro, pausada, faltam_mb: falta } = estado;
  const conta = `${salvos} de ${total} vídeo(s) salvos no GitHub`;
  if (erro) return { texto: conta, detalhe: erro, classe: 'erro' };
  if (pausada) return { texto: conta, detalhe: 'Pausado. Clique em Continuar para voltar a salvar.' };
  if (fase === 'salvando') return { texto: conta, detalhe: `Salvando agora: ${video}${feito > 0 && feito < 1 ? ` (${Math.round(feito * 100)}%)` : ''}. Pode continuar usando o programa.` };
  if (salvos < total) return { texto: conta, detalhe: `Faltam ${falta} MB.` };
  return { texto: conta, detalhe: 'Tudo salvo. Os próximos cortes vão sozinhos quando ficarem prontos.', classe: 'certo' };
}

function desligar(b) {
  if (b.dataset.certeza) { fazer('desligar', {}, 'Desligado. O que já foi salvo continua no seu GitHub.'); return; }
  b.dataset.certeza = '1';
  b.textContent = 'Desligar mesmo?';
  setTimeout(() => { delete b.dataset.certeza; b.textContent = 'Desligar'; }, 4000);
}

let desenhado = '';

function desenhar(forcar = false) {
  const b = $('#jb-github');
  b.textContent = !estado || !estado.ligada ? 'Salvar no GitHub' : `GitHub: ${estado.salvos} de ${estado.total}`;
  b.classList.toggle('nv-erro', !!(estado && estado.ligada && estado.erro));
  const painel = $('#jb-nuvem');
  if (painel.hidden || !estado) return;
  // o painel só é montado de novo quando muda de forma: quem está colando a chave não perde o que digitou
  const forma = estado.ligada ? `ligada-${estado.pausada}-${!!estado.erro}-${trocando}` : 'desligada';
  if (forcar || forma !== desenhado) {
    desenhado = forma;
    painel.replaceChildren(...(estado.ligada ? [
      el('div', { class: 'nv-linha' },
        el('div', { class: 'nv-estado', role: 'status' }, el('b', { id: 'nv-conta' }), el('span', { id: 'nv-detalhe' })),
        el('a', { class: 'botao', href: estado.url, target: '_blank', rel: 'noopener', text: 'Abrir no GitHub' }),
        estado.erro ? botao('Tentar de novo', 'principal', () => fazer('salvar')) : null,
        estado.pausada ? botao('Continuar', 'principal', () => fazer('continuar')) : botao('Pausar', 'discreto', () => fazer('pausar')),
        estado.exemplo ? null : botao(trocando ? 'Fechar' : 'Trocar a chave', 'discreto', () => { trocando = !trocando; desenhar(true); }),
        estado.exemplo ? null : botao('Desligar', 'discreto', (e) => desligar(e.currentTarget))),
      el('progress', { id: 'nv-barra', max: '1', value: '0', 'aria-label': 'Vídeos salvos no GitHub' }),
      trocando ? formulario(false) : null].filter(Boolean) : [
      el('p', { class: 'nv-texto' }, el('b', { text: 'Salvar a Biblioteca no GitHub' }),
        ' Cada vídeo pronto vai sozinho para o seu repositório Sistema-De-Cortes, com o título e as descrições. Dá para baixar pelo celular. Você configura uma vez:'),
      formulario(true)]));
  }
  if (!estado.ligada || !$('#nv-conta')) return;       // (com a pergunta do repositório público aberta, não há andamento)
  const a = andamento();
  $('#nv-conta').textContent = a.texto;
  $('#nv-detalhe').textContent = a.detalhe;
  $('#nv-detalhe').className = a.classe || '';
  $('#nv-barra').value = estado.total ? Math.min(1, (estado.salvos + (estado.fase === 'salvando' && estado.feito < 1 ? estado.feito : 0)) / estado.total) : 0;
}

function receber(novo) {
  estado = novo;
  desenhar();
  aoSalvar();
}

// Enquanto a Biblioteca está aberta, pergunta ao servidor como vai o envio.
export async function acompanhar() {
  clearTimeout(relogio);
  if (!$('#janela-biblioteca').open) return;
  try { receber(await api.nuvem()); } catch { /* sem resposta agora: tenta na próxima volta */ }
  const andando = estado && estado.ligada && !estado.pausada && !estado.erro && (estado.fase === 'salvando' || estado.salvos < estado.total);
  relogio = setTimeout(acompanhar, andando ? 1500 : 6000);
}

export function montarNuvem(quandoMudar) {
  aoSalvar = quandoMudar;
  $('#jb-github').addEventListener('click', () => {
    const painel = $('#jb-nuvem');
    painel.hidden = !painel.hidden;
    $('#jb-github').setAttribute('aria-expanded', String(!painel.hidden));
    trocando = false;
    desenhar(true);
    if (!painel.hidden && !estado) acompanhar();
  });
  $('#janela-biblioteca').addEventListener('close', () => clearTimeout(relogio));
}
