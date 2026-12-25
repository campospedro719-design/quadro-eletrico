"""Lê o que a descrição do vídeo diz sobre o uso permitido e o dono da música.

Lê frase por frase, porque a mesma palavra muda de sentido conforme a frase: "para uso comercial, fale comigo"
restringe, e "uso comercial liberado. Fale comigo" não. Na dúvida, aponta e mostra o trecho: quem decide é a pessoa.

As expressões procuram no texto já simplificado, em português, inglês e espanhol. Foram ajustadas com descrições
de vídeos de música que estão no YouTube com a marcação Creative Commons.
"""

from __future__ import annotations

import re
import unicodedata

_TIPOGRAFIA = str.maketrans({**dict.fromkeys("‐‑‒–—―−", "-"), **dict.fromkeys("‘’`´′", "'"), **dict.fromkeys("\u00ad\u200b\u200c\u200d\u2060\ufe0f\ufeff")})

# A frase acaba na pontuação, no marcador de lista ou na linha nova. Segue na linha de baixo se ela começa em
# minúscula ou se a de cima acaba em vírgula ou dois-pontos.
_FIM_DA_FRASE = re.compile(r"[.!;][)\"'”]*(?=\s)|[|•●►]|(?<![:,\s])[^\S\n]*\n(?![^\S\n]*[a-zà-ÿ])")

TAMANHO_DO_TRECHO = 150


def simplificar(texto: str) -> str:
    """Minúsculas, sem acento, sem caractere invisível, com hífen, apóstrofo e letras comuns no lugar das enfeitadas."""
    decomposto = unicodedata.normalize("NFKD", texto.translate(_TIPOGRAFIA)).lower()
    return "".join(letra for letra in decomposto if not unicodedata.combining(letra))


def frases(texto: str) -> list[str]:
    return [" ".join(frase.split()) for frase in _FIM_DA_FRASE.split(texto)]


def ressalva(descricao: str) -> str:
    """O trecho da primeira frase que restringe o uso mais que a CC BY, ou vazio."""
    lidas = [(frase, _DISPENSA.sub(_apagar, simplificar(frase))) for frase in frases(descricao)]
    # "Não use programas para baixar" fala direto deste programa: vem antes das outras.
    for procurar in (_CONTRA_PROGRAMAS.search, _restricao):
        for frase, simples in lidas:
            if achado := procurar(simples):
                return _trecho(frase, achado)
    return ""


def _restricao(simples: str) -> re.Match[str] | None:
    if "fair use" in simples:  # fala de outra coisa, e já tem aviso próprio
        return None
    if (achado := _RESTRITA.search(simples)) or not _COMERCIAL.search(simples):
        return achado
    return _CONDICAO.search(simples) or (None if _CREDITO.search(simples) else _SO.search(simples))


def sinais_de_outro_dono(descricao: str) -> list[str]:
    """Avisos de que a música pode ser de outra pessoa, cada um com o trecho que o motivou."""
    lidas = [(frase, simplificar(frase)) for frase in frases(descricao)]
    avisos = []
    for padrao, aviso in _SINAIS:
        achados = ((frase, padrao.search(simples)) for frase, simples in lidas if not so_fala_da_imagem(simples))
        if primeiro := next(((frase, achado) for frase, achado in achados if achado), None):
            avisos.append(f"{aviso}: “{_trecho(*primeiro)}”.")
    return avisos


def so_fala_da_imagem(frase: str) -> bool:
    """A frase é sobre a foto da capa, e não sobre a música."""
    simples = simplificar(frase)
    return bool(_IMAGEM.search(simples)) and not _MUSICA.search(simples)


def _trecho(frase: str, achado: re.Match[str]) -> str:
    """O pedaço da frase em volta do achado. A posição é aproximada: simplificar pode mudar o tamanho do texto."""
    inicio = max(0, min(max(achado.start() - 50, achado.end() - 120), len(frase) - TAMANHO_DO_TRECHO))
    trecho = frase[inicio : inicio + TAMANHO_DO_TRECHO]
    if inicio:
        trecho = "…" + trecho.partition(" ")[2]
    if inicio + TAMANHO_DO_TRECHO < len(frase):
        trecho = trecho.rpartition(" ")[0] + "…"
    return trecho.strip(" -*:,.")


