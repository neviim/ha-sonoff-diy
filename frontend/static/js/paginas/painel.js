// Painel principal: medidores gerais e o "rack" com um módulo por aparelho.
import { api } from "../api.js";
import { $, acao, botaoEnergia, esc, icone, led, modal, qualidade, relativo, seloFirmware, toast, trilhaEstado, vu } from "../ui.js";

// ---------------------------------------------------------------- tamanho dos cards
// Padrão: compacto. A escolha fica só neste navegador (localStorage); sem ele, vale o padrão.
const CHAVE_TAMANHO = "studio.rack.tamanho";
function lerTamanhos() {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE_TAMANHO) || "{}");
    return { padrao: v.padrao === "completo" ? "completo" : "compacto", cards: v.cards && typeof v.cards === "object" ? v.cards : {} };
  } catch { return { padrao: "compacto", cards: {} }; }
}
let tamanhos = lerTamanhos();
function gravarTamanhos() { try { localStorage.setItem(CHAVE_TAMANHO, JSON.stringify(tamanhos)); } catch { /* sem armazenamento */ } }
const tamanhoDe = (id) => tamanhos.cards[id] || tamanhos.padrao;

const seloFw = (d) => d.firmware_info?.situacao === "desatualizado"
  ? `<a class="fw-link" href="#/dispositivo/${esc(d.id)}">${seloFirmware(d.firmware_info, true)}</a>` : "";
const chipEstado = (d) => `<span class="chip ${d.online ? (d.estado === "on" ? "on" : "") : "off"}">${d.online ? (d.estado === "on" ? "ligado" : "desligado") : "offline"}</span>`;
const botaoTamanho = (d, compacto) => `<button class="btn pequeno fantasma btn-tamanho" data-tamanho="${compacto ? "completo" : "compacto"}"
    title="${compacto ? "Ampliar card" : "Reduzir card"}" aria-label="${compacto ? "Ampliar card" : "Reduzir card"}">${compacto ? icone.expandir : icone.recolher}</button>`;

function moduloCompacto(d) {
  // sem apelido, o nome já traz o ID ("Sonoff 1000…"): a segunda linha mostra só o IP
  const ligado = d.estado === "on";
  return `<article class="painel parafusos modulo compacto ${d.online ? "" : "offline"}" data-id="${esc(d.id)}">
    <span class="p-inf"></span>
    <div class="compacto-linha">
      ${botaoEnergia(ligado, !d.online, true)}
      <div class="compacto-info">
        <h3 class="modulo-nome gravado">${led(d.online ? "verde" : "vermelho", d.online ? "" : "pulsa")}
          <a href="#/dispositivo/${esc(d.id)}">${esc(d.nome)}</a></h3>
        <div class="modulo-id" title="${esc(d.id)} · ${esc(d.ip || "sem IP")}">${d.apelido ? esc(d.id) + " · " : ""}${esc(d.ip || "sem IP")}</div>
        <div class="modulo-fw">${seloFw(d)}</div>
      </div>
      <div class="compacto-dir">
        ${chipEstado(d)}
        ${vu(d.online ? d.rssi : null, 8)}
      </div>
      ${botaoTamanho(d, true)}
    </div>
    ${trilhaEstado(d.leituras, d.estado, d.online, true)}
  </article>`;
}

