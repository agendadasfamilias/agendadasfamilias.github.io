# Manutenção

A agenda atualiza-se sozinha. Não há nada a fazer no dia a dia.

## Acrescentar um evento à mão

Para eventos que nenhuma fonte publica (festivais com site próprio, por exemplo):

1. No GitHub, abre `data/manuais.json` e carrega no lápis (editar).
2. Copia um bloco `{ … }` que já lá esteja, cola-o a seguir, com uma vírgula entre os dois, e muda os valores.
3. Carrega em **Commit changes**. O site atualiza-se sozinho em poucos minutos.

Campos obrigatórios: `titulo`, `data` (AAAA-MM-DD), `local`, `link`. Opcionais: `data_fim`, `hora` (HH:MM), `morada`, `concelho` (por omissão Porto; com um concelho da zona de Lisboa, o evento aparece na página de Lisboa), `preco` (ex. "Gratuito", "5 €"), `idade` (ex. "a partir dos 3 anos"), `tipo` (Palco, Oficina, Histórias, Cinema, Exposição, Feira, Festa…), `descricao`, `fonte` (nome da página do link), `imagem`.

Se um evento tiver um erro, só esse fica de fora; os outros entram. A mensagem aparece em Actions → Atualizar agenda. Eventos que já passaram podem ficar no ficheiro: saem da agenda sozinhos. O botão «Sugerir evento» abre um formulário no site (`site/sugerir.html`). As sugestões chegam por email (serviço Web3Forms, com a chave em `WEB3_KEY`; o endereço de email não aparece no site). Se a chave ficar vazia, o formulário usa o FormSubmit (`SEND_TO`), e sem nenhum dos dois abre um Issue no GitHub.

## Português e inglês

Os textos do site escrevem-se em português, nos ficheiros de `site/`, entre `{~` e `~}`. O inglês de cada frase está em `site/en.json`. Se mudares uma frase portuguesa, muda-a também nesse ficheiro: se faltar, a construção do site pára e diz qual é. Os títulos e as descrições dos eventos ficam sempre em português.

## Porto e Lisboa

O Porto está na página inicial e Lisboa em `/lisboa/` (em inglês, `/en/` e `/en/lisboa/`). O concelho do evento decide a página: a lista de concelhos da zona de Lisboa está no início de `scraper/build.py` (`LISBON`).

## Se alguma coisa falhar

Se a Agenda Porto mudar o desenho do site, a recolha pára (os outros concelhos não param a recolha: se falharem, ficam os eventos que já lá estavam) **sem publicar uma agenda vazia** e o GitHub envia-te um email a dizer que o workflow falhou. A página continua a mostrar os últimos dados bons. Nessa altura, pede a quem souber (ou ao Claude) para corrigir `scraper/parse.py`.

## Estrutura

| Ficheiro | O que faz |
|---|---|
| `scraper/fetch.py` | Descarrega as páginas de eventos: a secção Famílias e os eventos de outras secções com a etiqueta «Famílias» (exceto os de 13+ anos) |
| `scraper/parse.py` | Extrai título, datas, local, preço, tipo |
| `scraper/others.py` | Recolhe Gaia, Maia, Vila do Conde, Matosinhos, Lisboa (dados abertos da Agenda Cultural de Lisboa), Cascais (Cascais 360º) e as sugestões da revista Estrelas & Ouriços (só factos e link). Se um destes sites falhar, é ignorado nessa vez e o resto publica-se na mesma |
| `scraper/classify.py` | Classifica idade, preço, interior/exterior, tipo |
| `site/sobre.html` | Página «Sobre a agenda». Se juntares uma fonte nova, acrescenta-a à lista desta página |
| `scraper/build.py` | Junta os dados ao modelo da página |
| `scraper/run.py` | Corre tudo e verifica se o resultado faz sentido |
| `site/template.html` | Modelo da agenda |
| `site/en.json` | Textos em inglês |
| `site/event.html` | Modelo da página de cada evento |
| `site/vendor/minisearch.js` | Biblioteca de pesquisa (MiniSearch 7.2.0, licença MIT), copiada para não depender de servidores externos |
| `site/fonts/` | Tipos de letra (Big Shoulders Display, Instrument Serif e Bricolage Grotesque, licença OFL), guardados no site para não depender do Google |
| `scraper/shapes.py` → `site/shapes/` | Desenha os mosaicos geométricos de cada tipo de evento e a faixa do cabeçalho (correr à mão se se quiser mudar) |
| `scraper/manual.py` | Lê os eventos acrescentados à mão |
| `data/manuais.json` | Eventos acrescentados à mão |
| `data/events.json` | Eventos atuais |
| `docs/` | Site publicado (agenda e páginas dos eventos) |
