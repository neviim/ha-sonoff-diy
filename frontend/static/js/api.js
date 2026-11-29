// Cliente da API local (/api/*). Toda resposta é JSON; erros viram exceção com a mensagem do servidor.

// chave secreta desta execução do servidor, entregue só dentro da página do Studio
const CHAVE = document.querySelector('meta[name="studio-chave"]')?.content || "";
const id_ = (id) => encodeURIComponent(id);

async function chamar(metodo, caminho, corpo) {
  const opcoes = { method: metodo, headers: metodo === "GET" ? {} : { "X-Studio-Chave": CHAVE } };
  if (corpo !== undefined) {
    opcoes.headers["Content-Type"] = "application/json";
    opcoes.body = JSON.stringify(corpo);
  }
  let resp;
  try {
    resp = await fetch(caminho, opcoes);
  } catch {
    throw new Error("sem conexão com o servidor local (ele está rodando?)");
  }
  let dados = {};
  try { dados = await resp.json(); } catch { /* resposta vazia */ }
  if (!resp.ok) throw new Error(dados.erro || `erro HTTP ${resp.status}`);
  return dados;
}

export const api = {
  estado: () => chamar("GET", "/api/estado"),
  dispositivos: () => chamar("GET", "/api/dispositivos"),
  dispositivo: (id) => chamar("GET", `/api/dispositivos/${id_(id)}`),
  procurar: () => chamar("POST", "/api/dispositivos/procurar"),
  adicionar: (ip, porta, id) => chamar("POST", "/api/dispositivos", { ip, porta, id }),
  editar: (id, campos) => chamar("PATCH", `/api/dispositivos/${id_(id)}`, campos),
  remover: (id) => chamar("DELETE", `/api/dispositivos/${id_(id)}`),
  atualizar: (id) => chamar("POST", `/api/dispositivos/${id_(id)}/atualizar`),
  rele: (id, ligar) => chamar("POST", `/api/dispositivos/${id_(id)}/rele`, { ligar }),
  alternar: (id) => chamar("POST", `/api/dispositivos/${id_(id)}/rele`, { acao: "alternar" }),
  inicial: (id, valor) => chamar("POST", `/api/dispositivos/${id_(id)}/inicial`, { valor }),
  trocarWifi: (id, ssid, senha) => chamar("POST", `/api/dispositivos/${id_(id)}/wifi`, { ssid, senha }),
  eventos: () => chamar("GET", "/api/eventos"),
  configurar: (dados) => chamar("POST", "/api/configuracoes", dados),
  andamento: (tid) => chamar("GET", `/api/configuracoes/${id_(tid)}`),
  cancelar: (tid) => chamar("POST", `/api/configuracoes/${id_(tid)}/cancelar`),
  historico: () => chamar("GET", "/api/configuracoes"),
  ha: () => chamar("GET", "/api/home-assistant"),
  haSalvar: (url, token) => chamar("POST", "/api/home-assistant", { url, token }),
  haApagar: () => chamar("DELETE", "/api/home-assistant"),
  haTestar: () => chamar("POST", "/api/home-assistant/testar", {}),
  haAdicionar: (ids) => chamar("POST", "/api/home-assistant/adicionar", ids ? { ids } : {}),
};
