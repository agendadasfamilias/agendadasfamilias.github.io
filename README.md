# Agenda das famílias

Agenda de eventos para crianças e famílias no Porto, em Lisboa, Setúbal, Braga, Aveiro e arredores, em português e inglês, com filtros por região, idade, preço, interior/exterior e tipo de atividade.

**Abrir a agenda:** https://agendadasfamilias.github.io/

Projeto pessoal, sem fins comerciais e sem ligação às câmaras municipais. Os eventos, descrições e imagens pertencem à [Agenda Porto](https://www.agenda-porto.pt/seccao/familias/) e aos organizadores; cada evento tem ligação para a página original.

O site não usa cookies nem mede visitas. Os eventos guardados e os filtros usados ficam só no telemóvel ou computador de quem os usa.

## Como funciona

- Duas vezes por semana (segunda e quinta de manhã), o GitHub corre a recolha sozinho (`.github/workflows/update.yml`).
- A recolha lê as páginas de eventos da secção Famílias da [Agenda Porto](https://www.agenda-porto.pt/seccao/familias/), classifica cada evento e gera a página `docs/index.html`.
- Entram os eventos para famílias da Casa da Música (factos, imagem e link, sem os textos) e do Batalha Centro de Cinema. Quando também estão na Agenda Porto, fica a entrada da Agenda Porto com as datas da sala.
- À volta do Porto entram ainda a Póvoa de Varzim, Gondomar, Paredes (Centro Cultural), Espinho, São João da Madeira, Santa Maria da Feira (Cineteatro António Lamoso) e o Balleteatro. Loures, Lousada e Mafra recusam a ligação; os termos da Ticketline proíbem a recolha automática.
- Também entram eventos para famílias de Gaia ([Gaia Cultura](https://www.gaiacultura.pt/infancia/)), da Maia ([Visit Maia](https://www.visitmaia.pt/eventos)), de Vila do Conde ([Agenda Vila do Conde](https://agenda.cm-viladoconde.pt/seccao/toda-a-familia/)) e de Matosinhos ([Cultura Matosinhos](https://www.culturamatosinhos.pt/eventos-9) e [Câmara Municipal](https://www.cm-matosinhos.pt/eventos)). Em Gaia, na Maia e em Matosinhos são escolhidos pelo texto (palavras como «crianças», «toda a família», «infantil»), por isso pode escapar algum. Há um filtro por concelho.
- Entram também os eventos de outras secções da Agenda Porto com a etiqueta «Famílias» (exceto os indicados para 13 ou mais anos), eventos acrescentados à mão e sugestões com data da revista [Estrelas & Ouriços](https://estrelaseouricos.sapo.pt/) nas áreas do Porto e de Lisboa. Da revista só se usam os factos (nome, datas, local, preço, idade) e o link para o artigo; não se copiam textos nem fotografias. Uma sugestão que já venha de outra fonte não se repete.
- Cada evento tem a sua própria página (`docs/e/<evento>/`), com imagem, botões para partilhar e enviar por WhatsApp e um ficheiro para adicionar ao calendário. Quando se partilha o link, a pré-visualização mostra o título, a data e a imagem do evento. As páginas ficam online até 60 dias depois do fim do evento, com o aviso "Este evento já terminou".
- Lisboa vem dos dados abertos da [Agenda Cultural de Lisboa](https://www.agendalx.pt/) (licença CC BY), lidos pela API e não pelas páginas do site; Cascais vem do [Cascais 360º](https://360.cascais.pt/pt/agenda). Entram também os programas para famílias do CCB, LU.CA, Museu da Marioneta, Gulbenkian e das câmaras de Almada, Odivelas e Sintra, e alguns eventos escolhidos à mão (`data/escolhidos.json`), marcados com «≈ Para famílias».
- Na região de Setúbal: Acontece (lista infantil da associação de municípios), Fórum Luísa Todi e as câmaras da Moita, Palmela, Montijo e Sesimbra. Em Braga e arredores: Biblioteca Lúcio Craveiro da Silva, Theatro Circo, gnration e as agendas de Barcelos e Famalicão. Em Aveiro e arredores: Teatro Aveirense e as câmaras de Aveiro, Ílhavo, Vagos e Águeda. Sessões só para escolas ficam de fora.
- «Perto de mim»: a distância é calculada no telemóvel e a posição nunca é enviada nem guardada. As coordenadas dos locais (`data/locais.json`) vêm do [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL).
- A versão em inglês traduz títulos e descrições com o tradutor livre do Firefox ([Bergamot](https://browser.mt/), modelo da Mozilla), sem conta nem custos (`traducao/`).
- Na barra de filtros aparecem até 3 sugestões, sempre com a razão escrita. Fontes: (1) tempo previsto para a região escolhida (serviço gratuito [Open-Meteo](https://open-meteo.com/), só com as coordenadas da cidade); (2) calendário — feriados nacionais e São João ou Santo António nos próximos 6 dias, fim de semana a chegar; (3) a própria agenda — «Últimos dias» (acaba em ≤3 dias), «Novidades» (entrou na agenda há ≤7 dias), atividades de férias; (4) filtros usados antes neste telemóvel. Cada sugestão é um atalho para uma opção que também existe no painel de filtros (secção «Destaques») ou na linha das datas. Não há sugestões de «mais populares»: o site não mede visitas.
- Idade e preço vêm do próprio evento quando estão indicados. Interior/exterior é estimado a partir do nome do local. As etiquetas estimadas aparecem com contorno tracejado.

Notas de manutenção: [MANUTENCAO.md](MANUTENCAO.md).
