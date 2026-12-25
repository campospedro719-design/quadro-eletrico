# Música Livre

Cole o link de um vídeo ou de uma playlist do YouTube. O programa lê a licença de cada vídeo e só baixa a música se ela estiver liberada: marcada como Creative Commons (CC BY) ou com uma autorização que você registrou. Se nenhuma das duas existir, ele não baixa e mostra onde conseguir a música legalmente.

Roda no seu computador, em uma página que só ele acessa. Não usa cookies nem login e não baixa conteúdo protegido por DRM.

## Abrir no Windows

1. No GitHub, clique em **Code** e em **Download ZIP**.
2. Clique com o botão direito no ZIP, escolha **Extrair tudo** e abra a pasta `musica-livre`.
3. Dê dois cliques em `iniciar.bat`. A página abre sozinha no navegador.

Na primeira vez ele baixa cerca de 90 MB (yt-dlp, ffmpeg e Deno) e ocupa 260 MB. Se não houver Python 3.11 ou mais novo, oferece instalar.

Depois disso abre em segundos. Toda vez que você abre com dois cliques, ele procura uma versão nova do yt-dlp, porque o YouTube muda com frequência e versão velha para de funcionar.

Para encerrar, feche a janela preta. No Linux e no macOS, use `./iniciar.sh`.

### Se o Windows avisar

O programa não tem assinatura digital. Por isso pode aparecer “O Windows protegeu o computador”: clique em **Mais informações** e em **Executar assim mesmo**. Para não ver o aviso, clique com o botão direito no ZIP antes de extrair, abra **Propriedades** e marque **Desbloquear**.

Se o **Controle Inteligente de Aplicativos** do Windows 11 estiver ligado, ele pode bloquear sem dar essa opção, e aí o programa não roda nesse computador. Não desligue o antivírus por causa disto.

## Usar

Cole um ou vários links e clique em **Verificar licença**. Cada música recebe uma resposta:

| Resposta | Quando | O que acontece |
|---|---|---|
| **Liberada** | O canal marcou o vídeo como Creative Commons e nada no título nem na descrição contradiz isso, ou você registrou uma autorização para o vídeo | Baixa direto |
| **Confira antes** | Há licença, ou autorização para o canal inteiro, mas algo no vídeo destoa. Exemplos: o título diz “cover”; a descrição diz “todos os direitos reservados”, só permite uso pessoal, manda comprar uma licença ou pede para não baixar com programas. O aviso mostra o trecho | Só baixa depois que você abre o vídeo, confere e marca que conferiu |
| **Bloqueada** | Licença padrão do YouTube, ou uma que o programa não conhece | Não baixa. Mostra lojas e acervos livres com a busca pronta |

Se a licença não puder ser lida, também não baixa.

Quando o vídeo tem licença padrão, mas a descrição cita uma licença livre, a ficha diz qual é. Leia a descrição: se a licença for da música, e não da foto da capa, registre uma autorização.

O MP3 toca em qualquer aparelho. M4A e Opus normalmente saem sem reconversão, com a qualidade que o YouTube serve.

As músicas vão para `C:\Users\seu nome\Music\Musica Livre`, com a capa e o crédito gravados no arquivo. O botão **Abrir pasta** leva até lá. Na mesma pasta ficam:

- `registro.csv`, que abre no Excel: o que foi baixado, em que dia, com qual licença e o crédito pronto para copiar. O canal pode mudar a licença depois, e este registro guarda como ela estava no dia.
- `registro.jsonl`: o mesmo registro, com a descrição do vídeo. É o original; o CSV é refeito a partir dele.
- `autorizacoes.json`: as autorizações que você registrou.

### Registrar uma autorização

Em **Tenho autorização para esta música**, escolha o motivo e descreva o comprovante.

| Motivo | O que o programa exige |
|---|---|
| O conteúdo é meu | Comprovante |
| O titular me autorizou | Comprovante. Anote quem autorizou, quando e para qual uso. A autorização precisa cobrir composição, letra, interpretação e gravação |
| O autor publicou uma licença livre | Link de onde a licença está. Se for a descrição, o link do vídeo |
| Obra e gravação em domínio público | Ano da gravação e ano em que morreu o último autor ou, se ele é desconhecido, da primeira publicação. No Brasil são 70 anos, contados do ano seguinte: em 2026, vale até 1955 |

O programa guarda o que você declarou, mas não tem como conferir se é verdade. “Uso pessoal” não está na lista porque a lei brasileira só libera a cópia de pequenos trechos para esse fim (Lei 9.610/98, art. 46, II).

## O que ele não resolve

