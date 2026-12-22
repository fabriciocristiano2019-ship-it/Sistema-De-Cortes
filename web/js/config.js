// Janela "Configurações": preferências de áudio, tela e edição.
// As de tela e prévia ficam neste navegador (localStorage); as de edição
// (idioma, precisão da transcrição, volume final) vão para o projeto pela API,
// e o pipeline usa no próximo vídeo.
import { S } from './store.js';
import { $, aviso } from './util.js';
import { api } from './api.js';
import * as pv from './preview.js';
import * as sons from './sons.js';
import * as dr from './diretor.js';

const CHAVE = 'sistema.config';
const PADRAO = { volume: 80, sons: 60, rgb: 'ligado', zoom: 100, velocidade: 1 };
let cfg = { ...PADRAO };

function ler() {
  try { cfg = { ...PADRAO, ...JSON.parse(localStorage.getItem(CHAVE) || '{}') }; } catch { cfg = { ...PADRAO }; }
}
function gravar() {
  try { localStorage.setItem(CHAVE, JSON.stringify(cfg)); } catch { /* sem armazenamento: vale só nesta aba */ }
}

function aplicarTela() {
  pv.volume(cfg.volume / 100);
  sons.volume((cfg.sons ?? PADRAO.sons) / 100);
  document.documentElement.dataset.rgb = cfg.rgb;
  const zoom = cfg.zoom === 100 ? '' : String(cfg.zoom / 100);
  if (document.documentElement.style.zoom !== zoom) {
    document.documentElement.style.zoom = zoom;
    document.documentElement.style.setProperty('--escala', zoom || '1');
    window.dispatchEvent(new Event('resize'));             // agentes e cartões vão para o lugar novo
  }
  dr.velocidade(Number(cfg.velocidade));
  document.querySelectorAll('.velocidade [data-vel]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.vel) === Number(cfg.velocidade))));
}

export function telaCheia() {
  if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
  document.documentElement.requestFullscreen().catch(() => aviso('O navegador não deixou entrar em tela cheia. Use a tecla F11.', true));
}

function marcarTelaCheia() {
  const ligado = !!document.fullscreenElement;
  $('#tela-cheia').setAttribute('aria-pressed', String(ligado));
  $('#cfg-tela-cheia').textContent = ligado ? 'Sair da tela cheia' : 'Entrar em tela cheia';
}

function preencher() {
  const j = $('#janela-config');
  j.querySelector('#cfg-volume').value = cfg.volume;
  j.querySelector('#cfg-volume-valor').textContent = `${cfg.volume}%`;
  j.querySelector('#cfg-sons').value = cfg.sons ?? PADRAO.sons;
  j.querySelector('#cfg-sons-valor').textContent = `${cfg.sons ?? PADRAO.sons}%`;
  j.querySelector(`[name=cfg-rgb][value="${cfg.rgb}"]`).checked = true;
  j.querySelector('#cfg-zoom').value = String(cfg.zoom);
  j.querySelector('#cfg-velocidade').value = String(cfg.velocidade);
  const p = S.projeto || {};
  j.querySelector('#cfg-idioma').value = p.idioma || 'auto';
  j.querySelector('#cfg-whisper').value = p.whisper_modelo || 'small';
  j.querySelector('#cfg-releitura').checked = p.releitura !== false;
  j.querySelector('#cfg-tendencias').checked = p.tendencias !== false;
  const lufs = (S.tl && S.tl.audio && S.tl.audio.alvo_lufs) ?? (p.audio && p.audio.alvo_lufs) ?? -14;
  j.querySelector('#cfg-lufs').value = String(lufs);
  j.querySelector('#cfg-censura').checked = !(p.audio && p.audio.censura === false);
  j.querySelector('#cfg-efeitos').value = (S.tl && S.tl.audio && S.tl.audio.efeitos_forca) || (p.audio && p.audio.efeitos_forca) || 'fortes';
  marcarTelaCheia();
}

async function salvarProjeto(mudancas) {
  try {
    const r = await api.projeto(mudancas);
    S.projeto = { ...S.projeto, ...r.projeto };
    if (mudancas.audio && S.tl) S.tl.audio = { ...S.tl.audio, ...mudancas.audio };
    aviso('Configuração salva.');
  } catch (e) { aviso(e.message, true, 6000); }
}

export function montarConfig() {
  ler();
  aplicarTela();
  const j = $('#janela-config');
  $('#abrir-config').addEventListener('click', () => { preencher(); j.showModal(); });
  $('#fechar-config').addEventListener('click', () => j.close());
  $('#tela-cheia').addEventListener('click', telaCheia);
  $('#cfg-tela-cheia').addEventListener('click', telaCheia);
  document.addEventListener('fullscreenchange', marcarTelaCheia);
  j.querySelector('#cfg-volume').addEventListener('input', (e) => {
    cfg.volume = Number(e.target.value);
    j.querySelector('#cfg-volume-valor').textContent = `${cfg.volume}%`;
    aplicarTela(); gravar();
  });
  j.querySelector('#cfg-sons').addEventListener('input', (e) => {
    cfg.sons = Number(e.target.value);
    j.querySelector('#cfg-sons-valor').textContent = `${cfg.sons}%`;
    aplicarTela(); gravar();
  });
  j.querySelector('#cfg-sons').addEventListener('change', () => sons.tocar('pop'));   // amostra do volume
  j.querySelectorAll('[name=cfg-rgb]').forEach((r) => r.addEventListener('change', (e) => { cfg.rgb = e.target.value; aplicarTela(); gravar(); }));
  j.querySelector('#cfg-zoom').addEventListener('change', (e) => { cfg.zoom = Number(e.target.value); aplicarTela(); gravar(); });
  j.querySelector('#cfg-velocidade').addEventListener('change', (e) => { cfg.velocidade = Number(e.target.value); aplicarTela(); gravar(); });
  j.querySelector('#cfg-idioma').addEventListener('change', (e) => salvarProjeto({ idioma: e.target.value }));
  j.querySelector('#cfg-whisper').addEventListener('change', (e) => salvarProjeto({ whisper_modelo: e.target.value }));
  j.querySelector('#cfg-tendencias').addEventListener('change', (e) => salvarProjeto({ tendencias: e.target.checked }));
  j.querySelector('#cfg-releitura').addEventListener('change', (e) => salvarProjeto({ releitura: e.target.checked }));
  j.querySelector('#cfg-lufs').addEventListener('change', (e) => salvarProjeto({ audio: { alvo_lufs: Number(e.target.value) } }));
  j.querySelector('#cfg-censura').addEventListener('change', (e) => salvarProjeto({ audio: { censura: e.target.checked } }));
  j.querySelector('#cfg-efeitos').addEventListener('change', (e) => salvarProjeto({ audio: { efeitos_forca: e.target.value } }));
  j.querySelectorAll('[data-pasta]').forEach((b) => b.addEventListener('click', async () => {
    try { await api.abrirPasta(b.dataset.pasta); } catch (e) { aviso(e.message, true, 6000); }
  }));
  j.querySelector('#cfg-restaurar').addEventListener('click', () => { cfg = { ...PADRAO }; gravar(); aplicarTela(); preencher(); aviso('Tela e prévia voltaram ao padrão.'); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'F11' || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
    if (e.key.toLowerCase() === 'f' && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); telaCheia(); }
  });
}
