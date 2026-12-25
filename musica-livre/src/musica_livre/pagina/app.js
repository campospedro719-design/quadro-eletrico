"use strict";

// Título, canal e licença vêm do YouTube: entram na página só como texto (textContent).

const CODIGO = document.querySelector("meta[name=codigo]").content;
const VERIFICACOES_AO_MESMO_TEMPO = 2;
const DISCO_CHEIO = "50%"; // só a metade direita do disco aparece atrás da capa
const SEM_CAPA = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==";
const NOMES = {
  lendo: "Lendo a licença…",
  liberado: "Liberada.",
  conferir: "Confira antes.",
  bloqueado: "Bloqueada.",
  erro: "Não deu certo.",
};

const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
const fichas = new Map(); // id do vídeo -> { id, no, canal, situacao, motivo, naPasta, baixando, vencida }

async function pedir(metodo, rota, dados = {}) {
  const leitura = metodo === "GET";
  let resposta;
  try {
    resposta = await fetch(leitura ? `${rota}?${new URLSearchParams(dados)}` : rota, {
      method: metodo,
      headers: { "X-Codigo": CODIGO, "Content-Type": "application/json" },
      body: leitura ? undefined : JSON.stringify(dados),
    });
  } catch {
    throw new Error("O programa foi fechado. Abra de novo e recarregue esta página.");
  }
  const corpo = await resposta.json();
  if (!resposta.ok) throw new Error(corpo.erro);
  return corpo;
}

function texto(tag, conteudo) {
  const no = document.createElement(tag);
  no.textContent = conteudo;
  return no;
}

function elo(conteudo, endereco) {
  const no = texto("a", conteudo);
  no.href = endereco;
  no.target = "_blank";
  no.rel = "noreferrer";
  return no;
}

function avisar(...nos) {
  $("#avisos").replaceChildren(...nos.map((no) => (typeof no === "string" ? texto("p", no) : no)));
}

function duracao(segundos) {
  if (!segundos) return "";
  const [h, m, s] = [Math.floor(segundos / 3600), Math.floor(segundos / 60) % 60, Math.floor(segundos) % 60];
  const doisDigitos = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${doisDigitos(m)}:${doisDigitos(s)}` : `${m}:${doisDigitos(s)}`;
}

// ---------------------------------------------------------------- verificação

const fila = [];
let verificando = 0;
let primeiraAntiga = null; // as fichas novas entram antes desta, na ordem em que foram coladas

function andarFila() {
  while (verificando < VERIFICACOES_AO_MESMO_TEMPO && fila.length) {
    verificando++;
    verificar(fila.shift()).finally(() => {
      verificando--;
      andarFila();
    });
  }
}

function adicionar(id, titulo) {
  let ficha = fichas.get(id);
  if (ficha) {
    // Link colado de novo é lido de novo: o arquivo pode ter saído da pasta. Playlist colada de novo pula as baixadas.
    if (ficha.situacao === "lendo" || ficha.baixando || (titulo && baixada(ficha))) return;
  } else {
    const no = $("#modelo-ficha").content.firstElementChild.cloneNode(true);
    ficha = { id, no };
    no.dataset.id = id;
    const capa = $("img", no);
    capa.addEventListener("error", () => (capa.src = SEM_CAPA), { once: true });
    capa.src = `https://i.ytimg.com/vi/${id}/mqdefault.jpg`;
    const nome = $("h3 a", no);
    nome.textContent = titulo || `youtu.be/${id}`;
    nome.href = `https://www.youtube.com/watch?v=${id}`;
    fichas.set(id, ficha);
    $("#fichas").insertBefore(no, primeiraAntiga);
  }
  ler(ficha);
}

function ler(ficha) {
  Object.assign(ficha, { naPasta: {}, vencida: false });
  $(".conferido input", ficha.no).checked = false; // a leitura nova pode trazer outro alerta
  situar(ficha, "lendo", "");
  fila.push(ficha);
  andarFila();
}

/** Autorização registrada ou removida muda a resposta de todas as fichas que ela alcança. */
function reler(alcanca) {
  for (const ficha of [...fichas.values()].filter(alcanca)) {
    if (ficha.baixando || baixada(ficha)) ficha.vencida = true; // só é lida de novo se um download for recusado
    else if (ficha.situacao !== "lendo") ler(ficha);
  }
}

async function verificar(ficha) {
  try {
    mostrar(ficha, await pedir("POST", "/api/verificar", { id: ficha.id }));
  } catch (erro) {
    situar(ficha, "erro", erro.message);
  }
}

