// Talking to the backend: JSON calls and the live event stream.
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
  grafoAtualizar: () => pedir('POST', '/api/grafo/atualizar', {}),
  async enviar(arquivo, tipo = 'video') {
    const r = await fetch(`/api/enviar?tipo=${tipo}&nome=${encodeURIComponent(arquivo.name)}`, { method: 'PUT', body: arquivo });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Erro ${r.status}`);
    return d;
  },
};

// Server-Sent Events, resuming after the last event seen.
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
