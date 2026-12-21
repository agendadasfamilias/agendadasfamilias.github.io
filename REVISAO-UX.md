# Revisão de heurísticas e UX — Agenda famílias Porto

Data: 21 dez 2026 · Versão revista: `docs/index.html` e `docs/e/*/index.html` (commit ab319a5)
Método: heurísticas de Nielsen (H1–H10), leis de UX, verificação de excise e estados. Medições num ecrã de 390×844 px (iPhone 12–15), modo claro e escuro.

## Contexto

- **Quem:** pais e mães no Porto, ao telemóvel, muitas vezes com uma criança ao colo.
- **Tarefa principal:** "O que fazemos hoje / este fim de semana com os miúdos?", com restrições de idade, dinheiro e tempo (chuva).
- **Tarefa secundária:** mandar um evento a outra família e combinar.
- **Postura:** transitória. Visitas de 1–3 minutos, várias vezes por semana. Cada segundo antes do primeiro evento é custo.

## Teste dos 5 segundos

- O que é: claro (título e azulejo).
- Ação principal: ambígua. Há três atalhos no topo e mais duas linhas de filtros com lógicas diferentes.
- Primeiro evento só aparece a **490 px** (58% do ecrã). No primeiro ecrã vê-se 1 evento.

## Problemas por gravidade

Gravidade: 4 impede a tarefa · 3 grave · 2 menor · 1 cosmético.

### Gravidade 3

| # | Problema | Princípio | Recomendação |
|---|---|---|---|
| 1 | **O filtro de idade quase não filtra e não o diz.** Cerca de metade dos eventos não indica idade e por isso aparece em qualquer idade escolhida. Quem escolhe "0–3" vê sobretudo eventos "Idade não indicada" misturados com os confirmados, sem perceber porquê. | H1 Visibilidade do estado; H2 Correspondência com o mundo real; confiança | Separar o resultado em duas partes: "Para 0–3 anos (n)" e "Idade não indicada (n)", a segunda recolhida. Mesmo princípio para Interior/Exterior estimado. |
| 2 | **Cabeçalho + filtros ocupam 58% do primeiro ecrã**; ao fazer scroll a barra de filtros fixa ocupa 18% (29% aberta). | H8 Minimalismo; Fitts; postura transitória | Cabeçalho compacto (1 linha); filtros num painel inferior (bottom sheet) aberto por um botão "Filtros (n)"; só ficam fixos o seletor de dias e o botão de filtros. |
| 3 | **Dois sistemas de filtro diferentes** (atalhos brancos no topo vs. chips em baixo) com regras escondidas: "Dia de chuva" desativa os chips de Espaço sem avisar. | H4 Consistência; H1; H6 Reconhecimento | Um só modelo: seletor de datas (Hoje, Amanhã, Fim de semana, 7 dias, Tudo) + painel de filtros. "Dia de chuva" passa a ser um atalho que liga o filtro Interior, visível como etiqueta ativa removível. |
| 4 | **Sem escolha de datas** além de Hoje/Fim de semana/Tudo. Não há "Amanhã" nem dia concreto. | H7 Flexibilidade; modelo mental (planeia-se por dia) | Faixa horizontal de dias (seg 22, ter 23…) com contagem de eventos, mais atalhos. |
| 5 | **Ao fazer scroll perde-se o dia.** O cabeçalho do dia sai do ecrã; eventos de vários dias não têm hora e a coluna fica vazia (parece dado em falta). | H1; H6; Lei da região comum | Cabeçalho de dia fixo durante o scroll; na coluna da hora mostrar "Todo o dia" ou "Até 23 dez". |
| 6 | **A lista não tem imagens** e cada cartão tem 4–5 etiquetas com o mesmo peso visual (preço, idade, espaço, tipo, "Outro"). | Hierarquia visual; Von Restorff; Hick | Cartão com miniatura à esquerda; no máximo 3 sinais: Grátis/preço, idade, Interior/Exterior; o tipo passa para texto pequeno. Remover "Outro". |

### Gravidade 2

