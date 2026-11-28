// Atividade: eventos de todos os aparelhos e histórico das configurações.
import { api } from "../api.js";
import { esc, led, quando } from "../ui.js";

const COR = { online: "verde", offline: "vermelho", configuracao: "ciano", cadastro: "ciano", edicao: "ambar",
  wifi: "ambar", remocao: "vermelho", busca: "", info: "" };
const COR_STATUS = { sucesso: "verde", falha: "vermelho", cancelado: "ambar", executando: "ciano", aguardando_usuario: "ambar" };

export async function paginaAtividade(alvo) {
  async function carregar() {
    const [{ eventos }, { configuracoes }] = await Promise.all([api.eventos(), api.historico()]);
    alvo.innerHTML = `
      <div class="grade-disp">
        <section class="painel parafusos"><span class="p-inf"></span>
          <div class="bloco-titulo"><span class="rotulo">Eventos recentes</span><span class="mudo" style="font-size:12px">${eventos.length}</span></div>
          ${eventos.length ? `<ul class="eventos" style="max-height:640px">${eventos.map((e) => `<li>${led(COR[e.tipo] || "")}
            <time>${quando(e.criado_em)}</time>
            <span>${e.dispositivo ? `<a class="disp" href="#/dispositivo/${esc(e.dispositivo)}">${esc(e.dispositivo)}</a> · ` : ""}${esc(e.mensagem)}</span></li>`).join("")}</ul>`
            : '<p class="mudo">Nenhum evento ainda.</p>'}
        </section>
        <section class="painel parafusos"><span class="p-inf"></span>
          <div class="bloco-titulo"><span class="rotulo">Configurações feitas</span></div>
          ${configuracoes.length ? `<ul class="eventos" style="max-height:640px">${configuracoes.map((c) => {
            const feitas = c.etapas.filter((e) => e.estado === "ok").length;
            const erro = c.etapas.find((e) => e.estado === "erro");
            return `<li>${led(COR_STATUS[c.status] || "")}<time>${quando(c.criado_em)}</time>
              <span><b>${esc(c.dispositivo || "ID não informado")}</b> · ${esc(c.status)} · ${feitas}/${c.etapas.length} etapas
              ${erro ? `<br><span class="mudo">${esc(erro.titulo)}: ${esc(erro.detalhe)}</span>` : ""}</span></li>`;
          }).join("")}</ul>` : '<p class="mudo">Nenhuma configuração feita por esta interface ainda.</p>'}
        </section>
      </div>`;
  }
  try { await carregar(); } catch (e) { alvo.innerHTML = `<div class="painel aviso erro">${esc(e.message)}</div>`; }
  const timer = setInterval(() => carregar().catch(() => {}), 8000);
  return () => clearInterval(timer);
}
