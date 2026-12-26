# Manutenção

A agenda atualiza-se sozinha. Não há nada a fazer no dia a dia.

## Acrescentar um evento à mão

Para eventos que nenhuma fonte publica (festivais com site próprio, por exemplo):

1. No GitHub, abre `data/manuais.json` e carrega no lápis (editar).
2. Copia um bloco `{ … }` que já lá esteja, cola-o a seguir, com uma vírgula entre os dois, e muda os valores.
3. Carrega em **Commit changes**. O site atualiza-se sozinho em poucos minutos.

Campos obrigatórios: `titulo`, `data` (AAAA-MM-DD), `local`, `link`. Opcionais: `data_fim`, `hora` (HH:MM), `sessoes` (lista de `"AAAA-MM-DD HH:MM"`, quando os dias ou as horas variam), `morada`, `concelho` (por omissão Porto; o concelho decide a região do evento), `preco` (ex. "Gratuito", "5 €"), `idade` (ex. "a partir dos 3 anos"), `tipo` (Palco, Oficina, Histórias, Cinema, Exposição, Feira, Festa…), `espaco` (Interior ou Exterior), `descricao`, `fonte` (nome da página do link), `imagem`.

Se um evento tiver um erro, só esse fica de fora; os outros entram. A mensagem aparece em Actions → Atualizar agenda. Eventos que já passaram podem ficar no ficheiro: saem da agenda sozinhos. O botão «Sugerir evento» abre um formulário no site (`site/sugerir.html`). As sugestões chegam por email (serviço Web3Forms, com a chave em `WEB3_KEY`; o endereço de email não aparece no site). Se a chave ficar vazia, o formulário usa o FormSubmit (`SEND_TO`), e sem nenhum dos dois abre um Issue no GitHub.

## Português e inglês

Os textos do site escrevem-se em português, nos ficheiros de `site/`, entre `{~` e `~}`. O inglês de cada frase está em `site/en.json`. Se mudares uma frase portuguesa, muda-a também nesse ficheiro: se faltar, a construção do site pára e diz qual é. Os títulos e as descrições dos eventos ficam sempre em português.

## Regiões («Onde?»)

Há uma só agenda, na página inicial, e o botão «Onde?» filtra por região e concelho. As regiões e os seus concelhos estão no início de `scraper/build.py` (`REGIONS`); para abrir uma região nova basta acrescentar uma linha. Um concelho que não esteja em nenhuma aparece em «Outras zonas». Só aparecem regiões e concelhos que têm eventos. Para partilhar só uma região: `/porto/` e `/lisboa/`.

## Eventos escolhidos à mão

Alguns eventos servem para famílias, mas a agenda de origem não o diz. Para os incluir, acrescenta o link a `data/escolhidos.json` (funciona com a Agenda Cultural de Lisboa e com a Agenda de Odivelas). No site aparecem com a etiqueta «≈ Para famílias». Ao gravar, o GitHub faz uma atualização completa.

## Tradução dos eventos

O inglês dos títulos e das descrições é automático e grátis: o GitHub corre o tradutor do Firefox (`traducao/traduzir.mjs`) e guarda o resultado em `data/traducoes.json`. Só traduz o que é novo. Se falhar, esses eventos aparecem em português. Nomes mal traduzidos corrigem-se nas listas `NAMES` e `PHRASES` desse ficheiro (e sobe-se `VERSION` para traduzir tudo de novo).

## Se alguma coisa falhar

Se a Agenda Porto mudar o desenho do site, a recolha pára (os outros concelhos não param a recolha: se falharem, ficam os eventos que já lá estavam) **sem publicar uma agenda vazia** e o GitHub envia-te um email a dizer que o workflow falhou. A página continua a mostrar os últimos dados bons. Nessa altura, pede a quem souber (ou ao Claude) para corrigir `scraper/parse.py`.

## Estrutura

