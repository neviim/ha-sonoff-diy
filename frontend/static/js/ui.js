// Componentes visuais (LED, VU, osciloscópio, chave rotativa, toasts, modal) e utilitários.

export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const $ = (sel, raiz = document) => raiz.querySelector(sel);
export const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

export const icone = {
  energia: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 3.5v8"/><path d="M6.8 6.6a7.5 7.5 0 1 0 10.4 0"/></svg>',
  busca: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/></svg>',
  mais: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  atualizar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11a8 8 0 0 0-14.6-4.5L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.6 4.5L20 16"/><path d="M20 20v-4h-4"/></svg>',
  wifi: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2.5 8.8a14 14 0 0 1 19 0"/><path d="M5.8 12.3a9 9 0 0 1 12.4 0"/><path d="M9.2 15.8a4 4 0 0 1 5.6 0"/><circle cx="12" cy="19" r="1.2" fill="currentColor"/></svg>',
  chave: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="8" cy="15" r="4"/><path d="m11 12 8-8M16 7l2 2M14 9l2 2"/></svg>',
  rede: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><path d="M6.5 10v4a3 3 0 0 0 3 3H14"/></svg>',
  pagina: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/></svg>',
  enviar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 3 10 14"/><path d="m21 3-7 18-4-7-7-4z"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  voltar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 6l-6 6 6 6"/></svg>',
  alvo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>',
  banco: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5.5" rx="7.5" ry="2.8"/><path d="M4.5 5.5v13c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8v-13M4.5 12c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8"/></svg>',
  lixo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
  copiar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></svg>',
  x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  chip_fw: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/><path d="m10 13 2-2 2 2"/></svg>',
  expandir: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg>',
  recolher: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 10h-6V4M4 14h6v6M14 10l7-7M10 14l-7 7"/></svg>',
  pulso: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l2-6 4 12 2-6h6"/></svg>',
};

// ---------------------------------------------------------------- formatação
export function quando(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function relativo(ts) {
  if (!ts) return "nunca";
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 45) return "agora";
  if (s < 3600) return `há ${Math.round(s / 60)} min`;
  if (s < 86400) return `há ${Math.round(s / 3600)} h`;
  return quando(ts);
}

export function qualidade(rssi) {
  if (rssi == null) return { texto: "sem leitura", cor: "" };
  if (rssi >= -60) return { texto: "ótimo", cor: "verde" };
  if (rssi >= -70) return { texto: "bom", cor: "verde" };
  if (rssi >= -80) return { texto: "fraco", cor: "ambar" };
  return { texto: "muito fraco", cor: "vermelho" };
}

export const INICIAL = { on: "Liga", off: "Fica desligado", stay: "Último estado" };

// ---------------------------------------------------------------- componentes
export function led(cor = "", extra = "") {
  return `<span class="led ${cor} ${extra}" aria-hidden="true"></span>`;
}

/** Medidor VU de sinal: -90 dBm (vazio) a -35 dBm (cheio). */
export function vu(rssi, segmentos = 12, grande = false) {
  const nivel = rssi == null ? 0 : Math.round(Math.min(1, Math.max(0, (rssi + 90) / 55)) * segmentos);
  let barras = "";
  for (let i = 0; i < segmentos; i++) {
    const frac = i / (segmentos - 1);
    const cor = frac < 0.25 ? "r" : frac < 0.5 ? "a" : "v";
    const altura = 30 + 70 * frac;
    barras += `<i class="${i < nivel ? "on " + cor : ""}" style="height:${altura}%"></i>`;
  }
  return `<div class="vu ${grande ? "grande" : ""}" role="img" aria-label="sinal ${esc(rssi ?? "sem leitura")} dBm">${barras}</div>`;
}