| # | Problema | Princípio | Recomendação |
|---|---|---|---|
| 7 | **Não há pesquisa** (nome, local, organizador). | H7; Sistema de pesquisa (IA) | Campo de pesquisa no topo da lista, filtrado ao escrever. |
| 8 | **Dois níveis de detalhe** (expandir no cartão e página do evento) para a mesma coisa. | H4; excise de navegação | Tocar no cartão abre a página do evento; ao voltar, a lista mantém filtros e posição. |
| 9 | **Vocabulário de idade inconsistente:** "6+", "a partir dos 3", "todas as idades", "6–12 anos". | H4 Consistência | Normalizar: "3+ anos", "6–12 anos", "Todas as idades", "Idade não indicada". |
| 10 | **Falta informação crítica para pais:** precisa de inscrição? lotação? duração? manhã ou tarde? Está escondida no texto. | H6; Tesler (o sistema pode extrair) | Extrair do texto "inscrição", "lotação", "duração" quando existir; filtro Manhã/Tarde. |
| 11 | **Não se pode guardar eventos** ("os nossos planos"). | H7; memória de trabalho | Botão "Guardar" (fica no telemóvel); separador "Guardados". |
| 12 | **Estimado vs. indicado só se explica no rodapé.** O contorno tracejado não se percebe sozinho. | H10 Ajuda contextual; H6 | Texto "≈ Exterior" + toque mostra "Deduzido do local". |
| 13 | **Frescura dos dados escondida no rodapé.** | H1 | "Atualizado segunda, 21 dez" junto à contagem. |
| 14 | **Página do evento é um beco sem saída:** só volta à agenda. | Navegação contextual (IA) | Secção "No mesmo dia" e "No mesmo local". |
| 15 | **Chips com 36 px de altura** (alvo mínimo 44 px). | Fitts; WCAG 2.5.8 | 44 px. |
| 16 | **Estado vazio genérico:** não diz que filtro elimina mais resultados. | H9 Recuperação | "Sem resultados. Tira 'Grátis' para ver 4 eventos" com botão. |

### Gravidade 1

| # | Problema | Recomendação |
|---|---|---|
| 17 | Tipos sobrepostos ("Espetáculo" vs. "Teatro e marionetas") — vêm da fonte. | Agrupar: Palco (teatro, marionetas, espetáculo, circo, música), Oficina, Histórias, Cinema, Exposição/visita, Ar livre/desporto, Feira/festa. |
| 18 | Linha de Tipo desliza para o lado sem sinal de que há mais. | No painel, chips em grelha que quebra linha. |
| 19 | Texto de apresentação "23 eventos… Filtra por…" é instrução, não informação. | Retirar; contagem junto aos filtros. |
| 20 | Página do evento não diz "Hoje"/"Amanhã"/"Sábado" relativamente a hoje. | Prefixo relativo: "Amanhã · terça, 22 dez". |

## O que funciona bem (manter)

- Linguagem clara e próxima ("Dia de chuva", "Grátis") — H2.
- Agrupamento por dia e ordenação por hora — modelo mental certo.
- Página do evento: partilhar, WhatsApp e calendário são as 3 ações certas, por ordem certa — Peak-End.
- Aviso "Este evento já terminou" — H1.
- Filtros lembrados entre visitas — H7.
- Modo escuro legível.

## Plano de implementação (opção A: linguagem visual tipo shadcn em HTML simples)

1. Tokens de design (cores, raio, sombras, tipografia) no estilo shadcn: neutros, raio 12 px, contornos finos, azul de azulejo como cor primária.
2. Cabeçalho compacto + pesquisa + faixa de dias fixa + botão "Filtros (n)" que abre painel inferior (`<dialog>`).
3. Filtros ativos como etiquetas removíveis por baixo da faixa de dias.
4. Cartões com miniatura, 3 sinais no máximo, coluna de hora sempre preenchida.
5. Resultados separados em "confirmados" e "idade/espaço não indicados".
6. Tocar no cartão → página do evento; restaurar posição ao voltar.
7. Guardar eventos (no telemóvel) + separador "Guardados".
8. Extração de inscrição/lotação/duração; filtro Manhã/Tarde; vocabulário de idade normalizado; tipos agrupados.
9. Página do evento: data relativa, "No mesmo dia", "No mesmo local", alvos de 44 px.
10. Estado vazio que sugere qual filtro tirar.

## A testar com pessoas reais (não decidível por heurística)

- Se os pais preferem tocar e abrir a página (ponto 8) ou expandir no lugar.
- Se "Idade não indicada" separado ajuda ou esconde eventos bons.
- Se as imagens da fonte carregam bem em dados móveis.