function situar(ficha, situacao, motivo) {
  const { no } = ficha;
  const pronta = baixada(ficha);
  ficha.situacao = situacao;
  no.dataset.situacao = pronta ? "liberado" : situacao;
  $(".veredito strong", no).textContent = pronta ? "Baixada." : NOMES[situacao];
  $(".veredito span", no).textContent = pronta
    ? [`${pronta.ja_existia ? "Já estava na pasta" : "Na pasta"}: ${pronta.arquivo}.`, ...pronta.avisos].join(" ")
    : motivo;
  $(".veredito .so-leitor", no).textContent = `${$("h3 a", no).textContent}: `;
  $("[data-acao=repetir]", no).hidden = situacao !== "erro";
  $("[data-acao=copiar-credito]", no).hidden = $("[data-acao=abrir-pasta]", no).hidden = !pronta;
  $("[data-acao=baixar]", no).hidden = Boolean(pronta) || !["liberado", "conferir"].includes(situacao);
  $("[data-acao=baixar]", no).disabled = situacao === "conferir" && !$(".conferido input", no).checked;
  $(".conferido", no).hidden = Boolean(pronta) || situacao !== "conferir";
  $(".autorizar", no).hidden = Boolean(pronta) || !["conferir", "bloqueado"].includes(situacao);
  $(".alternativas", no).hidden = Boolean(pronta) || situacao !== "bloqueado";
  no.style.setProperty("--feito", pronta ? DISCO_CHEIO : "0%");
  resumir();
}

function mostrar(ficha, dados) {
  const { no } = ficha;
  const { situacao, motivo, alertas, licenca } = dados.decisao;
  Object.assign(ficha, { canal: dados.canal, motivo, naPasta: dados.na_pasta });
  $("h3 a", no).textContent = dados.titulo;
  $(".canal", no).textContent = [dados.canal, duracao(dados.duracao)].filter(Boolean).join(" · ");
  $(".alertas", no).replaceChildren(...alertas.map((alerta) => texto("li", alerta)));
  $(".alertas", no).hidden = !alertas.length;

  const uso = $(".uso", no);
  uso.replaceChildren();
  uso.hidden = !licenca?.url; // sem endereço de licença, o motivo já diz tudo
  if (!uso.hidden) uso.append(elo(licenca.nome, licenca.url), ` ${licenca.uso}`);

  $(".alternativas", no).replaceChildren(
    ...dados.alternativas.flatMap(({ nome, fontes }) => {
      const lista = document.createElement("ul");
      lista.append(
        ...fontes.map((fonte) => {
          const item = document.createElement("li");
          item.append(elo(fonte.nome, fonte.url));
          return item;
        }),
      );
      return [texto("h4", nome), lista];
    }),
  );
  situar(ficha, situacao, motivo);
}

/** O arquivo que já está na pasta no formato escolhido. Outro formato é outro arquivo: o motor baixa os dois. */
function baixada(ficha) {
  return ficha.naPasta[$("input[name=formato]:checked").value];
}

function resumir() {
  const todas = [...fichas.values()];
  $("#legenda").hidden = todas.length > 0;
  $("#resultados").hidden = !todas.length;

  const contar = (situacao) => todas.filter((f) => !baixada(f) && f.situacao === situacao).length;
  const partes = [
    [contar("lendo"), "em leitura", "em leitura"],
    [contar("liberado"), "liberada", "liberadas"],
    [contar("conferir"), "para conferir", "para conferir"],
    [contar("bloqueado"), "bloqueada", "bloqueadas"],
    [contar("erro"), "com erro", "com erro"],
    [todas.filter(baixada).length, "baixada", "baixadas"],
  ];
  $("#resumo p").textContent = partes.filter(([n]) => n).map(([n, uma, varias]) => `${n} ${n === 1 ? uma : varias}`).join(", ");

  const prontas = liberadasNaoBaixadas();
  const botao = $("#baixar-todas");
  botao.hidden = prontas.length < 2;
  botao.textContent = `Baixar as ${prontas.length} liberadas`;
}

function liberadasNaoBaixadas() {
  return [...fichas.values()].filter((f) => f.situacao === "liberado" && !f.baixando && !baixada(f));
}

// ------------------------------------------------------------------- download