def _formas(*formas: str) -> re.Pattern[str]:
    return re.compile("|".join(formas))


# ---------------------------------------------------------------- restrição de uso

_PESSOAL = r"(?:personal|private|educational|non[ -]?commercial|non[ -]?profit|pessoa(?:l|is)|personales|n(?:ao|o)[ -]comercia(?:l|is|les))"
_COMERCIO = r"(?:commercial|profit|professional|business|comercia(?:l|is|les)|profissiona(?:l|is))"
_E_OU = r"(?:,? (?:and|or|&|e|ou|y|o|as well as|but also|mas tambem)|/)"
_LICENCA = r"(?:permission|licen(?:[cs]es?|cas?|cias?)|authori[sz]ation|consent\w*|permissao|autorizacao|permiso|autorizacion)\b"

# O que libera, com palavras que sozinhas restringem. Some da frase antes da procura: "não precisa de autorização"
# não pode ser lido como "precisa de autorização".
_DISPENSA = _formas(
    # "uso pessoal e comercial": some o "pessoal e". Na ordem inversa, some o "e não comercial"
    rf"\b{_PESSOAL}(?: (?:use|purposes?|projects?|uso|fins|projetos))?(?:, \w+)*{_E_OU}(?= ?(?:\w+ ){{0,2}}{_COMERCIO}\b)",
    rf"(?P<fica>\b(?:commercial(?:ly)?|comercia(?:l|is|les|lmente))(?: (?:use|purposes?|projects?))?){_E_OU} (?:\w+ ){{0,2}}{_PESSOAL}\w*",
    rf"\b(?:not (?:only|just)|nao (?:e )?(?:so|somente|apenas)|no (?:es )?solo)\b(?:(?: \w+){{0,3}}? {_PESSOAL}\b)?",
    r"\b(?:or not|ou nao|o no)\b",
    # não precisa de permissão, de licença nem de contato
    rf"\bno (?:\w+ ){{0,2}}{_LICENCA} (?:is |are )?(?:needed|required|necessary)",
    r"\b(?:no need|not? required|(?:do not|don't|does not|doesn't|without) (?:need|have to|having to|require|needing))(?: to)?(?: \w+){0,4}?"
    rf" (?:{_LICENCA}|(?:contact|ask|pay|buy|purchase)\b)(?:(?: for)?(?: \w+){{0,2}} {_LICENCA})?",
    r"\b(?:nao (?:e |ha |se )?(?:precis|necess|exig|obrigat|requer)|sem (?:precis|necess)|no (?:es |se )?(?:necesit|neces|requier|hace falta)|sin neces|dispensa)\w*"
    rf"(?: \w+){{0,5}}? (?:{_LICENCA}|(?:contat[ao]r?|contacto|pedir|comprar|pagar)\b)(?: {_LICENCA})?",
    rf"\b(?:(?:you|anyone|everyone) (?:can|may)|free to)\b(?:(?!\b(?:not|cannot|never|only)\b|n't).){{0,200}}?\bwithout (?:\w+ ){{0,3}}{_LICENCA}",
    rf"(?<!nao )(?<!nao se )(?<!ninguem )\bpode(?:m|is)?\b(?:(?!\b(?:nao|nunca|somente|apenas)\b).){{0,200}}?\bsem (?:\w+ ){{0,3}}{_LICENCA}",
    rf"(?<!no )(?<!no se )(?<!nadie )\bpued\w+\b(?:(?!\b(?:no|nunca|solo)\b).){{0,200}}?\bsin (?:\w+ ){{0,3}}{_LICENCA}",
    rf"\b(?:with or without|com ou sem|con o sin)(?: \w+){{0,2}} {_LICENCA}",
    r"\b(?:do|will) (?:i|we) need[^?]*\?|\bprecis(?:o|amos)\b[^?]*\?",
    # licença à parte só para quem quer uma, ou para quem não vai dar o crédito
    r"\bif you (?:\w+ )?need\b|\bif you (?:can't|cannot|can not|don't want to|do not want to|don't|do not) (?:mention|credit|attribut|give)\w*[^.]*?\blicen[cs]e",
    r"\b(?:do not|don't|never|nao|no) (?:[\w/]+ ){1,6}(?:without|sem|sin) (?:\w+ ){0,2}(?:credit|attribution|atribu)\w*",
    # negações que não falam do uso
    r"\b(?:do not|don't|nao|no) (?:forget|hesitate|deixe|esquec\w+|se esquec\w+|olvid\w+)",
    r"\bnon[ -]copyright\w*|\bno (?:royalty )?(?:fees?\b|restriction\w*)|\bwithout (?:any )?(?:restriction|copyright)\w*",
    r"\b(?:sem|sin) (?:direitos|derechos|copyright|restric|royalt)\w*(?: autorais| de autor)?",
    r"\bfree for[ -]profit\b",
)

