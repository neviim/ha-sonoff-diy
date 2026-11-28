// Configuração de um Sonoff novo: instruções, parâmetros e acompanhamento ao vivo de cada etapa.
import { api } from "../api.js";
import { estadoGlobal } from "../app.js";
import { $, acao, esc, icone, led, toast } from "../ui.js";

const ICONE_ETAPA = {
  credenciais: icone.chave, conectar_ap: icone.wifi, ler_pagina: icone.pagina, enviar: icone.enviar,
  confirmar: icone.check, restaurar: icone.atualizar, localizar: icone.alvo, registrar: icone.banco,
};
const TEXTO_STATUS = {
  executando: "em andamento", aguardando_usuario: "aguardando você", sucesso: "concluído",
  falha: "falhou", cancelado: "cancelado",
};

function duracao(e) {
  if (!e.inicio) return "";
  const s = ((e.fim || Date.now() / 1000) - e.inicio);
  return s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
}

function formulario(estado) {
  const env = estado?.env || {};
  return `
    <section class="painel parafusos"><span class="p-inf"></span>
      <div class="bloco-titulo"><span class="rotulo"><span class="passo-num">1</span>Modo AP no Sonoff</span></div>
      <div class="instrucao"><span class="led-demo duplo"></span>
        <p>Segure o botão <b>~5 s</b> até o LED piscar <b>duas curtas e uma longa</b>. Solte.</p></div>
      <div class="instrucao"><span class="led-demo rapido"></span>
        <p>Segure de novo <b>~5 s</b> até o LED piscar <b>rápido sem parar</b>. Solte: ele está em modo AP.</p></div>
      <div class="aviso" style="margin-top:6px">⚡ O Sonoff trabalha em 127/220 V. Na caixa de luz, aperte o botão sem encostar nos fios.</div>
    </section>

    <section class="painel parafusos" style="margin-top:18px"><span class="p-inf"></span>
      <div class="bloco-titulo"><span class="rotulo"><span class="passo-num">2</span>Identificação</span></div>
      <div class="campo"><label for="c-id">ID do aparelho (nome da rede Wi-Fi que ele criou)</label>
        <div class="entrada-prefixo"><span>ITEAD-</span><input id="c-id" maxlength="10" placeholder="1000xxxxxx"
          autocomplete="off" spellcheck="false" value="${esc(env.sonoff_id || "")}"></div></div>
      <p class="mudo" style="font-size:12px;margin:10px 0 0">${estado?.macos
        ? "Com o ID, o Wi-Fi deste Mac vai para a rede do Sonoff sozinho. Sem ele, conecte manualmente (senha 12345678)."
        : "Conecte este computador à rede ITEAD-… (senha 12345678) antes de iniciar."}</p>
    </section>

    <section class="painel parafusos" style="margin-top:18px"><span class="p-inf"></span>
      <div class="bloco-titulo"><span class="rotulo"><span class="passo-num">3</span>Rede de destino (2,4 GHz)</span></div>
      <div class="segmento" id="c-fonte">
        <button type="button" data-v="env" class="${env.existe ? "ativo" : ""}">Usar o .env</button>
        <button type="button" data-v="manual" class="${env.existe ? "" : "ativo"}">Digitar agora</button>
      </div>
      <div id="c-env" class="${env.existe ? "" : "oculto"}" style="margin-top:12px">
        ${env.existe && env.tem_senha
          ? `<div class="aviso ok">${led("verde")} Rede <b>${esc(env.ssid)}</b> · senha no .env (não exibida)</div>`
          : `<div class="aviso erro">O .env não tem nome e senha da rede. Chaves aceitas: ${esc((env.chaves_ssid || []).join(", "))}</div>`}
      </div>
      <div id="c-manual" class="campos ${env.existe ? "oculto" : ""}" style="margin-top:12px">
        <div class="campo largo"><label for="c-ssid">Nome da rede</label><input class="entrada" id="c-ssid" autocomplete="off"></div>
        <div class="campo largo"><label for="c-senha">Senha</label><input class="entrada" id="c-senha" type="password" autocomplete="off"></div>
        <div class="campo largo mudo" style="font-size:12px">A senha vai só para o aparelho; não é gravada no banco nem em arquivos.</div>
      </div>
      <div class="campo" style="margin-top:14px"><label for="c-espera">Tempo máximo esperando o modo AP</label>
        <select class="entrada" id="c-espera"><option value="120">2 min</option><option value="300" selected>5 min</option><option value="600">10 min</option></select></div>
      <button class="btn primario" id="c-iniciar" style="width:100%;margin-top:18px;padding:14px">${icone.enviar} Iniciar configuração</button>
    </section>`;
}

