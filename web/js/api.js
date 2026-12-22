// Conversa com o servidor: chamadas JSON e o fluxo de eventos ao vivo.
async function pedir(metodo, url, corpo) {
  const r = await fetch(url, {
    method: metodo,
    headers: corpo !== undefined ? { 'Content-Type': 'application/json' } : {},
    body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
  });
  let dados = null;
  try { dados = await r.json(); } catch { dados = null; }
  if (!r.ok) throw new Error((dados && dados.detail) || `Erro ${r.status}`);
  return dados;
}

export const api = {
  estado: () => pedir('GET', '/api/estado'),
  todos: () => pedir('GET', '/api/eventos/todos'),
  rodar: (corpo = {}) => pedir('POST', '/api/rodar', corpo),
  parar: () => pedir('POST', '/api/parar', {}),
  render: (qualidade) => pedir('POST', '/api/render', { qualidade }),
  editar: (faixa, id, mudancas) => pedir('PATCH', '/api/clipe', { faixa, id, mudancas }),
  apagar: (faixa, id) => pedir('DELETE', `/api/clipe?faixa=${encodeURIComponent(faixa)}&id=${encodeURIComponent(id)}`),
  ajustes: (corpo) => pedir('PATCH', '/api/ajustes', corpo),
  codigo: (etapa) => pedir('GET', `/api/codigo/${etapa}`),
  grafo: () => pedir('GET', '/api/grafo'),
  desligar: () => pedir('POST', '/api/desligar', {}),
  projeto: (mudancas) => pedir('PATCH', '/api/projeto', mudancas),
  abrirPasta: (pasta, sub) => pedir('POST', '/api/abrir-pasta', sub ? { pasta, sub } : { pasta }),
  biblioteca: () => pedir('GET', '/api/biblioteca'),
  situacao: (chave, situacao) => pedir('POST', '/api/biblioteca/situacao', { chave, situacao }),
  nuvem: () => pedir('GET', '/api/nuvem'),
  mudarNuvem: (acao, corpo = {}) => pedir('POST', `/api/nuvem/${acao}`, corpo),
  tendencias: (jogo) => pedir('GET', `/api/tendencias?jogo=${encodeURIComponent(jogo || '')}`),
  pesquisarTendencias: (jogo) => pedir('POST', '/api/tendencias/pesquisar', { jogo }),
  canalTendencias: (link) => pedir('POST', '/api/tendencias/canal', { link }),
  grafoAtualizar: () => pedir('POST', '/api/grafo/atualizar', {}),
  // XHR em vez de fetch: um vídeo de 2 horas demora para copiar, então mostramos o progresso.
  enviar(arquivo, tipo = 'video', progresso = null) {
    return new Promise((ok, falha) => {
      const x = new XMLHttpRequest();
      x.open('PUT', `/api/enviar?tipo=${tipo}&nome=${encodeURIComponent(arquivo.name)}`);
      if (progresso) x.upload.onprogress = (e) => { if (e.lengthComputable) progresso(e.loaded / e.total); };
      x.onload = () => {
        let d = {};
        try { d = JSON.parse(x.responseText || '{}'); } catch { d = {}; }
        if (x.status >= 200 && x.status < 300) ok(d); else falha(new Error(d.detail || `Erro ${x.status}`));
      };
      x.onerror = () => falha(new Error('A conexão com o sistema caiu durante o envio.'));
      x.send(arquivo);
    });
  },
};

// Server-Sent Events, continuando depois do último evento visto.
export function ouvir(depoisDe, aoEvento, aoEstado) {
  let ultimo = depoisDe;
  let fonte = null;
  const abrir = () => {
    fonte = new EventSource(`/api/eventos?depois=${ultimo}`);
    fonte.onopen = () => aoEstado && aoEstado(true);
    fonte.onmessage = (m) => {
      const ev = JSON.parse(m.data);
      if (ev.id <= ultimo) return;
      ultimo = ev.id;
      aoEvento(ev);
    };
    fonte.onerror = () => {
      aoEstado && aoEstado(false);
      fonte.close();
      setTimeout(abrir, 1500);
    };
  };
  abrir();
  return { fechar: () => fonte && fonte.close(), get ultimo() { return ultimo; } };
}