async function baixar(ficha) {
  if (ficha.baixando || baixada(ficha)) return;
  const { no } = ficha;
  const botao = $("[data-acao=baixar]", no);
  const conferido = $(".conferido input", no);
  ficha.baixando = true;
  botao.disabled = conferido.disabled = true;
  no.dataset.girando = "";
  resumir();
  try {
    const formato = $("input[name=formato]:checked").value;
    const { tarefa } = await pedir("POST", "/api/baixar", { id: ficha.id, formato, conferido: conferido.checked });
    const resultado = await acompanhar(tarefa, (etapa, percentual) => {
      botao.textContent = percentual === null ? `${etapa}…` : `${etapa} ${Math.round(percentual)}%`;
      const feito = ["Convertendo", "Finalizando"].includes(etapa) ? 1 : (percentual ?? 0) / 100;
      no.style.setProperty("--feito", `calc(${feito} * ${DISCO_CHEIO})`);
    });
    ficha.naPasta[formato] = resultado;
    situar(ficha, ficha.situacao, ficha.motivo);
  } catch (erro) {
    if (ficha.vencida) ler(ficha);
    else situar(ficha, ficha.situacao, `O download não terminou: ${erro.message}`);
    return;
  } finally {
    ficha.baixando = false;
    delete no.dataset.girando;
    botao.textContent = "Baixar";
    botao.disabled = conferido.disabled = false;
    resumir();
  }
  await carregarHistorico();
}

async function acompanhar(tarefa, progredir) {
  for (;;) {
    const estado = await pedir("GET", "/api/tarefa", { id: tarefa });
    if (estado.estado === "pronto") return estado.resultado;
    if (estado.estado === "erro") throw new Error(estado.erro);
    progredir(estado.etapa, estado.percentual);
    await new Promise((resolver) => setTimeout(resolver, 500));
  }
}

// ---------------------------------------------------- histórico e autorizações

async function carregarHistorico() {
  const { entradas } = await pedir("GET", "/api/historico");
  $("#historico").hidden = !entradas.length;
  $("#historico tbody").replaceChildren(
    ...entradas.map((entrada) => {
      const linha = document.createElement("tr");
      const [musica, licenca, data, credito] = Array.from({ length: 4 }, () => linha.insertCell());
      musica.append(elo(entrada.titulo, entrada.url), texto("small", entrada.canal));
      licenca.append(entrada.licenca_url ? elo(entrada.licenca, entrada.licenca_url) : entrada.licenca);
      data.textContent = new Date(entrada.baixado_em).toLocaleDateString("pt-BR");
      const copiar = texto("button", "Copiar crédito");
      copiar.type = "button";
      copiar.addEventListener("click", () => copiarTexto(copiar, entrada.credito));
      credito.append(copiar);
      return linha;
    }),
  );
}

async function carregarAutorizacoes() {
  const { autorizacoes } = await pedir("GET", "/api/autorizacoes");
  $("#autorizacoes").hidden = !autorizacoes.length;
  $("#autorizacoes ul").replaceChildren(
    ...autorizacoes.map(({ tipo, id, nome, comprovante }) => {
      const item = document.createElement("li");
      const remover = texto("button", "Remover");
      remover.type = "button";
      remover.addEventListener("click", comErroNaTela(async () => {
        await pedir("POST", "/api/desautorizar", { tipo, id });
        await carregarAutorizacoes();
        reler((f) => (tipo === "canal" ? f.canal === nome : f.id === id));
      }));
      item.append(texto("span", `${tipo === "canal" ? "Canal" : "Vídeo"} “${nome}”: ${comprovante}`), remover);
      return item;
    }),
  );
}

async function copiarTexto(botao, conteudo) {
  try {
    await navigator.clipboard.writeText(conteudo);
  } catch {
    avisar("O navegador não deixou copiar. Selecione o crédito abaixo e copie:", conteudo);
    $("#avisos").scrollIntoView({ block: "center" });
    return;
  }
  botao.textContent = "Copiado";
  setTimeout(() => (botao.textContent = "Copiar crédito"), 1500);
}

// --------------------------------------------------------------------- eventos

async function abrirPlaylist(id) {
  const recado = texto("p", "Lendo a playlist…");
  $("#avisos").append(recado);
  try {
    const { titulo, itens, total } = await pedir("POST", "/api/playlist", { id });
    recado.textContent = itens.length < total
      ? `Playlist “${titulo}”: o programa lê só as primeiras ${itens.length} de ${total}. Das outras, cole os links das músicas.`
      : `Playlist “${titulo}”: ${itens.length} ${itens.length === 1 ? "música" : "músicas"}.`;
    itens.forEach((item) => adicionar(item.id, item.titulo));
    // A primeira música da lista pode ser uma ficha antiga, lá embaixo: vale a que está mais no alto.
    const codigos = new Set(itens.map((item) => item.id));
    [...$("#fichas").children].find((no) => codigos.has(no.dataset.id)).scrollIntoView({ block: "nearest" });
  } catch (erro) {
    recado.textContent = `youtube.com/playlist?list=${id}: ${erro.message}`;
  }
  if (!recado.isConnected) $("#avisos").append(recado); // outra busca limpou os avisos durante a leitura
}

