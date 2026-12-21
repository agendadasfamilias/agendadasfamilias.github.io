# Agenda famílias Porto

Agenda de eventos para crianças e famílias no Porto, com filtros por idade, preço, interior/exterior e tipo de atividade.

**Página:** https://danieltsantos.github.io/agenda-familias-porto/ (depois de ativares o GitHub Pages, ver abaixo)

## Como funciona

- Duas vezes por semana (segunda e quinta de manhã), o GitHub corre a recolha sozinho (`.github/workflows/update.yml`).
- A recolha lê as páginas de eventos da secção Famílias da [Agenda Porto](https://www.agenda-porto.pt/seccao/familias/), classifica cada evento e gera a página `docs/index.html`.
- Cada evento tem a sua própria página (`docs/e/<evento>/`), com imagem, botões para partilhar e enviar por WhatsApp e um ficheiro para adicionar ao calendário. Quando se partilha o link, a pré-visualização mostra o título, a data e a imagem do evento. As páginas ficam online até 60 dias depois do fim do evento, com o aviso "Este evento já terminou".
- Na barra de filtros aparecem até 3 sugestões, sempre com a razão escrita. Fontes: (1) tempo previsto para o Porto (serviço gratuito [Open-Meteo](https://open-meteo.com/), só com as coordenadas da cidade); (2) calendário — feriados nacionais e São João nos próximos 6 dias, fim de semana a chegar; (3) a própria agenda — «Últimos dias» (acaba em ≤3 dias), «Novidades» (entrou na agenda há ≤7 dias), atividades de férias; (4) filtros usados antes neste telemóvel. Cada sugestão é um atalho para uma opção que também existe no painel de filtros (secção «Destaques») ou na linha das datas. Não há sugestões de «mais populares»: o site não mede visitas.
- Idade e preço vêm do próprio evento quando estão indicados. Interior/exterior é estimado a partir do nome do local. As etiquetas estimadas aparecem com contorno tracejado.

## O que tens de fazer uma vez

1. **Settings → Pages → Build and deployment → Source: "Deploy from a branch"**, branch `main`, pasta `/docs`, Save.
2. **Settings → Actions → General → Workflow permissions: "Read and write permissions"**, Save.
3. Para testar já: separador **Actions → Atualizar agenda → Run workflow**.

## Se alguma coisa falhar

Se a Agenda Porto mudar o desenho do site, a recolha pára **sem publicar uma agenda vazia** e o GitHub envia-te um email a dizer que o workflow falhou. A página continua a mostrar os últimos dados bons. Nessa altura, pede a quem souber (ou ao Claude) para corrigir `scraper/parse.py`.

## Estrutura

| Ficheiro | O que faz |
|---|---|
| `scraper/fetch.py` | Descarrega as páginas de eventos |
| `scraper/parse.py` | Extrai título, datas, local, preço, tipo |
| `scraper/classify.py` | Classifica idade, preço, interior/exterior, tipo |
| `scraper/build.py` | Junta os dados ao modelo da página |
| `scraper/run.py` | Corre tudo e verifica se o resultado faz sentido |
| `site/template.html` | Modelo da agenda |
| `site/event.html` | Modelo da página de cada evento |
| `site/vendor/minisearch.js` | Biblioteca de pesquisa (MiniSearch 7.2.0, licença MIT), copiada para não depender de servidores externos |
| `data/events.json` | Eventos atuais |
| `docs/` | Site publicado (agenda e páginas dos eventos) |

Uso pessoal, sem fins comerciais. Os eventos e descrições pertencem à Agenda Porto e aos organizadores; cada evento tem ligação para a página original.
