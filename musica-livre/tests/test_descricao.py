"""A leitura da descrição, frase por frase. Boa parte das frases vem de vídeos de verdade marcados como Creative Commons, sem os nomes."""

import time

import pytest

from musica_livre.descricao import TAMANHO_DO_TRECHO, frases, ressalva, sinais_de_outro_dono

RESTRINGEM = """
License: CC BY-NC
License: BY-NC
CC BY NC SA
No derivatives
Reconocimiento-NoComercial-SinObraDerivada
Creative Commons NonCommercial
Free to use for personal use
Free to use in your personal projects
Você pode usar em projetos pessoais
Free for noncommercial projects
"Free for non-profit use only"
Free for non profit / demo use
Uso libre para fines no lucrativos, no monetizar ni registrar en plataformas digitales
Este beat está disponible solo para que lo utilicen sin fines de lucro
Uso permitido sem fins lucrativos
Beat de uso livre para fins NÃO lucrativos
Uso exclusivamente pessoal
Para gravar no beat, só uso pessoal
Livre para uso pessoal, comercial somente com licença
Livre para uso pessoal, uso comercial proibido
Livre para uso pessoal e não comercial
Free for personal use/commercial use: contact me
Free for personal use, commercial license available
Commercial use is not allowed
Can't be used commercially
Do not use for commercial purposes
Commercial use requires a license
Contact me for commercial use
For commercial use, do not hesitate to contact me
For commercial use: fulano@exemplo.net
For commercial use, DM me
Commercial use: by permission
Commercial use: buy the full version
Commercial use with a license from my store
Commercial licenses available at my store
If you profit from it, message me
Uso comercial somente com autorização
Não autorizo uso comercial
Não pode ser usada comercialmente
Contate-me para uso comercial
Para uso comercial, não deixe de entrar em contato
Para uso comercial, não use sem autorização
Prohibido el uso comercial
Para uso comercial, contáctame
Uso comercial mediante autorização
Se for lucrar com a música, fale comigo
Monetização só para membros do canal
Uso não autorizado será denunciado
Unauthorized use will be reported
Ask me for permission before using it
License required for films and games
Proibida a monetização
No está permitido monetizar con las pistas de este canal
To use our music in commercial projects, you must be subscribed
This track is not free
Este beat no es de uso libre
No es gratis: para subir a plataformas digitales debes comprar tu licencia
Los beats NO son de uso libre, para usarlos necesitas una licencia
You must first purchase a license from the link above
After 1000 plays you must purchase a lease
Para lançar a sua música é necessário comprar uma licença
Entre em contato para adquirir a licença
You don't have the permission to distribute any creation that uses this track
Você NÃO pode usar a música em outro trabalho sem o consentimento do artista
Você está livre para usar esta faixa se não for uma marca
If you are a company, talk to me first
Uso livre permitido somente no YouTube e no SoundCloud
Só pode usar no YouTube
Não é permitido lançar em plataformas de streaming (Spotify, Deezer)
The free version is NOT AVAILABLE for streaming services
Do not remix or edit
No remixes allowed
Proibida a reprodução total ou parcial
Reprodução proibida
Do not download this video
You can NOT use third-party software to download the track, always use our download links
Você NÃO pode usar software de terceiros para baixar a faixa, use sempre os nossos links
"""

# Espaço que não quebra, linha quebrada à mão, caractere invisível, sinal de menos, letra de enfeite.
RESTRINGEM_COM_TIPOGRAFIA = [
    "For commercial\u00a0use, please contact me",
    "For commercial use,\nplease contact me",
    "For commercial use:\nfulano@exemplo.net",
    "Só para uso\npessoal",
    "No  commercial  use",
    "CC BY\u200b-NC",
    "CC BY−NC",
    "ＮＯ ＣＯＭＭＥＲＣＩＡＬ ＵＳＥ",
    "𝗙𝗼𝗿 𝗻𝗼𝗻-𝗰𝗼𝗺𝗺𝗲𝗿𝗰𝗶𝗮𝗹 𝘂𝘀𝗲",
]