function comErroNaTela(funcao) {
  return async (...argumentos) => {
    try {
      await funcao(...argumentos);
    } catch (erro) {
      avisar(erro.message);
      $("#avisos").scrollIntoView({ block: "center" });
    }
  };
}

$("#busca").addEventListener("submit", comErroNaTela(async (evento) => {
  evento.preventDefault();
  avisar();
  primeiraAntiga = $("#fichas").firstElementChild;
  const { links, erros } = await pedir("POST", "/api/links", { texto: $("#texto").value });
  avisar(...erros);
  if (links.length) $("#texto").value = "";
  for (const link of links) {
    if (link.tipo === "playlist") {
      await abrirPlaylist(link.id);
      continue;
    }
    adicionar(link.id);
    if (link === links[0]) fichas.get(link.id).no.scrollIntoView({ block: "nearest" });
    if (link.lista && links.length === 1) {
      const botao = texto("button", "Verificar a playlist inteira");
      botao.type = "button";
      botao.addEventListener("click", () => {
        avisar();
        abrirPlaylist(link.lista);
      });
      $("#avisos").append(texto("p", "O link é de uma música dentro de uma playlist. Verifiquei só a música."), botao);
    }
  }
}));

$("#texto").addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey) {
    evento.preventDefault();
    $("#busca").requestSubmit();
  }
});

$("#fichas").addEventListener("change", ({ target }) => {
  if (target.closest(".conferido")) $("[data-acao=baixar]", target.closest("article")).disabled = !target.checked;
  if (target.name === "fundamento") {
    for (const campo of target.form.querySelectorAll("[data-so]")) {
      campo.hidden = $("input", campo).disabled = campo.dataset.so !== target.value;
    }
    // Domínio público é música por música: não dá para afirmar isso de um canal inteiro.
    const canal = $("[name=tipo] [value=canal]", target.form);
    canal.disabled = target.value === "dominio-publico";
    if (canal.disabled) target.form.tipo.value = "video";
  }
});

$("#fichas").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = evento.target;
  const ficha = fichas.get(formulario.closest("article").dataset.id);
  const botao = $("button", formulario);
  const recusa = $(".recusa", formulario);
  recusa.hidden = true;
  botao.disabled = true; // o programa lê o vídeo de novo antes de registrar, o que leva alguns segundos
  botao.textContent = "Registrando…";
  try {
    const dados = Object.fromEntries(new FormData(formulario));
    mostrar(ficha, await pedir("POST", "/api/autorizar", { id: ficha.id, ...dados }));
    await carregarAutorizacoes();
    if (dados.tipo === "canal") reler((f) => f !== ficha && f.canal === ficha.canal);
  } catch (erro) {
    recusa.textContent = erro.message;
    recusa.hidden = false;
  } finally {
    botao.disabled = false;
    botao.textContent = "Registrar autorização";
  }
});

document.addEventListener("click", comErroNaTela(async (evento) => {
  const botao = evento.target.closest("[data-acao]");
  if (!botao) return;
  const ficha = fichas.get(botao.closest("article")?.dataset.id);
  if (botao.dataset.acao === "baixar") await baixar(ficha);
  if (botao.dataset.acao === "repetir") adicionar(ficha.id);
  if (botao.dataset.acao === "copiar-credito") await copiarTexto(botao, baixada(ficha).credito);
  if (botao.dataset.acao === "abrir-pasta") await pedir("POST", "/api/abrir-pasta");
}));

addEventListener("beforeunload", (evento) => {
  if ([...fichas.values()].some((f) => f.baixando)) evento.preventDefault();
});

$("#baixar-todas").addEventListener("click", () => liberadasNaoBaixadas().forEach((ficha) => comErroNaTela(baixar)(ficha)));

const formatoSalvo = localStorage.getItem("formato");
for (const opcao of document.querySelectorAll("input[name=formato]")) {
  opcao.checked = formatoSalvo ? opcao.value === formatoSalvo : opcao.checked;
  opcao.addEventListener("change", () => {
    localStorage.setItem("formato", opcao.value);
    for (const f of fichas.values()) if (Object.keys(f.naPasta).length && !f.baixando) situar(f, f.situacao, f.motivo);
    resumir();
  });
}

comErroNaTela(async () => {
  const { pasta, problemas } = await pedir("GET", "/api/estado");
  $("#pasta").textContent = pasta;
  $("#avisos").append(...problemas.map((problema) => texto("p", problema)));
  await Promise.all([carregarHistorico(), carregarAutorizacoes()]);
})();
$("#texto").focus();