_NAO_PODE = r"(?:\bnot\b|n't\b|\bnao\b|\bno (?:es|esta|se|puede)|\b(?:proibid|prohibid)\w*)"
_LOJA = r"\b(?:spotify|apple music|deezer|itunes|streaming|distribuidoras?|distributors?|plataformas digitais|(?:plataformas|tiendas) digitales)\b"

_CONTRA_PROGRAMAS = re.compile(
    rf"^(?=.*{_NAO_PODE})(?=.*\b(?:download|baixar|descargar)).*?\b(?:third[ -]party|terceiros|terceros|downloaders?|converters?|conversor\w*)\b"
)

# Restringe sem depender do resto da frase.
_RESTRITA = _formas(
    # licença mais fechada que a CC BY, sem o número da versão
    r"\b(?:cc|creative commons)[ :_-]{0,2}by[ /_-]{0,3}(?:nc|nd|sa)(?![a-z])|\bby-(?:nc|nd|sa)\b|creativecommons\.org/licenses/(?!by(?![\w+-]))[a-z]",
    r"\b(?:creative commons|attribution|atribuicao|atribucion|reconocimiento)[ ,+-]+(?:uso )?"
    r"(?:nc\b|nd\b|sa\b|non?[ -]?commercial|n(?:ao|o)[ -]?comercial|no[ -]?deriv|s(?:em|in)[ -]?(?:deriva|obra)|share[ -]?alike|compart)",
    r"\bno derivatives?\b(?! of)",
    # só uso pessoal ou sem lucro
    r"\bnon[ -]?(?:commercial|profit)|\bn(?:ao|o)[ -](?:comercia(?:l|is|les)\b|lucrativ)",
    r"\b(?:personal|private) (?:use|purposes?)\b|\b(?:for|in) (?:\w+ ){0,2}(?:personal|private) (?:\w+ )?projects?\b",
    r"\b(?:uso|fins|fines)(?: \w+)? (?:pessoa(?:l|is)|persona(?:l|les)|particular(?:es)?)\b|\bprojetos pessoais\b",
    # não é de graça: tem de comprar licença
    r"\b(?:no (?:es|son)|nao (?:e|sao)|not|isn't|aren't) (?:de uso )?(?:free\b|libres?\b|livres?\b|gratis\b|gratuit)",
    r"\b(?:must|need|needs|have|has|required|debes?|hay que|tienes? que|necesitas?|precisa|tem que|deve|deverao?|necessari[oa]) (?:to )?"
    r"(?:\w+ ){0,3}(?:buy|purchase|obtain|compr\w*|adquir\w*) (?:\w+ ){0,3}(?:licen|lease)",
    r"\b(?:need|needs|requires?|necesitas?|necesitaras?|precisa|exige|requer|requiere|adquir\w+|compr(?:e|ar)|compra de) (?:\w+ ){0,2}licen",
    r"\blicen[cs]e (?:\w+ )?(?:is |are )?(?:required|needed)",
    # tem de pedir
    rf"\b(?:without|sem|sin) (?:\w+ ){{0,3}}{_LICENCA}|\b(?:need|ask|asking|request|get|obtain)(?: for)? (?:\w+ ){{0,2}}permission",
    r"(?:\bnot|n't) have (?:\w+ )?permission|\bun-?authori[sz]ed\b|\bnao autorizad",
    # não pode copiar nem editar
    r"\b(?:do not|don't|must not|may not|not (?:allowed|permitted) to|(?<!se )nao (?:pode|e permitido)|(?<!si )no (?:puedes?|(?:se |esta )permit\w+)) (?:\w+ )?"
    r"(?:copy(?! ?right)|download|edit|remix|modify|alter|copiar|baixar|editar|remixar|modificar|alterar|descargar)\b(?!.{0,25}\bcredit)",
    r"\bno (?:remix(?:es|ing)?|edit(?:s|ing)?|modifications?|copying) (?:\w+ )?(?:allowed|permitted)",
    r"\b(?:proibid|prohibid|vedad)\w* (?:\w+ ){0,2}(?:reprodu|copia|edic|modific|alterac)\w+|\b(?:reproducao|reproduccion|copia|edicao) (?:\w+ ){0,3}(?:proibid|prohibid|vedad)",
    # não serve para empresa
    r"\b(?:if|unless|se|si)\b[^,]{0,30}\b(?:a|an|uma|una) (?:brand|company|business|marca|empresa)\b",
    # só vale em alguns lugares
    r"\b(?:only|solely|somente|apenas|solo|so (?=n[ao]\b|em\b|para\b|pode)) ?(?:\w+ ){0,4}(?:youtube|soundcloud|instagram|tiktok|twitch)\b",
    rf"^(?!.*\b(?:standalone|re-?upload|content id)\b)(?=.*{_NAO_PODE})"
    rf"(?=.*\b(?:allow|permit|pode|pued|can\b|upload|post|sub[ia]|publi|lanc|releas|distribu(?!id)|regist|us[aeo]|available for|dispon\w+ para)).*?{_LOJA}",
)