/** Osciloscópio com o histórico do sinal (leituras: [{rssi, criado_em}]). */
export function osciloscopio(leituras, pequeno = false) {
  const pontos = (leituras || []).filter((l) => l.rssi != null);
  if (pontos.length < 2) {
    return `<div class="osc ${pequeno ? "pequeno" : ""}"><div class="vazio">${pequeno ? "" : "AGUARDANDO LEITURAS"}</div></div>`;
  }
  const L = 100, A = 40, min = -95, max = -30;
  const xy = pontos.map((p, i) => {
    const x = (i / (pontos.length - 1)) * L;
    const y = A - ((Math.min(max, Math.max(min, p.rssi)) - min) / (max - min)) * (A - 4) - 2;
    return [x.toFixed(2), y.toFixed(2)];
  });
  const linha = xy.map((p) => p.join(",")).join(" ");
  const area = `0,${A} ${linha} ${L},${A}`;
  return `<div class="osc ${pequeno ? "pequeno" : ""}"><svg viewBox="0 0 ${L} ${A}" preserveAspectRatio="none">
    <polygon class="area" points="${area}"/><polyline class="linha" points="${linha}"/></svg></div>`;
}

/** Trilha do relé (sinal digital): linha alta = ligado, baixa = desligado, falha = fora do ar.
 *  O último ponto é o estado atual, para a linha mudar no mesmo instante do botão. */
export function trilhaEstado(leituras, estadoAtual, online = true, mini = false) {
  const pts = (leituras || []).map((l) => (l.online ? (l.estado === "on" ? 1 : l.estado === "off" ? 0 : null) : null));
  pts.push(online ? (estadoAtual === "on" ? 1 : estadoAtual === "off" ? 0 : null) : null);
  const L = 100, A = 40, ALTO = 9, BAIXO = 31;
  const n = Math.max(pts.length - 1, 1);
  const x = (i) => ((i / n) * L).toFixed(2);
  const y = (v) => (v ? ALTO : BAIXO);
  let d = "", area = "", anterior = null;
  pts.forEach((v, i) => {
    if (v == null) { anterior = null; return; }
    if (anterior == null) { d += `M${x(i)},${y(v)} `; area += `M${x(i)},${A} V${y(v)} `; }
    else { d += `H${x(i)} V${y(v)} `; area += `H${x(i)} V${y(v)} `; }
    if (i === pts.length - 1 || pts[i + 1] == null) area += `H${x(i)} V${A} Z `;
    anterior = v;
  });
  if (pts.length === 1 && pts[0] != null) {            // um ponto só: linha reta no nível atual
    d = `M0,${y(pts[0])} H${L}`; area = `M0,${A} V${y(pts[0])} H${L} V${A} Z`;
  }
  const atual = pts[pts.length - 1];
  const classe = atual === 1 ? "on" : atual === 0 ? "off" : "fora";
  return `<div class="trilha ${classe} ${mini ? "mini" : ""}" title="histórico do relé: alto = ligado, baixo = desligado">
    <span class="trilha-rot alto">ON</span><span class="trilha-rot baixo">OFF</span>
    <svg viewBox="0 0 ${L} ${A}" preserveAspectRatio="none">
      <line class="guia" x1="0" x2="${L}" y1="${ALTO}" y2="${ALTO}"/><line class="guia" x1="0" x2="${L}" y1="${BAIXO}" y2="${BAIXO}"/>
      ${area ? `<path class="area" d="${area}"/>` : ""}${d ? `<path class="linha" d="${d}"/>` : ""}
    </svg>${atual == null ? '<div class="vazio">FORA DO AR</div>' : ""}</div>`;
}

/** Chave rotativa de 3 posições para o estado ao voltar a energia. */
export function rotativa(valor, desabilitada = false) {
  const angulo = { off: -55, stay: 0, on: 55 }[valor] ?? -90;
  const op = (v, t) => `<button class="rot-op ${valor === v ? "ativo" : ""}" data-v="${v}" ${desabilitada ? "disabled" : ""}>${t}</button>`;
  return `<div class="rotativa">
    <div class="rotativa-corpo">
      ${op("off", "Desl.")}${op("stay", "Último")}${op("on", "Liga")}
      <div class="knob" style="transform:rotate(${angulo}deg)"></div>
    </div>
    <div class="rotulo">Ao voltar a energia</div>
  </div>`;
}

