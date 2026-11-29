// Página de um aparelho: controle, medidores, dados técnicos, edição do cadastro e histórico.
import { api } from "../api.js";
import { $, INICIAL, acao, botaoEnergia, confirmar, copiar, esc, icone, led, modal, osciloscopio,
  qualidade, quando, relativo, rotativa, seloFirmware, toast, vu } from "../ui.js";

const COR_EVENTO = { online: "verde", offline: "vermelho", configuracao: "ciano", cadastro: "ciano",
  edicao: "ambar", wifi: "ambar", firmware: "ciano", home_assistant: "verde", remocao: "vermelho", info: "", busca: "" };

function lcd(d) {
  const linhas = [
    ["Modelo", d.modelo], ["Firmware", d.firmware], ["IP", d.ip ? `${d.ip}:${d.porta}` : null],
    ["Rede", d.ssid], ["Ponto de acesso", d.bssid], ["MAC", d.mac],
    ["Pulso", d.pulso ? `${d.pulso}${d.pulso_ms ? " · " + d.pulso_ms + " ms" : ""}` : null],
    ["Configurado", d.configurado_em ? quando(d.configurado_em) : null], ["Método", d.metodo_configuracao],
    ["Cadastrado", quando(d.criado_em)], ["Último contato", d.ultimo_contato ? quando(d.ultimo_contato) : null],
  ];
  return `<div class="lcd"><dl class="lcd-grade">${linhas.map(([k, v]) =>
    `<dt>${k}</dt><dd>${esc(v ?? "—")}</dd>`).join("")}</dl></div>`;
}

function formulario(d) {
  return `<form id="form-edit" class="campos">
    <div class="campo"><label for="f-apelido">Apelido</label><input class="entrada" id="f-apelido" maxlength="60" value="${esc(d.apelido || "")}" placeholder="Luz da sala"></div>
    <div class="campo"><label for="f-local">Local</label><input class="entrada" id="f-local" maxlength="60" value="${esc(d.local || "")}" placeholder="Sala"></div>
    <div class="campo"><label for="f-mac">MAC (do roteador)</label><input class="entrada mono" id="f-mac" value="${esc(d.mac || "")}" placeholder="AA:BB:CC:DD:EE:FF"></div>
    <div class="campo"><label>IP reservado no roteador</label>
      <div class="flex" style="height:44px"><label class="chave"><input type="checkbox" id="f-reservado" ${d.ip_reservado ? "checked" : ""}><span></span></label>
      <span class="mudo" style="font-size:12.5px">${d.ip_reservado ? "sim" : "não"}</span></div></div>
    <div class="campo largo"><label for="f-obs">Observações</label><textarea class="entrada" id="f-obs" maxlength="2000">${esc(d.observacoes || "")}</textarea></div>
    <div class="campo largo flex" style="justify-content:flex-end"><button class="btn primario" type="submit">${icone.check} Salvar cadastro</button></div>
  </form>`;
}

const TEXTO_FW = {
  desatualizado: ["ambar", "pulsa", "Há versão mais nova"],
  atual: ["verde", "", "Em dia com a referência"],
  desconhecido: ["", "", "Sem referência para comparar"],
};

function blocoFirmware(d) {
  const f = d.firmware_info || { situacao: "desconhecido", atual: d.firmware };
  const [cor, efeito, texto] = TEXTO_FW[f.situacao] || TEXTO_FW.desconhecido;
  const alerta = f.situacao === "desatualizado";
  return `<section class="painel parafusos ${alerta ? "fw-alerta" : ""}" id="bloco-fw"><span class="p-inf"></span>
    <div class="bloco-titulo"><span class="rotulo">Firmware</span>${led(cor, efeito)}</div>
    <div class="fw-versoes">
      <div><div class="rotulo">Instalado</div><div class="fw-num ${alerta ? "velho" : ""}">${esc(f.atual || "—")}</div></div>
      <div class="fw-seta">${alerta ? "→" : "="}</div>
      <div><div class="rotulo">Referência</div><div class="fw-num">${esc(f.referencia || "—")}</div></div>
    </div>
    <p class="mudo" style="font-size:12.5px;margin:10px 0 0">${texto}${f.origem ? ` · referência: ${esc(f.origem)}` : ""}${f.data_base ? ` · tabela de ${esc(f.data_base)}` : ""}</p>
    <div class="linha-acoes"><button class="btn ${alerta ? "primario" : ""}" id="btn-fw">${icone.chip_fw} Como atualizar</button></div>
  </section>`;
}