function modulo(d) {
  if (tamanhoDe(d.id) === "compacto") return moduloCompacto(d);
  const q = qualidade(d.rssi);
  const ligado = d.estado === "on";
  return `<article class="painel parafusos modulo ${d.online ? "" : "offline"}" data-id="${esc(d.id)}">
    <span class="p-inf"></span>
    <div class="modulo-topo">
      ${led(d.online ? "verde" : "vermelho", d.online ? "" : "pulsa")}
      <div style="flex:1;min-width:0">
        <h3 class="modulo-nome gravado"><a href="#/dispositivo/${esc(d.id)}" style="color:inherit">${esc(d.nome)}</a></h3>
        <div class="modulo-id">${esc(d.id)}${d.local ? " · " + esc(d.local) : ""}</div>
        <div class="modulo-fw">${seloFw(d)}</div>
      </div>
      ${chipEstado(d)}
      ${botaoTamanho(d, false)}
    </div>
    <div class="modulo-meio">
      ${botaoEnergia(ligado, !d.online)}
      <div style="flex:1;display:flex;flex-direction:column;gap:8px;align-items:flex-end">
        ${vu(d.online ? d.rssi : null)}
        <span class="vu-legenda">${d.online && d.rssi != null ? `${esc(d.rssi)} dBm · ${esc(q.texto)}` : "SEM SINAL"}</span>
      </div>
    </div>
    ${trilhaEstado(d.leituras, d.estado, d.online)}
    <div class="modulo-rodape">
      <span class="mono mudo" style="font-size:11.5px">${esc(d.ip || "IP desconhecido")}${d.porta && d.porta !== 8081 ? ":" + esc(d.porta) : ""}</span>
      <span class="mudo" style="font-size:11.5px">${d.online ? "lido " : "último contato "}${relativo(d.ultimo_contato)}</span>
      <a class="btn pequeno" href="#/dispositivo/${esc(d.id)}">Abrir</a>
    </div>
  </article>`;
}

function medidores(lista) {
  const online = lista.filter((d) => d.online);
  const ligados = online.filter((d) => d.estado === "on").length;
  const sinais = online.map((d) => d.rssi).filter((r) => r != null);
  const media = sinais.length ? Math.round(sinais.reduce((a, b) => a + b, 0) / sinais.length) : null;
  const m = (ic, cor, valor, rot, extra = "") => `<div class="painel medidor">
      <div class="icone" style="color:var(--${cor})">${ic}</div>
      <div><div class="valor">${valor}${extra}</div><div class="rotulo">${rot}</div></div></div>`;
  return `<section class="medidores">
    ${m(icone.banco, "ciano", lista.length, "cadastrados")}
    ${m(icone.pulso, "verde", online.length, "online")}
    ${m(icone.energia, "ambar", ligados, "relés ligados")}
    ${m(icone.wifi, "ciano", media ?? "—", "sinal médio", media != null ? "<small>dBm</small>" : "")}
  </section>`;
}

function abrirAdicionar(recarregar) {
  const m = modal(`<h3>Adicionar pelo IP</h3>
    <p class="sub">Para um Sonoff que já está em modo DIY na sua rede.</p>
    <form class="campos" id="form-add">
      <div class="campo"><label for="add-ip">Endereço IP</label><input class="entrada mono" id="add-ip" placeholder="192.168.15.50" required></div>
      <div class="campo"><label for="add-porta">Porta</label><input class="entrada mono" id="add-porta" value="8081" inputmode="numeric"></div>
      <div class="campo largo"><label for="add-id">ID do aparelho (firmware 3.7.6+ exige)</label>
        <input class="entrada mono" id="add-id" placeholder="1000xxxxxx" maxlength="10"></div>
      <div class="linha-acoes campo largo" style="justify-content:flex-end">
        <button type="button" class="btn fantasma" data-fechar>Cancelar</button>
        <button class="btn primario" type="submit">${icone.mais} Adicionar</button>
      </div>
    </form>`);
  $("#form-add", m.el).onsubmit = async (ev) => {
    ev.preventDefault();
    const r = await acao(ev.submitter, () => api.adicionar($("#add-ip", m.el).value, Number($("#add-porta", m.el).value) || 8081,
      $("#add-id", m.el).value), "aparelho adicionado");
    if (r) { m.fechar(); recarregar(); }
  };
}