| Ficheiro | O que faz |
|---|---|
| `scraper/fetch.py` | Descarrega as páginas de eventos: a secção Famílias e os eventos de outras secções com a etiqueta «Famílias» (exceto os de 13+ anos) |
| `scraper/parse.py` | Extrai título, datas, local, preço, tipo |
| `scraper/horarios.py` | Lê os horários que a Agenda Porto escreve em texto («10 e 24 jan, 10h00 + 11h30») |
| `scraper/images.py` | Testa a imagem de cada evento. Se não servir para a pré-visualização dos links, usa-se uma imagem dos azulejos. Resultado em `data/imagens.json` |
| `scraper/partilha.js` | Desenha as imagens que aparecem quando partilhas um link (`site/partilha/`). Só é preciso correr se mudarem os azulejos ou os nomes dos tipos |
| `scraper/places.py` | Procura no OpenStreetMap as coordenadas dos locais novos e guarda-as em `data/locais.json`. Para corrigir um local, muda lá os números e escreve `"mao"` no fim: nunca mais é alterado |
| `scraper/others.py` | Recolhe Casa da Música, Batalha, Balleteatro, Póvoa de Varzim, Gondomar, Paredes, Espinho, São João da Madeira, Santa Maria da Feira, Gaia, Maia, Vila do Conde, Matosinhos, Lisboa (dados abertos da Agenda Cultural de Lisboa), CCB, LU.CA, Museu da Marioneta, Gulbenkian, Cascais (Cascais 360º), Almada, Odivelas, Sintra, as agendas das regiões de Setúbal (Acontece, Fórum Luísa Todi, Moita, Palmela, Montijo, Sesimbra), Braga (biblioteca municipal, Theatro Circo, gnration, Barcelos, Famalicão) , Aveiro (câmara, Teatro Aveirense, Ílhavo, Vagos, Águeda), Coimbra (Coimbragenda, Agenda Coimbra, Cantanhede), Viana do Castelo (câmara, Arcos de Valdevez, Valença), Leiria (Leiriagenda, Caldas da Rainha, Óbidos, Porto de Mós, Peniche, Pombal), Santarém (Tomar, Almeirim, Benavente, Ourém) , Faro (Teatro das Figuras, Lagos, Lagoa, Tavira, biblioteca de Portimão), Torres Vedras, Vila Franca de Xira, Santo Tirso, Valongo, Penafiel, Marinha Grande, Bragança, Madeira (agenda da Direção Regional da Cultura) e Açores (Teatro Micaelense, Ponta Delgada, Ribeira Grande, Angra do Heroísmo) e as sugestões da revista Estrelas & Ouriços (só factos e link). Se um destes sites falhar, é ignorado nessa vez e o resto publica-se na mesma |
| `scraper/classify.py` | Classifica idade, preço, interior/exterior, tipo |
| `site/sobre.html` | Página «Sobre a agenda». Se juntares uma fonte nova, acrescenta-a à lista desta página |
| `scraper/build.py` | Junta os dados ao modelo da página |
| `scraper/run.py` | Corre tudo e verifica se o resultado faz sentido |
| `site/template.html` | Modelo da agenda |
| `site/en.json` | Textos em inglês |
| `site/event.html` | Modelo da página de cada evento |
| `site/vendor/contar.js` | Conta visitas e três cliques (site do organizador, partilhar, guardar) no [GoatCounter](https://agendadasfamilias.goatcounter.com). Não envia pesquisas, filtros nem localização |
| `site/vendor/minisearch.js` | Biblioteca de pesquisa (MiniSearch 7.2.0, licença MIT), copiada para não depender de servidores externos |
| `site/fonts/` | Tipos de letra (Big Shoulders Display, Instrument Serif e Bricolage Grotesque, licença OFL), guardados no site para não depender do Google |
| `scraper/shapes.py` → `site/shapes/` | Desenha os mosaicos geométricos de cada tipo de evento e a faixa do cabeçalho (correr à mão se se quiser mudar) |
| `scraper/manual.py` | Lê os eventos acrescentados à mão |
| `data/manuais.json` | Eventos acrescentados à mão |
| `data/events.json` | Eventos atuais |
| `docs/` | Site publicado (agenda e páginas dos eventos) |
