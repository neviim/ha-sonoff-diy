// Conexão com o Home Assistant: endereço + token, teste e envio dos aparelhos cadastrados para a integração.
import { api } from "../api.js";
import { $, acao, esc, icone, led, toast } from "../ui.js";

const COR_SITUACAO = { adicionado: "verde", ja_existe: "verde", descoberto: "ambar", erro: "vermelho" };

function passos() {
  return `<section class="painel parafusos"><span class="p-inf"></span>
    <div class="bloco-titulo"><span class="rotulo"><span class="passo-num">1</span>Criar o token no Home Assistant</span></div>
    <ol class="guia-fw" style="margin-top:4px">
      <li>No Home Assistant, entre com um usuário <b>administrador</b> e clique no seu nome (canto inferior esquerdo) → aba <b>Segurança</b>.</li>
      <li>Em <b>Tokens de acesso de longa duração</b>, clique em <b>Criar token</b> e dê um nome, por exemplo <i>Sonoff DIY Studio</i>.</li>
      <li>Copie o token (ele só aparece uma vez) e cole abaixo.</li>
    </ol>
    <div class="aviso">O token dá acesso de administrador ao seu Home Assistant. O Studio o guarda só neste computador
      (<code>frontend/data/home_assistant.json</code>, permissão restrita, fora do git) e nunca o mostra de volta.
      Para revogar, apague o token no Home Assistant.</div>
  </section>`;
}

function formulario(cfg) {
  return `<section class="painel parafusos" style="margin-top:18px"><span class="p-inf"></span>
    <div class="bloco-titulo"><span class="rotulo"><span class="passo-num">2</span>Onde está o Home Assistant</span></div>
    <form class="campos" id="form-ha">
      <div class="campo largo"><label for="ha-url">Endereço</label>
        <input class="entrada mono" id="ha-url" value="${esc(cfg.url)}" placeholder="http://homeassistant.local:8123" autocomplete="off" spellcheck="false"></div>
      <div class="campo largo"><label for="ha-token">Token de acesso de longa duração</label>
        <input class="entrada mono" id="ha-token" type="password" autocomplete="off" spellcheck="false"
          placeholder="${cfg.tem_token ? `salvo${cfg.token_final ? " (termina em …" + esc(cfg.token_final) + ")" : ""}: deixe vazio para manter` : "cole o token aqui"}"></div>
      <div class="campo largo linha-acoes" style="justify-content:flex-end">
        ${cfg.tem_token ? `<button type="button" class="btn perigo" id="ha-remover">${icone.lixo} Remover conexão</button>` : ""}
        <button class="btn primario" type="submit">${icone.check} Salvar e testar</button>
      </div>
    </form>
  </section>`;
}

function painelStatus(st) {
  if (!st || !st.tem_token) {
    return `<div class="aviso">Configure o endereço e o token para conectar.</div>`;
  }
  if (!st.conectado) {
    return `<div class="aviso erro">${led("vermelho", "pulsa")} ${esc(st.erro || "sem conexão")}</div>`;
  }
  const linhas = [
    [led("verde"), "Conectado", `${esc(st.nome || "Home Assistant")} · versão ${esc(st.versao || "?")}`],
    [led(st.integracao_instalada ? "verde" : "vermelho", st.integracao_instalada ? "" : "pulsa"), "Integração Sonoff DIY (local)",
      st.integracao_instalada ? "instalada" : "não encontrada: instale pelo HACS e reinicie o Home Assistant"],
    [led(st.adicionados?.length ? "verde" : ""), "Aparelhos no Home Assistant", String(st.adicionados?.length || 0)],
  ];
  return `<ul class="ha-status">${linhas.map(([l, k, v]) => `<li>${l}<b>${k}</b><span>${v}</span></li>`).join("")}</ul>`;
}

function listaAparelhos(dispositivos, st, resultados) {
  if (!dispositivos.length) return '<p class="mudo">Nenhum aparelho cadastrado no Studio.</p>';
  const noHA = new Set(st?.adicionados || []);
  const pronto = st?.conectado && st?.integracao_instalada;
  return `<ul class="ha-lista">${dispositivos.map((d) => {
    const r = resultados[d.id];
    const ja = noHA.has(d.id);
    const chip = ja ? '<span class="chip on">no Home Assistant</span>'
      : `<span class="chip">${st?.conectado ? "não adicionado" : "—"}</span>`;
    return `<li data-id="${esc(d.id)}">
      ${led(d.online ? "verde" : "vermelho")}
      <div class="ha-disp"><b>${esc(d.nome)}</b><span class="mono mudo">${esc(d.id)} · ${esc(d.ip || "sem IP")}:${esc(d.porta || 8081)}</span>
        ${r ? `<span class="ha-msg ${COR_SITUACAO[r.situacao] || ""}">${led(COR_SITUACAO[r.situacao] || "")} ${esc(r.mensagem)}</span>` : ""}</div>
      ${chip}
      <button class="btn pequeno ${ja ? "fantasma" : ""}" data-adicionar="${esc(d.id)}" ${pronto && !ja ? "" : "disabled"}>
        ${icone.enviar} ${ja ? "Adicionado" : "Adicionar"}</button>
    </li>`;
  }).join("")}</ul>`;
}