export function botaoEnergia(ligado, desabilitado = false, pequeno = false) {
  return `<button class="energia ${ligado ? "ligado" : ""} ${pequeno ? "pequena" : ""}" ${desabilitado ? "disabled" : ""}
    aria-pressed="${ligado ? "true" : "false"}" aria-label="${ligado ? "Desligar" : "Ligar"}" data-acao="energia">${icone.energia}</button>`;
}

// ---------------------------------------------------------------- avisos e diálogos
export function toast(mensagem, tipo = "ok") {
  const cor = { ok: "verde", erro: "vermelho", aviso: "ambar", info: "ciano" }[tipo] || "ciano";
  const el = document.createElement("div");
  el.className = "toast";
  el.innerHTML = `${led(cor)}<span>${esc(mensagem)}</span>`;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), tipo === "erro" ? 6500 : 3500);
}

/** Abre um modal. conteudo: HTML; retorna {el, fechar}. */
export function modal(conteudo) {
  const fundo = document.createElement("div");
  fundo.className = "modal-fundo";
  fundo.innerHTML = `<div class="modal painel parafusos" role="dialog" aria-modal="true"><span class="p-inf"></span>${conteudo}</div>`;
  const fechar = () => { fundo.remove(); document.removeEventListener("keydown", esc_); };
  const esc_ = (e) => { if (e.key === "Escape") fechar(); };
  fundo.addEventListener("click", (e) => { if (e.target === fundo || e.target.closest("[data-fechar]")) fechar(); });
  document.addEventListener("keydown", esc_);
  document.body.appendChild(fundo);
  setTimeout(() => fundo.querySelector("input, button.primario")?.focus(), 30);
  return { el: fundo, fechar };
}

export function confirmar(titulo, texto, rotulo = "Confirmar", perigo = false) {
  return new Promise((resolve) => {
    const m = modal(`<h3>${esc(titulo)}</h3><p class="sub">${texto}</p>
      <div class="linha-acoes" style="justify-content:flex-end">
        <button class="btn fantasma" data-fechar>Cancelar</button>
        <button class="btn ${perigo ? "perigo" : "primario"}" data-ok>${esc(rotulo)}</button>
      </div>`);
    m.el.querySelector("[data-ok]").onclick = () => { m.fechar(); resolve(true); };
    m.el.addEventListener("click", (e) => { if (e.target.closest("[data-fechar]") || e.target === m.el) resolve(false); });
  });
}

/** Executa uma ação de botão mostrando estado ocupado e tratando erro. */
export async function acao(botao, func, sucesso) {
  if (botao) { botao.disabled = true; botao.classList.add("girando"); }
  try {
    const r = await func();
    if (sucesso) toast(sucesso, "ok");
    return r;
  } catch (e) {
    toast(e.message, "erro");
    return null;
  } finally {
    if (botao) { botao.disabled = false; botao.classList.remove("girando"); }
  }
}

export async function copiar(texto) {
  try { await navigator.clipboard.writeText(texto); toast("copiado", "info"); }
  catch { toast("não consegui copiar", "erro"); }
}

// Selo de firmware: "atualizar" em âmbar quando há versão mais nova conhecida.
export function seloFirmware(f, compacto = false) {
  if (!f || f.situacao !== "desatualizado") return "";
  const t = compacto ? `FW ${esc(f.atual)} ↑` : `firmware ${esc(f.atual)} → ${esc(f.referencia)}`;
  return `<span class="chip fw" title="Há firmware mais novo conhecido: ${esc(f.referencia)} (${esc(f.origem || "")})">${icone.chip_fw}${t}</span>`;
}
