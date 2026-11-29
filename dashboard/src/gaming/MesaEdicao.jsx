import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { CheckCircle2, Circle, FolderOpen, Loader2, Play, Radio } from 'lucide-react';
import { apiJson } from '../lib/api';
import { mediaUrl } from './util';

// Mesa de edição ao vivo (owner, 28-nov-2026: "a edição feita na minha
// frente, mostrando ele pegando tal coisa e colocando no projeto"). Like the
// reference video: materials on the left, the vertical video in the middle,
// file facts + checklist on the right, a timeline filling up with coloured
// blocks and a terminal underneath. Every block comes from the job itself
// (snap.construcao: each clip's real stage and newest file); the cursor only
// animates a block that really just arrived. With no job running, the last
// finished project can be replayed in the same order it was built.
const CORES = ['#a855f7', '#ec4899', '#22d3ee', '#facc15', '#4ade80', '#f97316', '#60a5fa', '#f43f5e'];
const PASSO = { enquadrando: 1, gancho: 2, legendas: 3, pronto: 4 };
const CHECK = [
  { p: 1, label: 'Recorte do trecho' },
  { p: 2, label: 'Montagem 9:16 + webcam' },
  { p: 3, label: 'Gancho na faixa vermelha' },
  { p: 4, label: 'Legendas palavra por palavra' },
  { p: 4, label: 'Conferência e render' },
  { p: 4, label: 'Na pasta de vídeos novos' },
];
// Before the first clip exists (a 30-minute video spends minutes here) the
// mesa shows the analysis itself: the source's real waveform, the transcript
// filling up as Whisper hears it, and these four steps.
const ANALISE = [
  { id: 'ingest', label: 'Recebendo o vídeo bruto' },
  { id: 'whisper', label: 'Transcrevendo a fala' },
  { id: 'vision', label: 'Ouvindo picos e olhando a tela' },
  { id: 'slicer', label: 'Escolhendo os momentos' },
];
// One track per agent, like the "10 agents on one timeline" reference.
const FAIXAS = [
  ['VÍDEO', 'VISION', 'video', 1], ['ÁUDIO', 'F.R.I.D.A.Y.', 'audio', 2], ['GANCHO', 'A.I.D.A.', 'gancho', 3],
  ['LEGENDA', 'JOCASTA', 'legenda', 4], ['PASTA', 'VERONICA', 'pasta', 4],
];
const REPLAY_MS = 1100;
const mmss = (s) => {
  const t = Math.max(0, Math.round(Number(s) || 0));
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
};
// A frame can 404 for a moment (the upload is still being saved); show it again once it loads.
const esconder = (e) => { e.currentTarget.style.visibility = 'hidden'; };
const mostrar = (e) => { e.currentTarget.style.visibility = ''; };
const semMovimento = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

function obrasDe(construcao, clips) {
  const porIndice = Object.fromEntries((clips || []).map((c) => [Number(c.clip_index) + 1, c]));
  if (construcao?.length) {
    return construcao.map((o) => ({ ...o, passo: PASSO[o.estagio] || 1, clip: porIndice[o.indice] }));
  }
  // Finished project read back from the library: every clip is done.
  return (clips || []).filter((c) => c.video_url).map((c) => ({
    indice: Number(c.clip_index) + 1, inicio: c.start || 0, fim: c.end || 0, estagio: 'pronto', passo: 4,
    video_url: c.video_url, clip: c,
  }));
}

function Bloco({ o, total, cor, tipo, children }) {
  const left = total ? (o.inicio / total) * 100 : 0;
  const width = total ? Math.max(2.5, ((o.fim - o.inicio) / total) * 100) : 10;
  return (
    <span data-mesa={`${tipo}-${o.indice}`} className={`mesa-bloco is-${tipo}`}
      style={{ left: `${Math.min(97, left)}%`, width: `${width}%`, '--cor': cor }}>
      {children}
    </span>
  );
}

