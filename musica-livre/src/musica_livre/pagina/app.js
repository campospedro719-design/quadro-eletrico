"use strict";

// Título, canal e descrição vêm do YouTube: entram na página só como texto (textContent).

const CODIGO = document.querySelector("meta[name=codigo]").content;
const VERIFICACOES_AO_MESMO_TEMPO = 2;
const SEM_CAPA = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==";
const NOMES = {
  lendo: "Lendo a licença…",
  liberado: "Liberada.",
  conferir: "Confira antes.",
  bloqueado: "Bloqueada.",
  erro: "Não deu certo.",
};

const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
const fichas = new Map(); // id do vídeo -> { id, no, situacao, dados, baixando, baixada }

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
    ficha.no.scrollIntoView({ block: "nearest" });
    if (ficha.situacao !== "erro") return;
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
    $("#fichas").append(no);
  }
  situar(ficha, "lendo", "");
  fila.push(ficha);
  andarFila();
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
  ficha.situacao = situacao;
  no.dataset.situacao = situacao;
  $(".veredito strong", no).textContent = NOMES[situacao];
  $(".veredito span", no).textContent = motivo;
  $("[data-acao=repetir]", no).hidden = situacao !== "erro";
  $("[data-acao=baixar]", no).hidden = !["liberado", "conferir"].includes(situacao) || Boolean(ficha.baixada);
  $("[data-acao=baixar]", no).disabled = situacao === "conferir" && !$(".conferido input", no).checked;
  $(".conferido", no).hidden = situacao !== "conferir" || Boolean(ficha.baixada);
  $(".autorizar", no).hidden = !["conferir", "bloqueado"].includes(situacao) || Boolean(ficha.baixada);
  $(".alternativas", no).hidden = situacao !== "bloqueado";
  resumir();
}

function mostrar(ficha, dados) {
  const { no } = ficha;
  const { situacao, motivo, alertas, licenca } = dados.decisao;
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

function resumir() {
  const todas = [...fichas.values()];
  $("#legenda").hidden = todas.length > 0;
  $("#resultados").hidden = !todas.length;

  const contar = (situacao) => todas.filter((f) => f.situacao === situacao).length;
  const partes = [
    [contar("lendo"), "em leitura", "em leitura"],
    [contar("liberado"), "liberada", "liberadas"],
    [contar("conferir"), "para conferir", "para conferir"],
    [contar("bloqueado"), "bloqueada", "bloqueadas"],
    [contar("erro"), "com erro", "com erro"],
  ];
  $("#resumo p").textContent = partes.filter(([n]) => n).map(([n, uma, varias]) => `${n} ${n === 1 ? uma : varias}`).join(", ");

  const prontas = liberadasNaoBaixadas();
  const botao = $("#baixar-todas");
  botao.hidden = prontas.length < 2;
  botao.textContent = `Baixar as ${prontas.length} liberadas`;
}

function liberadasNaoBaixadas() {
  return [...fichas.values()].filter((f) => f.situacao === "liberado" && !f.baixando && !f.baixada);
}

// ------------------------------------------------------------------- download

async function baixar(ficha) {
  if (ficha.baixando || ficha.baixada) return;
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
      no.style.setProperty("--feito", `${(percentual ?? 100) / 2}%`); // só a metade direita do disco aparece
    });
    ficha.baixada = resultado;
    situar(ficha, ficha.situacao, [`${resultado.ja_existia ? "Já estava na pasta" : "Baixada"}: ${resultado.arquivo}`, ...resultado.avisos].join(" "));
    $("[data-acao=copiar-credito]", no).hidden = false;
    $("[data-acao=abrir-pasta]", no).hidden = false;
    await carregarHistorico();
  } catch (erro) {
    $(".veredito span", no).textContent = `O download não terminou: ${erro.message}`;
  } finally {
    ficha.baixando = false;
    delete no.dataset.girando;
    if (!ficha.baixada) no.style.removeProperty("--feito");
    botao.textContent = "Baixar";
    botao.disabled = conferido.disabled = false;
    resumir();
  }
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
  avisar("Lendo a playlist…");
  const { titulo, itens, total } = await pedir("POST", "/api/playlist", { id });
  avisar(
    itens.length < total
      ? `Playlist “${titulo}”: verificando as primeiras ${itens.length} de ${total}.`
      : `Playlist “${titulo}”: verificando ${itens.length} ${itens.length === 1 ? "música" : "músicas"}, uma licença por vez.`,
  );
  itens.forEach((item) => adicionar(item.id, item.titulo));
}

function comErroNaTela(funcao) {
  return async (...argumentos) => {
    try {
      await funcao(...argumentos);
    } catch (erro) {
      avisar(erro.message);
    }
  };
}

$("#busca").addEventListener("submit", comErroNaTela(async (evento) => {
  evento.preventDefault();
  avisar();
  const { links, erros } = await pedir("POST", "/api/links", { texto: $("#texto").value });
  avisar(...erros);
  if (links.length) $("#texto").value = "";
  for (const link of links) {
    if (link.tipo === "playlist") {
      await abrirPlaylist(link.id);
      continue;
    }
    adicionar(link.id);
    if (link.lista && links.length === 1) {
      const botao = texto("button", "Verificar a playlist inteira");
      botao.type = "button";
      botao.addEventListener("click", comErroNaTela(() => abrirPlaylist(link.lista)));
      avisar("O link é de uma música dentro de uma playlist. Verifiquei só a música.", botao);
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
    mostrar(ficha, await pedir("POST", "/api/autorizar", { id: ficha.id, ...Object.fromEntries(new FormData(formulario)) }));
    await carregarAutorizacoes();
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
  if (botao.dataset.acao === "copiar-credito") await copiarTexto(botao, ficha.baixada.credito);
  if (botao.dataset.acao === "abrir-pasta") await pedir("POST", "/api/abrir-pasta");
}));

$("#baixar-todas").addEventListener("click", () => liberadasNaoBaixadas().forEach(baixar));

const formatoSalvo = localStorage.getItem("formato");
for (const opcao of document.querySelectorAll("input[name=formato]")) {
  opcao.checked = formatoSalvo ? opcao.value === formatoSalvo : opcao.checked;
  opcao.addEventListener("change", () => localStorage.setItem("formato", opcao.value));
}

comErroNaTela(async () => {
  const { pasta, problemas } = await pedir("GET", "/api/estado");
  $("#pasta").textContent = pasta;
  avisar(...problemas);
  await Promise.all([carregarHistorico(), carregarAutorizacoes()]);
})();
$("#texto").focus();
