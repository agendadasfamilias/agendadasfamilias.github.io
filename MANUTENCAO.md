# Manutenção

A agenda atualiza-se sozinha. Não há nada a fazer no dia a dia.

## Se alguma coisa falhar

Se a Agenda Porto mudar o desenho do site, a recolha pára (os outros concelhos não param a recolha: se falharem, ficam os eventos que já lá estavam) **sem publicar uma agenda vazia** e o GitHub envia-te um email a dizer que o workflow falhou. A página continua a mostrar os últimos dados bons. Nessa altura, pede a quem souber (ou ao Claude) para corrigir `scraper/parse.py`.

## Estrutura

| Ficheiro | O que faz |
|---|---|
| `scraper/fetch.py` | Descarrega as páginas de eventos |
| `scraper/parse.py` | Extrai título, datas, local, preço, tipo |
| `scraper/others.py` | Recolhe Gaia, Maia e Vila do Conde. Se um destes sites falhar, é ignorado nessa vez e o resto publica-se na mesma |
| `scraper/classify.py` | Classifica idade, preço, interior/exterior, tipo |
| `scraper/build.py` | Junta os dados ao modelo da página |
| `scraper/run.py` | Corre tudo e verifica se o resultado faz sentido |
| `site/template.html` | Modelo da agenda |
| `site/event.html` | Modelo da página de cada evento |
| `site/vendor/minisearch.js` | Biblioteca de pesquisa (MiniSearch 7.2.0, licença MIT), copiada para não depender de servidores externos |
| `site/fonts/` | Tipos de letra (Big Shoulders Display, Instrument Serif e Bricolage Grotesque, licença OFL), guardados no site para não depender do Google |
| `scraper/shapes.py` → `site/shapes/` | Desenha os mosaicos geométricos de cada tipo de evento e a faixa do cabeçalho (correr à mão se se quiser mudar) |
| `data/events.json` | Eventos atuais |
| `docs/` | Site publicado (agenda e páginas dos eventos) |