export async function paginaPainel(alvo) {
  alvo.innerHTML = `
    <div id="medidores"></div>
    <div class="titulo-secao">
      <h2>Rack de aparelhos</h2>
      <div class="flex" style="flex-wrap:wrap">
        <div class="segmento seg-tamanho" id="seg-tamanho" role="group" aria-label="Tamanho dos cards">
          <button type="button" data-todos="compacto" title="Todos os cards compactos">${icone.recolher} Compacto</button>
          <button type="button" data-todos="completo" title="Todos os cards completos">${icone.expandir} Completo</button>
        </div>
        <button class="btn" id="btn-procurar">${icone.busca} Procurar na rede</button>
        <button class="btn" id="btn-adicionar">${icone.mais} Adicionar pelo IP</button>
        <a class="btn primario" href="#/configurar">${icone.enviar} Configurar novo Sonoff</a>
      </div>
    </div>
    <section class="rack" id="rack"></section>`;

  let ocupado = new Set();
  let ultimos = [];
  function marcarSegmento() {
    const usados = new Set(ultimos.map((d) => tamanhoDe(d.id)));
    const unico = usados.size === 1 ? [...usados][0] : (ultimos.length ? null : tamanhos.padrao);
    document.querySelectorAll("#seg-tamanho button").forEach((b) => b.classList.toggle("ativo", b.dataset.todos === unico));
  }
  function desenharRack() {
    $("#rack").innerHTML = ultimos.length ? ultimos.map(modulo).join("") : `
        <div class="painel parafusos vazio-rack" style="grid-column:1/-1"><span class="p-inf"></span>
          ${led("ambar", "pulsa")}
          <h3>Nenhum Sonoff cadastrado</h3>
          <p>Configure um aparelho novo ou procure os que já estão em modo DIY na rede.</p>
          <div class="flex" style="justify-content:center">
            <a class="btn primario" href="#/configurar">${icone.enviar} Configurar novo</a>
            <button class="btn" data-procurar>${icone.busca} Procurar na rede</button>
          </div></div>`;
    ocupado.forEach((id) => $(`[data-id="${CSS.escape(id)}"] .energia`)?.classList.add("ocupada"));
    marcarSegmento();
  }
  async function carregar() {
    try {
      const { dispositivos } = await api.dispositivos();
      ultimos = dispositivos;
      $("#medidores").innerHTML = medidores(dispositivos);
      desenharRack();
    } catch (e) {
      $("#rack").innerHTML = `<div class="aviso erro" style="grid-column:1/-1">${esc(e.message)}</div>`;
    }
  }

  async function procurar(botao) {
    toast("procurando Sonoff na rede (alguns segundos)…", "info");
    const r = await acao(botao, api.procurar);
    if (r) {
      toast(r.encontrados.length ? `${r.encontrados.length} Sonoff encontrado(s)` : "nenhum Sonoff em modo DIY encontrado",
        r.encontrados.length ? "ok" : "aviso");
      carregar();
    }
  }

  $("#btn-procurar").onclick = (e) => procurar(e.currentTarget);
  $("#btn-adicionar").onclick = () => abrirAdicionar(carregar);
  $("#seg-tamanho").onclick = (e) => {
    const b = e.target.closest("[data-todos]");
    if (!b) return;
    tamanhos = { padrao: b.dataset.todos, cards: {} };
    gravarTamanhos();
    desenharRack();
  };
  $("#rack").addEventListener("click", async (e) => {
    if (e.target.closest("[data-procurar]")) return procurar(e.target.closest("button"));
    const bt = e.target.closest("[data-tamanho]");
    if (bt) {
      const id = bt.closest("[data-id]").dataset.id;
      if (bt.dataset.tamanho === tamanhos.padrao) delete tamanhos.cards[id]; else tamanhos.cards[id] = bt.dataset.tamanho;
      gravarTamanhos();
      desenharRack();
      return;
    }
    const botao = e.target.closest('[data-acao="energia"]');
    if (!botao) return;
    const id = botao.closest("[data-id]").dataset.id;
    const ligar = !botao.classList.contains("ligado");
    ocupado.add(id);
    botao.classList.add("ocupada");
    await acao(null, () => api.rele(id, ligar));
    ocupado.delete(id);
    carregar();
  });

  await carregar();
  const timer = setInterval(carregar, 5000);
  return () => clearInterval(timer);
}