function guiaFirmware(d) {
  const f = d.firmware_info || {};
  const m = modal(`<h3>Atualizar o firmware</h3>
    <p class="sub">O firmware oficial da SONOFF só é atualizado pelo app <b>eWeLink</b>. Pela rede local não existe comando
    oficial de atualização. Depois, o Sonoff volta ao modo DIY e o Studio o reencontra.
    ${f.situacao === "desatualizado" ? `<br>Instalado: <b>${esc(f.atual)}</b> · referência: <b>${esc(f.referencia)}</b>.` : ""}</p>
    <ol class="guia-fw">
      <li><b>Pareie no eWeLink.</b> Segure o botão ~5 s até o LED piscar <b>duas curtas e uma longa</b> e adicione o aparelho no app
        (o celular e o Sonoff precisam de internet). Ao parear, o Sonoff <b>sai do modo DIY</b>: o Studio e o Home Assistant
        deixam de controlá-lo até o passo 4.</li>
      <li><b>Atualize.</b> No app, abra o aparelho → <b>Configurações</b> → <b>Atualização de firmware</b>. Não desligue a energia durante a gravação.</li>
      <li><b>Confira a versão</b> nas configurações do app. Se ele disser que já está na última versão, não há o que fazer: a liberação da SONOFF é gradual.</li>
      <li><b>Volte ao modo DIY</b> pelo Studio: modo AP (segure ~5 s duas vezes, até piscar rápido) e use <b>Configurar pelo modo AP</b> abaixo, já com o ID deste aparelho.</li>
      <li>Se quiser, remova o aparelho da conta eWeLink depois. Na volta, o histórico registra "firmware mudou de … para …".</li>
    </ol>
    <div class="aviso">
      ⚠ Firmware 3.7.6 ou mais novo exige o ID do aparelho nos comandos. O Studio, o <code>sonoff.py</code> e a integração do
      Home Assistant já enviam o ID. Firmware novo pode bloquear a gravação de firmware alternativo (Tasmota/ESPHome).
      Se o aparelho funciona bem, atualizar é opcional.</div>
    <div class="linha-acoes" style="justify-content:flex-end">
      <button class="btn fantasma" data-fechar>Fechar</button>
      <a class="btn primario" href="#/configurar/${esc(d.id)}">${icone.enviar} Configurar pelo modo AP</a>
    </div>`);
  m.el.querySelector("a.primario").addEventListener("click", () => m.fechar());
}

function eventos(lista) {
  if (!lista.length) return '<p class="mudo">Sem eventos ainda.</p>';
  return `<ul class="eventos">${lista.map((e) => `<li>${led(COR_EVENTO[e.tipo] || "")}
    <time>${quando(e.criado_em)}</time><span>${esc(e.mensagem)}</span></li>`).join("")}</ul>`;
}

function trocarWifi(d, recarregar) {
  const m = modal(`<h3>Trocar a rede Wi-Fi</h3>
    <p class="sub">O Sonoff ${esc(d.nome)} vai sair da rede <b>${esc(d.ssid || "atual")}</b> e entrar na nova.
    Se os dados estiverem errados, ele fica fora da rede e precisa ser configurado de novo pelo modo AP.</p>
    <form class="campos" id="form-wifi">
      <div class="campo largo"><label for="w-ssid">Nova rede (2,4 GHz)</label><input class="entrada" id="w-ssid" required></div>
      <div class="campo largo"><label for="w-senha">Senha</label><input class="entrada" id="w-senha" type="password" required autocomplete="off"></div>
      <div class="campo largo aviso">A senha é enviada só ao aparelho e não é gravada.</div>
      <div class="campo largo linha-acoes" style="justify-content:flex-end">
        <button type="button" class="btn fantasma" data-fechar>Cancelar</button>
        <button class="btn perigo" type="submit">${icone.wifi} Trocar rede</button></div>
    </form>`);
  $("#form-wifi", m.el).onsubmit = async (ev) => {
    ev.preventDefault();
    const r = await acao(ev.submitter, () => api.trocarWifi(d.id, $("#w-ssid", m.el).value, $("#w-senha", m.el).value));
    if (r) {
      m.fechar();
      toast(r.confirmado ? "o Sonoff aceitou a nova rede e vai reiniciar" : "comando enviado; o Sonoff pode ter reiniciado antes de confirmar", "aviso");
      recarregar();
    }
  };
}

