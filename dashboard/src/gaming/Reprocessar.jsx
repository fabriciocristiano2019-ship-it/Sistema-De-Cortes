import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Loader2, RefreshCw } from 'lucide-react';
import { apiJson } from '../lib/api';
import { errText } from './util';

// "Reprocessar" (owner, 23-nov-2026): next to Aprovar / Rejeitar, redo a clip
// that did not come out well, from the original video, with a framing choice.
// The server does it in the background (gaming/reprocessar.py); this polls
// its progress and reloads the clips when the new version is ready.
const MODOS = [
  { id: 'rosto', label: 'Rosto centralizado', dica: 'O rosto do streamer no meio do cartão (padrão).' },
  { id: 'inteira', label: 'Webcam inteira', dica: 'A webcam toda no cartão: menos zoom, imagem mais nítida.' },
  { id: 'tela_cheia', label: 'Jogo em tela cheia', dica: 'Sem o cartão da webcam: só o jogo.' },
];

export default function Reprocessar({ clip, onPronto, compacto = false }) {
  const url = `/api/gaming/clips/${clip.job_id}/${clip.clip_index}/reprocessar`;
  const [aberto, setAberto] = useState(false);
  const [st, setSt] = useState(null);
  const [erro, setErro] = useState('');
  const timer = useRef(null);

  const acompanhar = useCallback(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const d = await apiJson(url);
        setSt(d);
        if (d.estado === 'rodando') acompanhar();
        else if (d.estado === 'pronto') onPronto?.();
        else if (d.estado === 'erro') setErro(d.erro || 'Não deu para reprocessar.');
      } catch (e) { setErro(errText(e)); }
    }, 3000);
  }, [url, onPronto]);

  // A reprocess started earlier (or on another device) keeps showing here.
  useEffect(() => {
    let vivo = true;
    apiJson(url).then((d) => { if (vivo && d.estado === 'rodando') { setSt(d); acompanhar(); } }).catch(() => {});
    return () => { vivo = false; clearTimeout(timer.current); };
  }, [url, acompanhar]);

  const iniciar = async (modo) => {
    setAberto(false); setErro('');
    try {
      setSt(await apiJson(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ modo }) }));
      acompanhar();
    } catch (e) { setErro(errText(e)); }
  };

  const rodando = st?.estado === 'rodando';
  return (
    <div className="relative" onClick={(e) => e.stopPropagation()}>
      <button type="button" disabled={rodando} aria-expanded={aberto} onClick={() => setAberto((v) => !v)}
        className={`flex w-full items-center justify-center gap-1.5 rounded-lg border border-brass/50 font-bold text-brass hover:bg-brass/10 disabled:opacity-70 ${compacto ? 'px-2.5 py-1 text-xs' : 'py-1.5 text-xs'}`}>
        {rodando ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <RefreshCw size={14} aria-hidden="true" />}
        {rodando ? `Reprocessando… ${st.etapa || ''}` : 'Reprocessar'}
      </button>
      {aberto && (
        <ul className="absolute bottom-full left-0 right-0 z-20 mb-1 min-w-[14rem] overflow-hidden rounded-xl border border-rule2 bg-paper2 shadow-xl" role="menu">
          {MODOS.map((m) => (
            <li key={m.id}>
              <button type="button" role="menuitem" onClick={() => iniciar(m.id)} className="block w-full px-3 py-2 text-left hover:bg-paper3">
                <span className="block text-xs font-bold text-ink">{m.label}</span>
                <span className="block text-[11px] text-muted">{m.dica}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {st?.estado === 'pronto' && !rodando && !erro && <p className="mt-1 text-center text-[11px] font-bold text-ok">Versão nova pronta (também na pasta).</p>}
      {erro && <p role="alert" className="mt-1 text-center text-[11px] font-bold text-danger">{erro}</p>}
    </div>
  );
}