# Uso comercial só restringe junto de uma condição: "uso comercial liberado" não é ressalva.
_COMERCIAL = _formas(
    r"\bcommercial(?:ly|[ -](?:use|usage|purpose|project|licen|right|content|product|video|venture|work|gain|release|basis|application|distribut|resale)\w*)",
    r"\b(?:usos?|utilizacao|fins?|fines|finalidades?|projetos?|proyectos?|videos?|trilhas?|producoes|conteudos?)(?: [\w,/]+){0,3}? comercia(?:l|is|les)\b",
    r"\bcomercia(?:lmente|liz\w+)|\bmoneti[zs]\w*|\b(?:non-?)?profits?\b|\b(?:com|con|sem|sin|ter|obter|gerar|gere|fins|fines|de) lucr\w+|\blucrar\b",
)
_CONDICAO = _formas(
    r"\b(?:not|non|cannot|never|unless|except|nao|nem|exceto|salvo)\b|n't\b",
    r"\bno (?=(?:commercial|moneti[zs]|profit|comercia|se |es |esta |apt|usar|utiliz|pued|permit|autoriz|para )\w*)",  # em português, "no" é "em o"
    rf"\b(?:without|sem|sin) (?:\w+ ){{0,3}}(?:{_LICENCA}|approval|fins|fines|moneti[zs]|lucr)",
    r"\b(?:prohibit|forbid|restrict|illegal|proibi|prohib|vedad)\w*",
    r"\b(?:permission|consent|approval|authori[sz]ation|permissao|autorizac|autorizar|permiso|negoci|mediante)\w*",
    r"\w@\w|\b(?:contact|contat|e-?mail|message|inquir|enquir|solicit|consult|escrib|hablar)\w*|\b(?:dm|reach out|get in touch|write (?:me|us|to)|fale|chame|chama|escreva)\b",
    r"\b(?:purchas(?:e|es|ing)|be purchased|adquir\w+|compr(?:a|e|ar|ando)|buy|paid|pay|lease|fees?|pag[aou]\w*)\b",
    r"\b(?:need|requires?|required|get|obtain|with|have to|must|precis\w*|exig\w*|requer\w*|com|con|obter|necessari[oa])"
    r" (?:(?!cc|creative|attrib|atrib)\w+ ){0,3}licen\w+\b(?! (?:cc|creative|atrib|attrib|by))",
    r"\blicen\w+ (?:\w+ ){0,2}(?:required|needed|necessary|available|necessaria|obrigatoria)",
)
# "Só" e "must" deixam de ser condição quando o que se pede é o crédito.
_SO = _formas(
    r"\b(?:only|solely|exclusively|must|exclusivamente|exclusiv[oa]s? (?:para|a[os]?)|somente|apenas|unicamente|solamente)\b",
    r"\b(?:so|solo) (?=(?:para|com|con|em|en|uso|se|pode|puede|quem)\b)",
)
_CREDITO = re.compile(r"\b(?:credit|attribut|mention|includ|atribu|mencion|inclu|cita)\w*")