LIBERAM = """
Free for personal and commercial use.
Free for personal, educational and commercial use
Free for commercial and personal use
Free for you to use in your projects, commercially and non-commercially
Not only for personal use but also for commercial use
Livre para uso pessoal, educacional e comercial
Gratuita para uso pessoal e comercial
Uso comercial e não comercial liberado, com atribuição.
Gratuito para uso pessoal ou profissional
Free for profit
Free for profit beat, contact: fulano@exemplo.net
Use this for your song, distribute it wherever you like for profit and make sure to credit me
Free for commercial use, no need to ask permission.
You can use this for commercial purposes without permission
You may download it, stream it, use it in monetized videos, alter it, remix it or sample it without asking for my permission
You do not have to ask for my permission - you already have it
Commercial use does not require a license
For commercial use you don't need a license
Para uso comercial não precisa de autorização
No necesitas pedir permiso para usar esta pista, se puede monetizar, solo hay que dar los créditos
Este beat es de uso libre, no hace falta comprar ninguna licencia para uso lucrativo
Com ou sem licença, é preciso dar os créditos do beat
Music without any licensing trouble, safe for monetized videos
Música sem complicações de licenciamento, inclusive em vídeos monetizados
You can use it without any restriction in videos of all sorts, including monetized videos.
Commercial use requires credit
Commercial use only requires attribution
You can use my music for commercial use, you only need to give credit
Uso comercial apenas com crédito
Do not use for commercials without credit
Não use esta música sem crédito, comercial ou não
If you can't credit me in your project, you can buy a license here
If you need a license for your project, you can purchase it here
If you don't want to give credit, you need to buy a license
Can I use your music in projects that are monetized?
Do I need a license to use it?
Preciso de licença para uso comercial?
Free for anyone to use in videos, whether monetized or not
No license is required
Você pode usar em vídeos comerciais sem a minha autorização
Puedes usarla en videos comerciales sin pedir permiso
Do not use it commercially without credit
For commercial use don't forget to credit me
Non copyright music for commercial use
Commercial use, no restrictions
No royalty fees, monetize your videos
Música sin copyright con licencia Creative Commons: puedes usarla en tus vídeos
Free for commercial use | Contact: fulano@exemplo.net
Pode usar em vídeos comerciais. Contato para shows: fulano@exemplo.net
Contato comercial: fulano@exemplo.net
Música livre para uso comercial sob licença CC BY 4.0
You can do so directly on your YouTube Studio
You can use this track for any video (not only YouTube)
This beat is not on Spotify yet
Can't download it? Tell me and I will fix the link
Please do not modify or remove the credits
Se a sua empresa precisa de trilha, fale comigo
Do not re-upload this music as your own
❌ Register this music in YouTube Content ID
"""

DE_OUTRO_DONO = """
I do not own this video
Disclaimer: I also do not own the music
I, the uploader, do not own this song
I don´t own this music
I don't own this
I own nothing
I don't have the rights to this song
I do not claim any rights over this music
None of this is mine
This is not my music
I am not the owner of this music
i am NOT the creator of the song used
This song is not mine
This song does not belong to me
I claim no ownership
I take no credit for this song
All credits to the owner
All credits to the composer
Credit goes to the composer
Credits: original artist
This song belongs to Fulano and Beltrano, please support them
All rights go to the original creator
All rights to the original artist
Everything here belongs to its rightful owner
Copyright Disclaimer Under Section 107 of the Copyright Act 1976
Esta música não é minha
Não sou o autor
Esta música não me pertence
Não é de minha autoria
Direitos autorais do artista original
Créditos aos respectivos donos
Não possuímos os direitos
Todos os créditos vão para o artista original
Sem intenção de violar direitos autorais
No soy dueño de esta música
No poseo los derechos
La música no me pertenece
Sin intención de infringir los derechos de nadie
Créditos a quien corresponda
Todos los derechos pertenecen a sus dueños
"""

SEM_SINAL_DE_OUTRO_DONO = """
I own the rights to this song.
Please don't claim ownership of this music
You don't own the rights to this song when you download it
Don't claim copyright on this track
You don't have any copyright issues using this music
If you are not the owner of the video, ask them
Please give credit to the artist
Give credits to the artist when you use this song
Dê os créditos ao artista na descrição do seu vídeo
Copyright disclaimer: this music is CC BY, just credit me
Esta música não é minha preferida, mas é CC BY
I do not own the picture used on the cover
A foto da capa não é minha
If you get a copyright claim, e-mail me and I will have it removed
Download the version with the tag removed by e-mail
No Copyright Music. Royalty free.
Música sem direitos autorais
"""