- **A marca pode estar errada.** Quem declara que um vídeo é Creative Commons é quem o enviou. O programa não garante que essa pessoa tinha os direitos sobre a música. Ele também não lê o quadro “Música” que o YouTube às vezes mostra na descrição: se o quadro citar outro artista, a licença só vale se o canal for o titular da gravação.
- **A descrição é lida por um programa, não por uma pessoa.** Ele procura, em português, inglês e espanhol, frases que restringem o uso ou dizem que a música é de outro. Pode deixar passar alguma, e não entende outras línguas. Antes de publicar algo com a música, leia a descrição do vídeo.
- **A CC BY exige crédito** quando você compartilha ou publica a música. Use o botão **Copiar crédito**. O YouTube não informa a versão da licença. O programa usa a que o autor escreveu na descrição e, sem ela, infere pela data de envio: 3.0 até 31/07/2025 e 4.0 depois, segundo o Wikimedia Commons.
- **Os Termos do YouTube são outra camada.** A licença ou a autorização do titular resolve o direito autoral. Já pela letra dos [Termos de Serviço](https://www.youtube.com/t/terms), baixar conteúdo é proibido, salvo autorização expressa do próprio Serviço ou permissão prévia por escrito do YouTube e, se for o caso, dos titulares dos direitos (consultado em dezembro de 2026; a redação muda conforme o país). As consequências previstas incluem o encerramento da conta Google e, na medida permitida pela lei, a obrigação de indenizar o YouTube. O programa verifica a primeira camada. A segunda é decisão e responsabilidade de quem usa.
- **Se o vídeo é seu**, dá para baixar pelo próprio YouTube Studio ou pelo [Google Takeout](https://support.google.com/youtube/answer/56100), sem essa questão.

Isto não é parecer jurídico.

## Por que não é um site na internet

O GitHub guarda este código, mas o GitHub Pages só entrega arquivos prontos: não executa o programa que baixa e converte. Um servidor alugado executaria, com dois problemas. O YouTube costuma recusar pedidos vindos de datacenter, e quem publica o site assume o risco jurídico dos downloads de todos os visitantes.

## Linha de comando

Estes comandos são para o Prompt de Comando. Na pasta do programa, clique na barra de endereço do Explorador, digite `cmd` e tecle Enter.

```bat
iniciar.bat verificar "LINK"
iniciar.bat baixar "LINK" "OUTRO LINK" --formato m4a
iniciar.bat autorizar "LINK" --fundamento proprio --comprovante "Gravação minha de 2024"
iniciar.bat historico
iniciar.bat diagnostico
```

Mantenha as aspas: sem elas, o Windows corta o link no primeiro `&`. No PowerShell, escreva `.\iniciar.bat` e ponha aspas simples por fora das duplas: `'"LINK"'`.

`baixar` pula os vídeos que pedem conferência. Depois de abrir e conferir cada um, repita com `--conferi`, que vale para todos os links do comando. `iniciar.bat --help` lista os outros comandos, e `iniciar.bat autorizar --help` mostra as opções de um deles.

## Se parar de funcionar

Feche e abra de novo com dois cliques, para atualizar o yt-dlp. Os comandos não procuram versão nova: usam a que estiver instalada. Se continuar, rode `iniciar.bat diagnostico`: ele testa a instalação e tenta ler a licença de dois vídeos que há anos são Creative Commons.

Se o YouTube mudar o texto da licença, os vídeos livres passam a aparecer como bloqueados, nunca o contrário. O texto aceito está em `_CREATIVE_COMMONS`, no arquivo `src/musica_livre/licenca.py`.

Para desinstalar, apague esta pasta e a pasta `.musica-livre`, que fica na sua pasta de usuário. As músicas continuam onde estão, a não ser que você as tenha guardado dentro desta pasta, usando `--pasta` sem o caminho completo. Confira antes de apagar.

## Para mexer no código

| Arquivo em `src/musica_livre` | Papel |
|---|---|
| `links.py` | Interpreta o link e reconstrói o endereço a partir do código do vídeo |
| `youtube.py` | Único módulo que conhece o yt-dlp: lê, baixa, converte e traduz os erros |
| `licenca.py` | Decide entre liberada, confira antes e bloqueada |
| `descricao.py` | Acha na descrição as frases que restringem o uso ou dizem que a música é de outro |
| `autorizacoes.py` | Exceções que o usuário assume |
| `motor.py` | Junta tudo: confere, baixa, dá nome ao arquivo e registra |
| `registro.py` | `registro.jsonl` e `registro.csv` |
| `alternativas.py` | Onde conseguir a música legalmente |
| `web.py` e `pagina/` | Página local |
| `cli.py` e `diagnostico.py` | Linha de comando |

No download a licença é conferida duas vezes, sempre com dados lidos na hora: depois da leitura do vídeo e de novo quando o yt-dlp já sabe qual arquivo vai buscar. O que a página mostra não libera nada.

Se a leitura da descrição errar, ponha a frase em `tests/test_descricao.py` antes de mexer em `descricao.py`: a lista de lá mostra se o conserto estraga outra frase.

```bat
py -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

Os testes não acessam o YouTube: usam o yt-dlp e o ffmpeg de verdade com um servidor local.