function palco() {
  return `
    <section class="painel parafusos"><span class="p-inf"></span>
      <div class="palco">
        <div>
          <div class="dial" id="dial" style="--p:0"><div class="dial-centro"><div>
            <div class="dial-valor" id="dial-valor">0<small>%</small></div>
            <div class="dial-estado" id="dial-estado">pronto</div></div></div></div>
          <div id="acoes-tarefa" style="display:flex;justify-content:center;margin-top:20px;gap:10px"></div>
        </div>
        <div style="position:relative"><span class="fio" id="fio" style="height:0"></span><ol class="cadeia" id="cadeia"></ol></div>
      </div>
    </section>
    <div id="manual"></div>
    <div id="resultado"></div>
    <section class="painel parafusos" style="margin-top:18px"><span class="p-inf"></span>
      <div class="bloco-titulo"><span class="rotulo">Console</span><span class="mudo mono" style="font-size:11px" id="tarefa-id"></span></div>
      <div class="console" id="console"><div class="mudo">Aguardando o início…</div></div>
    </section>`;
}

const ETAPAS_PADRAO = [
  ["credenciais", "Credenciais da rede"], ["conectar_ap", "Conexão com o Sonoff"], ["ler_pagina", "Página de configuração"],
  ["enviar", "Envio da rede"], ["confirmar", "Confirmação"], ["restaurar", "Wi-Fi do computador"],
  ["localizar", "Localização na rede"], ["registrar", "Cadastro"],
].map(([id, titulo]) => ({ id, titulo, estado: "pendente", detalhe: "" }));

function desenhar(t) {
  const etapas = t?.etapas || ETAPAS_PADRAO;
  $("#cadeia").innerHTML = etapas.map((e) => `<li class="no ${e.estado}">
      <span class="no-icone">${e.estado === "ok" ? icone.check : e.estado === "erro" ? icone.x : ICONE_ETAPA[e.id]}</span>
      <div><div class="no-titulo">${esc(e.titulo)}</div><div class="no-detalhe">${esc(e.detalhe || e.descricao || "")}</div></div>
      <span class="no-tempo">${duracao(e)}</span></li>`).join("");
  const feitos = etapas.filter((e) => ["ok", "pulado", "erro"].includes(e.estado)).length;
  const fio = $("#fio"), cadeia = $("#cadeia");
  const nos = cadeia.querySelectorAll(".no");
  const ultimo = nos[Math.max(0, Math.min(feitos, nos.length - 1))];
  fio.style.height = feitos ? `${ultimo.offsetTop + 18 - 18}px` : "0";

  const p = t?.progresso ?? 0;
  const dial = $("#dial");
  dial.style.setProperty("--p", p);
  dial.className = `dial ${t?.status || ""}`;
  $("#dial-valor").innerHTML = `${p}<small>%</small>`;
  $("#dial-estado").textContent = t ? TEXTO_STATUS[t.status] || t.status : "pronto";

  if (!t) return;
  $("#tarefa-id").textContent = `tarefa ${t.id}`;
  const cons = $("#console");
  const noFim = cons.scrollTop + cons.clientHeight >= cons.scrollHeight - 20;
  cons.innerHTML = t.log.map((l) => {
    const h = new Date(l.t * 1000).toLocaleTimeString("pt-BR");
    return `<div><span class="t">${h}</span><span class="${l.nivel}">${esc(l.mensagem)}</span></div>`;
  }).join("") || '<div class="mudo">…</div>';
  if (noFim) cons.scrollTop = cons.scrollHeight;

  $("#manual").innerHTML = t.url_manual ? `<div class="painel aviso" style="margin-top:18px">
      <b>Formato de página não reconhecido.</b> Abra <a href="${esc(t.url_manual)}" target="_blank" rel="noopener">${esc(t.url_manual)}</a>,
      preencha a rede <b>${esc(t.ssid || "")}</b> e a senha e salve. O computador continua na rede do Sonoff até lá;
      esta tela segue sozinha quando o aparelho aceitar.</div>` : "";

  const ativa = t.status === "executando" || t.status === "aguardando_usuario";
  $("#acoes-tarefa").innerHTML = ativa
    ? `<button class="btn perigo" id="btn-cancelar">${icone.x} Cancelar</button>`
    : `<button class="btn" id="btn-nova">${icone.atualizar} Nova configuração</button>`;

  if (t.status === "sucesso" && t.resultado) {
    const d = t.resultado;
    $("#resultado").innerHTML = `<section class="painel parafusos" style="margin-top:18px"><span class="p-inf"></span>
      <div class="resultado">${led("verde")}<div style="flex:1"><div class="modulo-nome">${esc(d.nome)} está na rede ${esc(t.ssid)}</div>
      <div class="modulo-id">${esc(d.ip)}:${esc(d.porta)} · ${esc(d.modelo || "")} · firmware ${esc(d.firmware || "?")}</div></div>
      <a class="btn primario" href="#/dispositivo/${esc(d.id)}">Abrir aparelho</a></div></section>`;
  } else if (t.status === "falha") {
    $("#resultado").innerHTML = `<div class="painel aviso erro" style="margin-top:18px"><b>Não concluiu:</b> ${esc(t.erro || "")}<br>
      Confira o LED (piscando rápido = modo AP), o ID e se a rede é 2,4 GHz. Depois tente de novo.</div>`;
  } else if (t.status === "cancelado") {
    $("#resultado").innerHTML = `<div class="painel aviso" style="margin-top:18px">Configuração cancelada. O Wi-Fi do computador foi devolvido à rede normal.</div>`;
  } else {
    $("#resultado").innerHTML = "";
  }
}