@pytest.mark.parametrize("frase", RESTRINGEM.strip().splitlines() + RESTRINGEM_COM_TIPOGRAFIA)
def test_frase_que_restringe_e_apontada(frase):
    assert ressalva(f"Uma música calma.\n{frase}\nInscreva-se no canal.")


@pytest.mark.parametrize("frase", LIBERAM.strip().splitlines())
def test_frase_que_libera_nao_e_apontada(frase):
    assert ressalva(f"Uma música calma.\n{frase}\nInscreva-se no canal.") == ""


@pytest.mark.parametrize("frase", [*DE_OUTRO_DONO.strip().splitlines(), "I do not own\nthe rights to this song"])
def test_quem_publicou_diz_que_a_musica_nao_e_dele(frase):
    (aviso,) = sinais_de_outro_dono(f"Uma música calma.\n{frase}\nInscreva-se no canal.")
    assert aviso.startswith("Quem publicou declara não ser dono da música: “")


@pytest.mark.parametrize("frase", SEM_SINAL_DE_OUTRO_DONO.strip().splitlines())
def test_frase_comum_nao_vira_sinal_de_outro_dono(frase):
    assert sinais_de_outro_dono(frase) == []


@pytest.mark.parametrize(
    ("frase", "comeco"),
    [
        ("Provided to YouTube by Distribuidora", "A descrição foi gerada por uma distribuidora"),
        ("℗ 2026 Selo. Auto-generated by YouTube.", "A descrição foi gerada por uma distribuidora"),
        ("All\u00a0rights\u00a0reserved", "A descrição diz “todos os direitos reservados”"),
        ("Copyright © Direitos autorais reservados", "A descrição diz “todos os direitos reservados”"),
        ("DERECHOS DE AUTOR RESERVADOS", "A descrição diz “todos os direitos reservados”"),
        ("Alegamos uso justo desta obra", "A descrição alega “fair use”"),
        ("If you would like a song removed because you are the owner, message me", "A descrição oferece tirar a música do ar"),
        ("Artista ou gravadora que não quer ver a sua música aqui, entre em contato por e-mail que eu removo", "A descrição oferece tirar a música do ar"),
    ],
)
def test_outros_sinais_de_que_a_musica_e_de_outra_pessoa(frase, comeco):
    (aviso,) = sinais_de_outro_dono(frase)
    assert aviso.startswith(comeco) and aviso.endswith("”.")


def test_mostra_o_trecho_como_o_autor_escreveu():
    assert ressalva("Piano solo.\n- Uso COMERCIAL não é permitido, combinado?\nObrigado!") == "Uso COMERCIAL não é permitido, combinado?"


def test_trecho_longo_e_cortado_em_volta_do_que_importa():
    trecho = ressalva("palavra " * 60 + "free for non-commercial use only " + "palavra " * 60)
    assert "free for non-commercial use only" in trecho
    assert trecho.startswith("…palavra ") and trecho.endswith(" palavra…") and len(trecho) <= TAMANHO_DO_TRECHO


def test_pedido_contra_programas_de_download_vem_primeiro():
    descricao = "- For uses such as TV and radio you have to buy a license.\n- You can NOT use third-party software to download the track"
    assert ressalva(descricao) == "You can NOT use third-party software to download the track"


@pytest.mark.parametrize(
    ("texto", "esperadas"),
    [
        ("Uma. Duas! Três", ["Uma", "Duas", "Três"]),
        ("exemplo.net/uso e v4.0 não separam", ["exemplo.net/uso e v4.0 não separam"]),
        ("Linha que\ncontinua\nOutra linha", ["Linha que continua", "Outra linha"]),
        ("Para uso comercial:\nFulano", ["Para uso comercial: Fulano"]),
        ("Livre | Contato", ["Livre", "Contato"]),
    ],
)
def test_onde_uma_frase_acaba(texto, esperadas):
    assert [frase for frase in frases(texto) if frase] == esperadas


@pytest.mark.parametrize(
    "pedaco", ["a ", "no a ", "commercial and ", "personal, a, ", "need a ", "pode a ", "you can a ", "remove contact ", "attribution noncommercial ", ":\n", ") ", "ﷺ"]
)
def test_descricao_repetitiva_nao_trava_o_programa(pedaco):
    texto = (pedaco * 5000)[:5000]  # o limite do YouTube
    inicio = time.perf_counter()
    ressalva(texto), sinais_de_outro_dono(texto)
    assert time.perf_counter() - inicio < 2
