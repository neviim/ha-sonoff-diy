// Roteador (hash), barra de status e ciclo de atualização das páginas.
import { api } from "./api.js";
import { $, $$, esc, led } from "./ui.js";
import { paginaPainel } from "./paginas/painel.js";
import { paginaDispositivo } from "./paginas/dispositivo.js";
import { paginaConfigurar } from "./paginas/configurar.js";
import { paginaAtividade } from "./paginas/atividade.js";
import { paginaHomeAssistant } from "./paginas/homeassistant.js";

const rotas = [
  [/^#?\/?$/, "painel", paginaPainel],
  [/^#\/dispositivo\/([0-9a-f]{10})$/i, "painel", paginaDispositivo],
  [/^#\/configurar(?:\/([0-9a-f]{10}))?$/i, "configurar", paginaConfigurar],
  [/^#\/atividade$/, "atividade", paginaAtividade],
  [/^#\/home-assistant$/, "home-assistant", paginaHomeAssistant],
];

let limparPagina = null;
export const estadoGlobal = { atual: null };

async function navegar() {
  if (limparPagina) { try { limparPagina(); } catch { /* ignora */ } limparPagina = null; }
  const hash = location.hash || "#/";
  const [, nome, pagina] = rotas.find(([rx]) => rx.test(hash)) || rotas[0];
  const params = (rotas.find(([rx]) => rx.test(hash))?.[0].exec(hash) || []).slice(1);
  $$(".nav a").forEach((a) => a.classList.toggle("ativo", a.dataset.rota === nome));
  const alvo = $("#conteudo");
  alvo.innerHTML = '<div class="carregando">CARREGANDO…</div>';
  window.scrollTo({ top: 0 });
  limparPagina = (await pagina(alvo, ...params)) || null;
}

async function atualizarStatus() {
  try {
    const e = await api.estado();
    estadoGlobal.atual = e;
    const v = $("#versao-projeto");                      // versão vem do manifest.json: muda sozinha
    if (v) {
      v.hidden = !e.versao_projeto;
      v.textContent = e.versao_projeto ? `v${e.versao_projeto}` : "";
      v.title = e.versao_projeto ? `Sonoff DIY v${e.versao_projeto} · script ${e.versao}` : "";
    }
    const { total, online } = e.dispositivos;
    $("#status-topo").innerHTML = `
      <span class="status-item" title=".env ${e.env.existe ? "com a rede " + esc(e.env.ssid || "") : "não encontrado"}">
        ${led(e.env.existe && e.env.tem_senha ? "verde" : "ambar")} .env</span>
      <span class="status-item" title="aparelhos respondendo">${led(online ? "verde" : total ? "vermelho" : "")} ${online}/${total} online</span>
      ${e.dispositivos.firmware_desatualizado ? `<span class="status-item fw" title="aparelhos com firmware mais novo disponível">${led("ambar", "pulsa")} ${e.dispositivos.firmware_desatualizado} firmware</span>` : ""}
      <span class="status-item" title="configuração em andamento">${led(e.configuracao_ativa ? "ambar" : "", e.configuracao_ativa ? "pulsa" : "")} config</span>`;
  } catch {
    $("#status-topo").innerHTML = `<span class="status-item">${led("vermelho", "pisca")} servidor offline</span>`;
  }
}

window.addEventListener("hashchange", navegar);
navegar();
atualizarStatus();
setInterval(atualizarStatus, 5000);