export async function paginaConfigurar(alvo, idRota) {
  let estado = estadoGlobal.atual;
  try { estado = await api.estado(); } catch { /* usa o último */ }
  alvo.innerHTML = `<div class="titulo-secao" style="margin-top:4px"><h2>Configurar um Sonoff novo</h2>
      <span class="mudo" style="font-size:12.5px">modo AP → modo DIY na sua rede, sem nuvem</span></div>
    <div class="grade-config"><div id="col-form">${formulario(estado)}</div><div id="col-palco">${palco()}</div></div>`;
  desenhar(null);
  if (idRota) $("#c-id").value = idRota.toLowerCase();

  let tarefa = estado?.configuracao_ativa || null;
  let timer = null;
  let fonte = estado?.env?.existe ? "env" : "manual";

  $("#c-fonte").onclick = (e) => {
    const b = e.target.closest("button"); if (!b) return;
    fonte = b.dataset.v;
    [...$("#c-fonte").children].forEach((x) => x.classList.toggle("ativo", x === b));
    $("#c-env").classList.toggle("oculto", fonte !== "env");
    $("#c-manual").classList.toggle("oculto", fonte !== "manual");
  };

  async function acompanhar() {
    if (!tarefa) return;
    try {
      const t = await api.andamento(tarefa);
      desenhar(t);
      const ativa = t.status === "executando" || t.status === "aguardando_usuario";
      $("#c-iniciar").disabled = ativa;
      if (!ativa) {
        clearInterval(timer); timer = null;
        if (t.status === "sucesso") toast("Sonoff configurado e cadastrado", "ok");
      }
    } catch (e) { toast(e.message, "erro"); clearInterval(timer); timer = null; }
  }

  function iniciarAcompanhamento() {
    clearInterval(timer);
    acompanhar();
    timer = setInterval(acompanhar, 700);
  }

  $("#c-iniciar").onclick = async (e) => {
    const id = $("#c-id").value.trim().toLowerCase().replace(/^itead-/, "");
    if (id && !/^[0-9a-f]{10}$/.test(id)) return toast("o ID tem 10 caracteres (0-9, a-f)", "erro");
    const dados = { id, usar_env: fonte === "env", espera: Number($("#c-espera").value) };
    if (fonte === "manual") {
      dados.ssid = $("#c-ssid").value.trim();
      dados.senha = $("#c-senha").value;
      if (!dados.ssid || !dados.senha) return toast("informe o nome e a senha da rede", "erro");
    }
    const t = await acao(e.currentTarget, () => api.configurar(dados));
    if (t) {
      if (fonte === "manual") $("#c-senha").value = "";      // não deixa a senha na tela
      tarefa = t.id;
      iniciarAcompanhamento();
    }
  };

  $("#col-palco").addEventListener("click", async (e) => {
    if (e.target.closest("#btn-cancelar") && tarefa) {
      await acao(e.target.closest("button"), () => api.cancelar(tarefa), "cancelando…");
    } else if (e.target.closest("#btn-nova")) {
      tarefa = null; desenhar(null);
      $("#console").innerHTML = '<div class="mudo">Aguardando o início…</div>';
      $("#acoes-tarefa").innerHTML = ""; $("#resultado").innerHTML = ""; $("#manual").innerHTML = "";
      $("#c-iniciar").disabled = false;
    }
  });

  if (tarefa) iniciarAcompanhamento();
  return () => clearInterval(timer);
}