export default function MesaEdicao({ snap, clips, jobId, ativo = false, onAbrirPasta }) {
  const reais = useMemo(() => obrasDe(snap?.construcao, clips), [snap?.construcao, clips]);
  const [replay, setReplay] = useState(null);           // ms since the replay started, or null
  useEffect(() => {
    if (replay === null) return undefined;
    const fim = reais.length * 4 * REPLAY_MS + 1200;
    if (replay > fim) { setReplay(null); return undefined; }
    const t = setTimeout(() => setReplay((r) => (r === null ? null : r + REPLAY_MS / 2)), REPLAY_MS / 2);
    return () => clearTimeout(t);
  }, [replay, reais.length]);
  useEffect(() => { if (ativo) setReplay(null); }, [ativo]);

  // In a replay each clip walks its four steps in the order the line ran them.
  const obras = useMemo(() => {
    if (replay === null) return reais;
    return reais.map((o, i) => ({ ...o, passo: Math.max(0, Math.min(o.passo, Math.floor(replay / REPLAY_MS) - i * 4 + 1)) }))
      .filter((o) => o.passo > 0);
  }, [reais, replay]);

  // Real audio outline of the source (gaming/onda.py), fetched once per job.
  const [onda, setOnda] = useState(null);
  const temFonte = !!(snap?.fonte_s || reais.length);
  useEffect(() => {
    setOnda(null);
    if (!jobId || !temFonte) return undefined;
    let vivo = true;
    apiJson(`/api/gaming/jobs/${jobId}/onda`).then((d) => { if (vivo) setOnda(d); }).catch(() => {});
    return () => { vivo = false; };
  }, [jobId, temFonte]);

  const fala = snap?.fala || [];
  const total = Math.max(snap?.fonte_s || 0, onda?.duracao || 0, ...reais.map((o) => o.fim), 1) * 1.02;
  const analisando = ativo && !reais.length;
  const emObra = obras.filter((o) => o.passo < 4);
  const atual = (emObra.length ? emObra[emObra.length - 1] : obras[obras.length - 1]) || null;
  const editando = ativo || replay !== null;
  const prontos = obras.filter((o) => o.passo >= 4).length;
  const agulha = analisando ? ((snap?.fala_ate || 0) / total) * 100
    : atual ? ((atual.inicio + (atual.fim - atual.inicio) * (atual.passo / 4)) / total) * 100 : 0;
  const decorrido = snap?.tempo?.decorrido_s;

  // Ghost cursor: when a block appears, carry it from its material to the timeline.
  const raiz = useRef(null);
  const visto = useRef(null);
  const [cursor, setCursor] = useState(null);
  const fila = useRef([]);
  useLayoutEffect(() => {
    const agora = new Set();
    for (const o of obras) {
      agora.add(`video-${o.indice}`);
      if (o.passo >= 3) agora.add(`gancho-${o.indice}`);
      if (o.passo >= 4) agora.add(`legenda-${o.indice}`);
    }
    const antes = visto.current;
    visto.current = agora;
    if (!antes || semMovimento()) return;         // first paint: nothing "arrives"
    for (const k of agora) if (!antes.has(k)) fila.current.push(k);
  }, [obras]);
  useEffect(() => {
    if (cursor || !fila.current.length) return undefined;
    const k = fila.current.shift();
    const box = raiz.current?.getBoundingClientRect();
    const alvo = raiz.current?.querySelector(`[data-mesa="${k}"]`)?.getBoundingClientRect();
    const indice = k.split('-')[1];
    const origem = raiz.current?.querySelector(`[data-mesa="mat-${indice}"]`)?.getBoundingClientRect();
    if (!box || !alvo || !origem) return undefined;
    setCursor({
      k, rotulo: { video: 'trecho', gancho: 'gancho', legenda: 'legenda' }[k.split('-')[0]],
      x0: origem.left - box.left + origem.width / 2, y0: origem.top - box.top + origem.height / 2,
      x1: alvo.left - box.left + Math.min(alvo.width / 2, 24), y1: alvo.top - box.top + alvo.height / 2,
    });
    return undefined;
  }, [cursor, obras]);
  useEffect(() => {
    if (!cursor) return undefined;
    const t = setTimeout(() => setCursor(null), 900);
    return () => clearTimeout(t);
  }, [cursor]);

  if (!reais.length && !analisando) {
    return (
      <section className="mesa mb-4" aria-label="Mesa de edição">
        <p className="mesa-vazia">
          <b>Mesa de edição ao vivo</b>
          Mande uma gameplay: assim que o primeiro momento for escolhido, a edição aparece aqui, bloco por bloco.
        </p>
      </section>
    );
  }

  const clip = atual?.clip;
  const gancho = clip?.auto_hook?.text || clip?.viral_hook_text;
  const linhas = (snap?.console || []).slice(-6);
  const estados = Object.fromEntries((snap?.agents || []).map((a) => [a.id, a.state]));
  const ultimaFala = fala[fala.length - 1];
  const ouvido = Math.round((snap?.fala_ate || 0) / 5) * 5;          // frames cached every 5 s

  return (
    <section ref={raiz} className="mesa mb-4" aria-label="Mesa de edição ao vivo">
      <header className="mesa-topo">
        <span className="mesa-titulo">
          {editando ? <Radio size={13} className="mesa-rec" aria-hidden="true" /> : <CheckCircle2 size={13} aria-hidden="true" />}
          {ativo ? 'EDITANDO AO VIVO' : replay !== null ? 'REPLAY DA EDIÇÃO' : 'PROJETO EDITADO'}
        </span>
        <span className="mesa-meta">
          {analisando ? `analisando o vídeo bruto${snap?.fonte_s ? ` de ${mmss(snap.fonte_s)}` : ''}` : `${prontos}/${reais.length} cortes prontos`}{decorrido ? ` · ${ativo ? 'há' : 'em'} ${mmss(decorrido)}` : ''}
        </span>
        {!ativo && (
          <button type="button" className="mesa-botao" onClick={() => setReplay(0)} disabled={replay !== null}>
            <Play size={12} aria-hidden="true" /> Ver a edição de novo
          </button>
        )}
      </header>

      <div className="mesa-grade">
        <div className="mesa-materiais" aria-label="Materiais do projeto">
          <p className="mesa-rotulo">MATERIAIS · momentos achados</p>
          <ul>
            {jobId && (temFonte || analisando) && (
              <li data-mesa="mat-bruto" className="is-usado is-bruto" style={{ '--cor': '#94a3b8' }}>
                <img src={mediaUrl(`/api/gaming/jobs/${jobId}/quadro?t=${Math.min(ouvido, Math.max(0, (snap?.fonte_s || 1) - 1))}`)} alt=""
                  onError={esconder} onLoad={mostrar} />
                <span><b>vídeo bruto</b>{snap?.fonte_s ? mmss(snap.fonte_s) : 'recebendo…'}</span>
              </li>
            )}
            {reais.map((o, i) => {
              const usado = obras.some((x) => x.indice === o.indice);
              return (
                <li key={o.indice} data-mesa={`mat-${o.indice}`} className={usado ? 'is-usado' : ''} style={{ '--cor': CORES[i % CORES.length] }}>
                  {jobId && (
                    <img src={mediaUrl(`/api/gaming/jobs/${jobId}/quadro?t=${Math.round(o.inicio)}`)} alt=""
                      loading="lazy" onError={esconder} onLoad={mostrar} />
                  )}
                  <span>
                    <b>Corte {o.indice}</b>
                    {(o.clip?.moment_label || 'momento').toLowerCase()} · {mmss(o.inicio)}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="mesa-centro">
          <div className="mesa-celular">
            {analisando ? (
              jobId ? <img key={ouvido} src={mediaUrl(`/api/gaming/jobs/${jobId}/quadro?t=${ouvido}`)} alt="O trecho que está sendo ouvido agora"
                onError={esconder} onLoad={mostrar} /> : <span className="mesa-916">9:16</span>
            ) : atual?.video_url && atual.passo >= 2 ? (
              <video key={atual.video_url} src={mediaUrl(atual.video_url)} autoPlay muted playsInline loop aria-label={`Corte ${atual.indice}`} />
            ) : atual && jobId ? (
              <img src={mediaUrl(`/api/gaming/jobs/${jobId}/quadro?t=${Math.round(atual.inicio)}`)} alt={`Corte ${atual.indice} sendo recortado`} />
            ) : <span className="mesa-916">9:16</span>}
            {analisando && ultimaFala && <span key={ultimaFala.s} className="mesa-fala">{ultimaFala.t}</span>}
            {gancho && atual?.passo >= 3 && !(atual.video_url && atual.passo >= 2) && <span className="mesa-gancho">{gancho}</span>}
          </div>
        </div>

        <div className="mesa-lado">
          {analisando && (
            <ol className="mesa-check" aria-label="Análise do vídeo bruto">
              {ANALISE.map((c) => {
                const st = estados[c.id];
                const feito = st === 'done' || st === 'skipped';
                const agora = st === 'working';
                const pct = c.id === 'whisper' && agora && snap?.fala_ate && snap?.fonte_s
                  ? ` ${Math.min(99, Math.round((snap.fala_ate / snap.fonte_s) * 100))}%` : '';
                return (
                  <li key={c.id} className={feito ? 'is-feito' : agora ? 'is-agora' : ''}>
                    {feito ? <CheckCircle2 size={13} aria-hidden="true" /> : agora ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Circle size={13} aria-hidden="true" />}
                    <span>{c.label}</span>
                    <em>{feito ? 'concluído' : agora ? `fazendo${pct}` : ''}</em>
                  </li>
                );
              })}
            </ol>
          )}
          {analisando && fala.length > 0 && <p className="mesa-arquivo"><span>{fala.length >= 300 ? 'centenas de' : fala.length} trecho(s) de fala ouvidos</span></p>}
          {atual && (
            <div className="mesa-arquivo">
              <b>corte_{String(atual.indice).padStart(2, '0')}.mp4</b>
              <span>{Math.round(atual.fim - atual.inicio)} s · 1080×1920 · 9:16</span>
              <span>{clip?.game_name || 'Gameplay'}</span>
              <div className={`mesa-onda ${editando ? 'is-on' : ''}`} aria-hidden="true">
                {Array.from({ length: 28 }, (_, i) => <i key={i} style={{ height: `${18 + ((i * 41) % 75)}%`, animationDelay: `${(i % 7) * 0.09}s` }} />)}
              </div>
            </div>
          )}
          {!analisando && <ol className="mesa-check" aria-label="Etapas do corte atual">
            {CHECK.map((c) => {
              const feito = atual && (atual.passo > c.p || (atual.passo === 4 && c.p === 4));
              const agora = atual && !feito && atual.passo === c.p && editando;
              return (
                <li key={c.label} className={feito ? 'is-feito' : agora ? 'is-agora' : ''}>
                  {feito ? <CheckCircle2 size={13} aria-hidden="true" /> : agora ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Circle size={13} aria-hidden="true" />}
                  <span>{c.label}</span>
                  <em>{feito ? 'concluído' : agora ? 'fazendo' : ''}</em>
                </li>
              );
            })}
          </ol>}
          <button type="button" className="mesa-pasta" onClick={onAbrirPasta}>
            <FolderOpen size={14} aria-hidden="true" /> Pasta de vídeos novos
          </button>
        </div>
      </div>

      <div className="mesa-timeline" aria-label="Linha do tempo do projeto">
        <div className="mesa-regua" aria-hidden="true">
          {[0, 0.25, 0.5, 0.75].map((f) => <span key={f} style={{ left: `${f * 100}%` }}>{mmss(total * f)}</span>)}
        </div>
        {onda?.barras?.length > 0 && (
          <div className="mesa-faixa">
            <span className="mesa-faixa-nome">FONTE<small>bruto</small></span>
            <div className="mesa-faixa-trilho">
              <svg className="mesa-fonte" viewBox={`0 0 ${onda.barras.length} 100`} preserveAspectRatio="none"
                style={{ width: `${(onda.duracao / total) * 100}%` }} aria-hidden="true">
                <path d={onda.barras.map((v, i) => `M${i + 0.5} ${50 - v * 46}V${50 + v * 46}`).join('')} />
              </svg>
            </div>
          </div>
        )}
        {fala.length > 0 && (
          <div className="mesa-faixa">
            <span className="mesa-faixa-nome">FALA<small>K.A.R.E.N.</small></span>
            <div className="mesa-faixa-trilho">
              {fala.map((f) => (
                <span key={f.s} className="mesa-bloco is-fala" title={f.t}
                  style={{ left: `${(f.s / total) * 100}%`, width: `${Math.max(0.4, ((f.e - f.s) / total) * 100)}%` }} />
              ))}
            </div>
          </div>
        )}
        {FAIXAS.map(([nome, agente, tipo, min]) => (
          <div key={tipo} className="mesa-faixa">
            <span className="mesa-faixa-nome">{nome}<small>{agente}</small></span>
            <div className="mesa-faixa-trilho">
              {obras.filter((o) => o.passo >= min).map((o) => {
                const cor = CORES[(reais.findIndex((x) => x.indice === o.indice) + CORES.length) % CORES.length];
                const c = o.clip;
                return (
                  <Bloco key={o.indice} o={o} total={total} cor={cor} tipo={tipo}>
                    {tipo === 'video' && (o.passo < 2 ? 'recortando…' : `corte ${o.indice}`)}
                    {tipo === 'gancho' && (c?.auto_hook?.text || c?.viral_hook_text || 'gancho')}
                    {tipo === 'audio' && <i aria-hidden="true" />}
                    {tipo === 'legenda' && (c?.transcript_excerpt || '')}
                    {tipo === 'pasta' && '✓ na pasta'}
                  </Bloco>
                );
              })}
            </div>
          </div>
        ))}
        {editando && (atual || analisando) && <b className="mesa-agulha" style={{ left: `calc(92px + (100% - 92px) * ${agulha / 100})` }} aria-hidden="true" />}
      </div>

      {linhas.length > 0 && (
        <pre className="mesa-terminal" aria-label="O que o sistema está fazendo" aria-live="polite">
          {linhas.map((l, i) => <span key={i} className={`is-${l.level}`}>{'> '}{l.text}{'\n'}</span>)}
          {editando && <span className="mesa-caret" aria-hidden="true">▍</span>}
        </pre>
      )}

      {cursor && (
        <span key={cursor.k} className="mesa-cursor" aria-hidden="true"
          style={{ '--x0': `${cursor.x0}px`, '--y0': `${cursor.y0}px`, '--x1': `${cursor.x1}px`, '--y1': `${cursor.y1}px` }}>
          <svg viewBox="0 0 16 16" width="18" height="18"><path d="M2 1l11 7-5 1-2 5z" fill="#fff" stroke="#000" strokeWidth="1" /></svg>
          <em>{cursor.rotulo}</em>
        </span>
      )}
    </section>
  );
}