export async function paginaDispositivo(alvo, id) {
  let d;
  let primeira = true;

  async function carregar() {
    try {
      d = await api.dispositivo(id);
    } catch (e) {
      alvo.innerHTML = `<div class="painel aviso erro">${esc(e.message)} · <a href="#/">voltar</a></div>`;
      return;
    }
    const q = qualidade(d.rssi);
    const ligado = d.estado === "on";
    const editando = !primeira && alvo.contains(document.activeElement) && document.activeElement.closest("#form-edit");
    const blocoTopo = `
      <div class="painel parafusos"><span class="p-inf"></span>
        <div class="cabecalho-disp">
          <a class="btn pequeno fantasma" href="#/" aria-label="Voltar">${icone.voltar}</a>
          ${led(d.online ? "verde" : "vermelho", d.online ? "" : "pulsa")}
          <div style="flex:1;min-width:200px">
            <h1 class="gravado">${esc(d.nome)}</h1>
            <div class="sub">${esc(d.id)} · ${esc(d.modelo || "modelo desconhecido")}${d.local ? " · " + esc(d.local) : ""}</div>
          </div>
          ${seloFirmware(d.firmware_info)}
          <span class="chip ${d.online ? (ligado ? "on" : "") : "off"}">${d.online ? (ligado ? "ligado" : "desligado") : "offline · " + relativo(d.ultimo_contato)}</span>
          <button class="btn" id="btn-atualizar">${icone.atualizar} Ler agora</button>
        </div>
        <div class="controles-disp">
          <div style="display:flex;flex-direction:column;align-items:center;gap:10px">
            ${botaoEnergia(ligado, !d.online)}<div class="rotulo">Relé</div></div>
          <div style="display:flex;flex-direction:column;gap:10px;min-width:0">
            <div class="flex entre"><span class="rotulo">Sinal Wi-Fi</span><span class="vu-legenda">${d.rssi != null ? `${esc(d.rssi)} dBm · ${esc(q.texto)}` : "sem leitura"}</span></div>
            <div class="flex" style="gap:16px;align-items:flex-end">${vu(d.online ? d.rssi : null, 16, true)}</div>
            ${osciloscopio(d.leituras)}
          </div>
          <div id="rotativa">${rotativa(d.inicial, !d.online)}</div>
        </div>
        ${d.ultimo_erro && !d.online ? `<div class="aviso erro" style="margin-top:16px">Último erro: ${esc(d.ultimo_erro)}</div>` : ""}
      </div>`;

    if (primeira || !editando) {
      alvo.innerHTML = `${blocoTopo}
        <div class="espaco"></div>
        <div class="grade-disp">
          <div style="display:flex;flex-direction:column;gap:18px">
            ${blocoFirmware(d)}
            <section class="painel parafusos"><span class="p-inf"></span>
              <div class="bloco-titulo"><span class="rotulo">Dados técnicos</span>${led(d.online ? "verde" : "")}</div>
              ${lcd(d)}
            </section>
            <section class="painel parafusos"><span class="p-inf"></span>
              <div class="bloco-titulo"><span class="rotulo">API local · comandos</span></div>
              ${Object.entries(d.api_local).map(([k, v]) => `<div class="rotulo" style="margin-top:6px">${k}</div>
                <div class="codigo">${esc(v)}<button class="btn pequeno fantasma" data-copiar="${esc(v)}" aria-label="copiar">${icone.copiar}</button></div>`).join("")}
              <div class="rotulo" style="margin-top:6px">Home Assistant</div>
              <div class="codigo">${esc(d.home_assistant.entidade)} (integração ${esc(d.home_assistant.integracao)})<button class="btn pequeno fantasma" data-copiar="${esc(d.home_assistant.entidade)}" aria-label="copiar">${icone.copiar}</button></div>
            </section>
          </div>
          <div style="display:flex;flex-direction:column;gap:18px">
            <section class="painel parafusos"><span class="p-inf"></span>
              <div class="bloco-titulo"><span class="rotulo">Cadastro</span><span class="mudo" style="font-size:12px">salvo no banco local</span></div>
              ${formulario(d)}
            </section>
            <section class="painel parafusos"><span class="p-inf"></span>
              <div class="bloco-titulo"><span class="rotulo">Histórico</span></div>
              <div id="eventos">${eventos(d.eventos)}</div>
            </section>
            <section class="painel parafusos"><span class="p-inf"></span>
              <div class="bloco-titulo"><span class="rotulo">Manutenção</span></div>
              <div class="linha-acoes" style="margin-top:0">
                <button class="btn" id="btn-ha">${icone.enviar} Adicionar ao Home Assistant</button>
                <button class="btn" id="btn-wifi" ${d.online ? "" : "disabled"}>${icone.wifi} Trocar rede Wi-Fi</button>
                <a class="btn" href="#/configurar/${esc(d.id)}">${icone.enviar} Reconfigurar pelo modo AP</a>
                <button class="btn perigo" id="btn-remover">${icone.lixo} Remover do cadastro</button>
              </div>
            </section>
          </div>
        </div>`;
      ligar();
    } else {
      $("#eventos").innerHTML = eventos(d.eventos);      // não interrompe a edição do formulário
    }
    primeira = false;
  }

  function ligar() {
    $("#btn-atualizar").onclick = async (e) => { if (await acao(e.currentTarget, () => api.atualizar(id), "leitura atualizada")) carregar(); };
    alvo.querySelector('[data-acao="energia"]').onclick = async (e) => {
      e.currentTarget.classList.add("ocupada");
      await acao(null, () => api.rele(id, d.estado !== "on"));
      carregar();
    };
    $("#rotativa").onclick = async (e) => {
      const op = e.target.closest(".rot-op");
      if (!op || op.disabled || op.dataset.v === d.inicial) return;
      if (await acao(null, () => api.inicial(id, op.dataset.v), `ao voltar a energia: ${INICIAL[op.dataset.v]}`)) carregar();
    };
    $("#form-edit").onsubmit = async (ev) => {
      ev.preventDefault();
      const r = await acao(ev.submitter, () => api.editar(id, {
        apelido: $("#f-apelido").value, local: $("#f-local").value, mac: $("#f-mac").value,
        ip_reservado: $("#f-reservado").checked, observacoes: $("#f-obs").value,
      }), "cadastro salvo");
      if (r) { document.activeElement?.blur(); carregar(); }
    };
    $("#btn-wifi").onclick = () => trocarWifi(d, carregar);
    $("#btn-fw").onclick = () => guiaFirmware(d);
    $("#btn-ha").onclick = async (e) => {
      const r = await acao(e.currentTarget, () => api.haAdicionar([id]));
      if (!r) return;
      const x = r.resultados[0];
      toast(`${d.nome}: ${x.mensagem}`, { adicionado: "ok", ja_existe: "info", descoberto: "aviso" }[x.situacao] || "erro");
      carregar();
    };
    $("#btn-remover").onclick = async () => {
      if (await confirmar("Remover do cadastro?", `O Sonoff <b>${esc(d.nome)}</b> sai do banco local e do painel.
        O aparelho em si não é alterado e continua na rede; ele volta se for encontrado numa busca.`, "Remover", true)) {
        if (await acao(null, () => api.remover(id), "removido do cadastro")) location.hash = "#/";
      }
    };
  }

  const copiarClique = (e) => { const b = e.target.closest("[data-copiar]"); if (b) copiar(b.dataset.copiar); };
  alvo.addEventListener("click", copiarClique);      // registrado uma vez só
  await carregar();
  const timer = setInterval(carregar, 5000);
  return () => { clearInterval(timer); alvo.removeEventListener("click", copiarClique); };
}
