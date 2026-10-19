/* ============================================================
   SALA — sincronização entre o projetor e os celulares.

   Conversa com o Firebase Realtime Database pela API REST
   (fetch + JSON). Não carrega SDK nem biblioteca externa:
   se o wifi da sala bloquear CDNs, isto continua funcionando.

   A leitura ao vivo usa streaming (o banco avisa na hora) e, se o
   streaming não passar na rede da sala, cai sozinha para consulta
   repetida (polling). Nos dois casos, se der problema na hora, o
   erro aparece na tela em vez de deixar todo mundo esperando.
   ============================================================ */
window.Sala = (function () {
  const base = () => String(window.CONFIG_DB || "").trim().replace(/\/+$/, "");
  const ligado = () => /^https?:\/\/.+\..+/.test(base()) || /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?/.test(base());
  const url = (caminho) => `${base()}/${caminho}.json`;

  async function pedir(caminho, metodo, dados) {
    if (!ligado()) throw new Error("MODO_LOCAL");
    const opc = { method: metodo, cache: "no-store" };
    if (dados !== undefined) {
      opc.headers = { "Content-Type": "application/json" };
      opc.body = JSON.stringify(dados);
    }
    const r = await fetch(url(caminho), opc);
    if (!r.ok) throw new Error(`HTTP ${r.status} — ${(await r.text()).slice(0, 180)}`);
    const txt = await r.text();
    return txt ? JSON.parse(txt) : null;
  }

  const ler = (c) => pedir(c, "GET");
  const gravar = (c, d) => pedir(c, "PUT", d);      // substitui
  const mesclar = (c, d) => pedir(c, "PATCH", d);   // altera só os campos enviados
  const apagar = (c) => pedir(c, "DELETE");
  /* Várias escritas numa requisição só, todas juntas ou nenhuma:
     { "pergunta": {...}, "info/estado": "pergunta", "revelado": null } */
  const tudoJunto = (c, d) => pedir(c, "PATCH", d);

  /* Acompanha `caminho` e chama onDados a cada mudança. Devolve um
     objeto com parar(), agora() e ritmo(ms).

     Primeiro tenta STREAMING (Server-Sent Events, que a Firebase oferece
     pela mesma URL REST): o banco avisa na hora que algo muda, então a
     questão chega a todos os celulares praticamente junto. Se o
     streaming falhar (proxy da escola, navegador velho), cai para a
     consulta repetida de antes, que é mais lenta mas aguenta tudo. */
  function observar(caminho, onDados, onErro, intervalo = 1500) {
    let vivo = true, anterior = null, timer = null, ocupado = false;
    let fonte = null, streaming = false, dados = null;

    const entrega = () => {
      const agora = JSON.stringify(dados === undefined ? null : dados);
      if (agora !== anterior) { anterior = agora; onDados(dados); }
    };

    /* ---- consulta repetida (plano B) ---- */
    const tick = async () => {
      if (!vivo || ocupado || streaming) return;
      ocupado = true;
      try {
        dados = await ler(caminho);
        entrega();
        if (onErro) onErro(null);
      } catch (e) {
        if (onErro) onErro(e);
      } finally {
        ocupado = false;
      }
    };
    const consultar = () => {
      if (!vivo || timer) return;
      streaming = false;
      tick();
      timer = setInterval(tick, intervalo);
    };

    /* ---- streaming ---- */
    const segs = (p) => String(p || "").split("/").filter(Boolean);
    const aplicar = (path, valor) => {
      const ks = segs(path);
      if (!ks.length) { dados = valor; return; }
      if (dados == null || typeof dados !== "object") dados = {};
      let o = dados;
      for (const k of ks.slice(0, -1)) {
        if (o[k] == null || typeof o[k] !== "object") o[k] = {};
        o = o[k];
      }
      const ult = ks[ks.length - 1];
      if (valor == null) delete o[ult]; else o[ult] = valor;
    };
    const abrirStream = () => {
      if (typeof EventSource === "undefined") return consultar();
      let recebeu = false;
      try { fonte = new EventSource(url(caminho)); }
      catch (e) { return consultar(); }
      const desistir = () => {
        if (fonte) { fonte.close(); fonte = null; }
        consultar();
      };
      fonte.addEventListener("put", (ev) => {
        try {
          const m = JSON.parse(ev.data);
          recebeu = true;
          aplicar(m.path, m.data);
          entrega();
          if (onErro) onErro(null);
        } catch (e) { /* evento estranho: ignora */ }
      });
      fonte.addEventListener("patch", (ev) => {
        try {
          const m = JSON.parse(ev.data);
          const base = segs(m.path).join("/");
          Object.keys(m.data || {}).forEach((k) => aplicar(base + "/" + k, m.data[k]));
          entrega();
        } catch (e) { /* idem */ }
      });
      fonte.addEventListener("cancel", desistir);
      fonte.addEventListener("auth_revoked", desistir);
      fonte.onerror = () => {
        if (!vivo) return;
        /* nunca chegou nada: o streaming não passa por aqui, usa consulta.
           Já tinha chegado: o navegador reconecta sozinho; avisa enquanto isso. */
        if (!recebeu) desistir();
        else if (onErro) onErro(new Error("stream caiu"));
      };
      /* sem a primeira carga em 4 s, também desiste */
      setTimeout(() => { if (vivo && !recebeu && fonte) desistir(); }, 4000);
      streaming = true;
    };

    abrirStream();
    return {
      parar() { vivo = false; clearInterval(timer); timer = null; if (fonte) { fonte.close(); fonte = null; } },
      agora: tick,
      ritmo(ms) { if (!timer) return; clearInterval(timer); timer = setInterval(tick, ms); }
    };
  }

  /* Código de sala de 4 letras. Sem vogais nem caracteres que se
     confundem lidos de longe (0/O, 1/I/L, 5/S), porque alguém vai
     ter que digitar isto olhando o projetor. */
  function novoCodigo() {
    const abc = "BCDFGHJKMNPQRTVWXYZ";
    let s = "";
    for (let i = 0; i < 4; i++) s += abc[Math.floor(Math.random() * abc.length)];
    return s;
  }

  function idJogador() {
    const k = "quadro:euId";
    let v = null;
    try { v = localStorage.getItem(k); } catch (e) { /* navegação privada */ }
    if (!v) {
      v = "j" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
      try { localStorage.setItem(k, v); } catch (e) { /* segue sem memória */ }
    }
    return v;
  }

  return { ligado, base, ler, gravar, mesclar, apagar, tudoJunto, observar, novoCodigo, idJogador };
})();