def _apagar(achado: re.Match[str]) -> str:
    """Troca por uma palavra vazia do mesmo tamanho, sem grudar na seguinte, e deixa o que o padrão mandou ficar."""
    fica = achado["fica"] or ""
    seguinte = achado.string[achado.end() : achado.end() + 1]
    return fica + "_" * (len(achado.group()) - len(fica) - 1) + ("_" if seguinte in ("", " ") else " ")


# ------------------------------------------------- sinais de que a música é de outra pessoa

_DONO = r"(?:owners?|artists?|authors?|creators?|composers?|labels?|holders?|publishers?)"
_DONO_PT = r"(?:autor|artista|don[oa]|proprietari|compositor|titular|gravadora|detentor|duen[oa]|propietari|creador)\w*"

_NAO_E_DONO = _formas(
    r"\bno (?:\w+ ){0,3}?infring\w+|\bno copyright intended|\bcopyright disclaimer under\b",
    # "você não é dono" é aviso para quem usa, e não declaração de quem publicou
    r"(?<!you )\b(?:do not|don't|dont|does not|doesn't) own (?:\w+ ){0,3}(?:rights?|copyrights?|music|songs?|audio|tracks?|beats?|content|anything|videos?|recordings?)\b",
    r"\b(?:do not|don't|dont) own (?:any of )?(?:this|it|them|these)\b(?! \w)|\bown nothing\b",
    r"(?<!you )\b(?:do not|don't) have (?:the |any )*(?:rights?|copyrights?|ownership)\b",
    r"\b(?:i|we) (?:do not|don't) claim (?:the |any )*(?:rights?|copyrights?|ownership)|\bclaim no (?:rights?|ownership)",
    r"\b(?:i am|i'm|we are|we're) not the (?:\w+ )?(?:owner|author|creator|composer)",
    r"\b(?:is not|are not|isn't|aren't) mine\b|(?:not|n't) belongs? to (?:me|us)\b|\bnone of (?:this|these|it) (?:is mine|belongs? to me)",
    r"\bnot my (?:own )?(?:music|song|beat|work|track|content)\b",
    r"\brights? (?:\w+ ){0,5}?(?:belongs?|go|goes|reserved) to\b|\ball rights to\b",
    rf"\bbelongs? to (?:its|their|the|his|her) (?:(?:\w+ )?{_DONO}\b|respective|rightful|original)",
    r"\b(?:music|songs?|tracks?|copyright|audio|beat) (?:\w+ ){0,3}?belongs? to\b(?! (?:the public|me|us|everyone))",
    # "dê o crédito ao artista" é pedido de quem fez a música
    rf"\b(?:credits?|copyrights?) go(?:es)? to\b|\btake no credit\b|\ball credits? to the (?:\w+ )?{_DONO}\b",
    r"(?<!give )(?<!giving )\bcredits?(?: to|:) (?:the )?(?:original|respective|rightful|owners?)\b",
    rf"\bnao (?:possu\w*|tenho|temos|dete\w+) (?:os |nenhum |qualquer )?direito|\bnao (?:sou|somos) (?:[oa]s? )?{_DONO_PT}",
    r"\bnao (?:me|nos) pertence|\bnao e (?:de )?minha autoria",
    r"\b(?:musicas?|cancao|cancoes|audios?|beats?|trilhas?) nao (?:e|sao) (?:minhas?|de minha autoria)\b(?! (?:preferid|favorit|primeir|melhor))",
    r"\bdireitos (?:\w+ ){0,3}(?:pertencem|reservados a[os]? |aos (?:seus|respectiv|autor|artista))",
    rf"\bdireitos (?:autorais )?(?:sao |vao )?(?:a|ao|aos|do|dos|da|para) (?:o |os |seus? )?(?:respectiv\w+ )?{_DONO_PT}",
    r"\btodos os creditos (?:ao?s?|para|vao)\b|\bcreditos:? (?:para |ao?s? )(?:os? |seus? )?(?:respectiv|don[oa]|artista original|autor original)",
    r"\bsem (?:\w+ )?intencao de (?:infring|viol)|\b(?:nenhuma|nao ha|no hay|sin) (?:\w+ ){0,2}?(?:intencao|violacao|infracao|intencion|infraccion)\b",
    rf"\bno soy (?:el |la )?{_DONO_PT}|\bno (?:poseo|tengo) (?:los |ningun )?derecho|\bno me pertenece",
    r"\bderechos (?:\w+ ){0,3}pertenecen|\b(?:creditos|derechos) (?:\w+ ){0,3}(?:a sus respectiv|a quien corresponda)",
)
# "Se a música é sua e quer que eu tire, escreva." Reivindicação e vinheta também se tiram, mas são de quem fez a música.
_TIRA_DO_AR = re.compile(
    r"^(?=.*\b(?:remov|delet|tak(?:e|en) (?:\w+ )?down|retir|exclu(?:i|o\b)|apag)\w*)"
    r"(?=.*\b(?:contact|contat|e-?mail|let (?:me|us) know|get in touch|reach out|mensagem|message|avis))"
    r"(?!.*\b(?:claims?|strikes?|reivindic\w+|tags?|vinhetas?|voz|vocals?)\b)"
)
_SINAIS = (
    (_formas("provided to youtube by|auto-generated by youtube"), "A descrição foi gerada por uma distribuidora, sinal de lançamento comercial"),
    (
        _formas(
            r"\ball (?:\w+ ){0,3}?rights (?:\w+ ){0,3}?reserved\b",
            r"(?<!alguns )\bdireitos (?:autorais |sao )*reservados\b|(?<!algunos )\bderechos (?:de autor |son )*reservados\b",
        ),
        "A descrição diz “todos os direitos reservados”, o contrário de licença livre",
    ),
    (_NAO_E_DONO, "Quem publicou declara não ser dono da música"),
    (_TIRA_DO_AR, "A descrição oferece tirar a música do ar a pedido do dono, sinal de que não é de quem publicou"),
    (_formas(r"\bfair[ -]use\b|\buso justo\b"), "A descrição alega “fair use”, argumento de quem usa obra de outra pessoa"),
)

_IMAGEM = re.compile(r"\b(?:fotos?|photos?|image[mn]?s?|imagens|imagen(?:es)?|pictures?|capa|artwork|art|arte|desenho|drawing|ilustrac\w+|illustration|thumbnail|wallpaper)\b")
_MUSICA = re.compile(r"\b(?:musicas?|music|songs?|tracks?|audios?|sounds?|trilhas?|faixas?|cancao|cancion|beats?|instrumental|videos?)\b")