export async function paginaHomeAssistant(alvo) {
  let cfg = await api.ha().catch(() => ({ url: "", tem_token: false }));
  let st = cfg.tem_token ? null : cfg;
  let dispositivos = [];
  const resultados = {};

  alvo.innerHTML = `<div class="titulo-secao" style="margin-top:4px"><h2>Home Assistant</h2>
      <span class="mudo" style="font-size:12.5px">envia os Sonoff cadastrados aqui para a integração Sonoff DIY (local)</span></div>
    <div class="grade-config">
      <div id="col-form">${passos()}<div id="ha-form">${formulario(cfg)}</div></div>
      <div>
        <section class="painel parafusos"><span class="p-inf"></span>
          <div class="bloco-titulo"><span class="rotulo">Situação</span>
            <button class="btn pequeno" id="ha-testar" ${cfg.tem_token ? "" : "disabled"}>${icone.atualizar} Testar</button></div>
          <div id="ha-status">${cfg.tem_token ? '<div class="mudo">testando a conexão…</div>' : painelStatus(cfg)}</div>
        </section>
        <section class="painel parafusos" style="margin-top:18px"><span class="p-inf"></span>
          <div class="bloco-titulo"><span class="rotulo"><span class="passo-num">3</span>Aparelhos do Studio</span>
            <button class="btn pequeno primario" id="ha-todos" disabled>${icone.enviar} Adicionar todos</button></div>
          <div id="ha-lista"><div class="mudo">carregando…</div></div>
          <p class="mudo" style="font-size:12px;margin:12px 0 0">O Home Assistant confere cada aparelho no IP informado antes de
            adicioná-lo. Ele precisa alcançar a rede dos Sonoff.</p>
        </section>
      </div>
    </div>`;

  function desenhar() {
    $("#ha-status").innerHTML = painelStatus(st);
    $("#ha-lista").innerHTML = listaAparelhos(dispositivos, st, resultados);
    const faltam = dispositivos.filter((d) => !(st?.adicionados || []).includes(d.id));
    $("#ha-todos").disabled = !(st?.conectado && st?.integracao_instalada && faltam.length);
    $("#ha-testar").disabled = !cfg.tem_token;
  }

  async function testar(botao) {
    const r = await acao(botao, api.haTestar);
    if (r) { st = r; cfg = { ...cfg, ...r }; }
    desenhar();
  }

  function ligarFormulario() {
    $("#form-ha").onsubmit = async (ev) => {
      ev.preventDefault();
      const token = $("#ha-token").value;
      const r = await acao(ev.submitter, () => api.haSalvar($("#ha-url").value, token || null));
      $("#ha-token").value = "";                       // o token não fica no campo
      if (!r) return;
      st = r; cfg = { ...cfg, ...r };
      toast(r.conectado ? "conectado ao Home Assistant" : "salvo, mas sem conexão: veja a situação", r.conectado ? "ok" : "aviso");
      $("#ha-form").innerHTML = formulario(cfg);
      ligarFormulario();
      desenhar();
    };
    const rem = $("#ha-remover");
    if (rem) rem.onclick = async () => {
      const r = await acao(rem, api.haApagar, "conexão removida");
      if (!r) return;
      cfg = r; st = r;
      $("#ha-form").innerHTML = formulario(cfg);
      ligarFormulario();
      desenhar();
    };
  }

  async function adicionar(ids, botao) {
    const r = await acao(botao, () => api.haAdicionar(ids));
    if (!r) return;
    for (const x of r.resultados) resultados[x.id] = x;
    const novos = r.resultados.filter((x) => x.situacao === "adicionado").length;
    const erros = r.resultados.filter((x) => x.situacao === "erro").length;
    toast(novos ? `${novos} aparelho(s) adicionado(s) ao Home Assistant` : erros ? "não foi possível adicionar: veja a lista" : "nada novo para adicionar",
      novos ? "ok" : erros ? "erro" : "info");
    await testar(null);
  }

  ligarFormulario();
  $("#ha-testar").onclick = (e) => testar(e.currentTarget);
  $("#ha-todos").onclick = (e) => adicionar(null, e.currentTarget);
  $("#ha-lista").addEventListener("click", (e) => {
    const b = e.target.closest("[data-adicionar]");
    if (b && !b.disabled) adicionar([b.dataset.adicionar], b);
  });

  try { dispositivos = (await api.dispositivos()).dispositivos; } catch (e) { toast(e.message, "erro"); }
  desenhar();
  if (cfg.tem_token) await testar(null);
}
