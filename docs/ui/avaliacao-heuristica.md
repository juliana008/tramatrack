# Avaliação heurística antes da v0.1.0 (RNF11)

Esta é uma **avaliação por inspeção feita por uma IA**, com as 10 heurísticas de
Nielsen. **Não houve teste com usuárias**, e ela não substitui um.

Base: o código das telas e capturas de tela geradas fora da tela
(`QT_QPA_PLATFORM=offscreen`, janela de 1366 × 768 e menores), com um gráfico e
um catálogo inventados, em pastas temporárias.

## Severidade

| Nota | Significado |
| --- | --- |
| 0 | Não é um problema de usabilidade |
| 1 | Cosmético: corrigir se sobrar tempo |
| 2 | Pequeno: prioridade baixa |
| 3 | Grande: prioridade alta |
| 4 | Catástrofe: corrigir antes de lançar |

Nenhum problema de severidade 4 foi encontrado.

## Heurísticas

H1 estado do sistema visível · H2 linguagem do mundo real · H3 controle e
liberdade · H4 consistência · H5 prevenção de erros · H6 reconhecer em vez de
lembrar · H7 atalhos e eficiência · H8 design enxuto · H9 reconhecer e
recuperar erros · H10 ajuda.

## Corrigidos nesta avaliação

Defeitos claros, sem escolha de interface.

| Nº | H | Tela | Sev. | O que a pessoa via | Correção |
| --- | --- | --- | --- | --- | --- |
| C1 | H1, H3 | Importar, passo Grid | 3 | Em 1366 × 768, depois de passar por Cores ou Projeto e voltar, "Tamanho do grid" e "Ajustar o grid à mão" ficavam escondidos abaixo da borda. A tela de Cores também rolava sem precisar. | Cada passo pede só o próprio tamanho. |
| C2 | H4, H9 | Projetos, primeira vez | 3 | "Arraste o gráfico para cá", mas arrastar um arquivo não fazia nada. | A área aceita um arquivo arrastado e o importa como "Escolher arquivo". |
| C3 | H3, H5 | Importar, passo Projeto | 2 | "Voltar" e "Continuar" apagavam o nome, a pasta, o tecido e os fios escolhidos. | As escolhas são mantidas. |
| C4 | H1 | Importar, erro de arquivo | 1 | O título dizia "! Arquivo", mas o passo marcado como atual era "Grid". | O passo atual é "Arquivo". |
| C5 | H8 | Linhas, sem catálogo | 1 | Com texto "Muito grande" e janela pequena, o título era cortado ("Nenhum catálogo aind"). | O texto quebra em duas linhas. |
| C6 | H10 | Ajuda, "Primeiros passos" | 1 | Os "pontos a conferir" apareciam no passo do grid, mas ficam no passo das cores. | Texto corrigido. |

## Propostas

Mudam a aparência ou o comportamento, então a decisão foi da Juliana (issue
#67): fazer P1, P3 e de P4 a P12; recusar P2.

| Nº | H | Tela | Sev. | O que a pessoa vê | Proposta | Resultado |
| --- | --- | --- | --- | --- | --- | --- |
| P1 | H9 | Importar, "Criar projeto" | 3 | Se o computador não conseguir salvar (disco cheio, arquivo em uso), o botão parece não fazer nada. O mesmo vale para ações do menu do cartão, como "Duplicar". (Visto no código.) | Aviso "Não foi possível salvar o projeto", com o que fazer, sem perder a importação. | Feito em “Criar projeto”. As ações do menu do cartão não mudaram. |
| P2 | H5 | Importar, Cores | 2 | Dá para continuar sem marcar o tecido. Os quadrados brancos entram como pontos a bordar, e mudam o progresso e a conta de meadas. | Ao continuar sem nenhuma cor marcada como tecido, perguntar "Nenhuma cor é o tecido?". | Recusado: continuar sem marcar o tecido segue sem perguntar. |
| P3 | H3, H4 | Importar, passo Grid | 2 | "Cancelar" pergunta antes de sair, mas "Voltar" sai direto e perde o grid ajustado. | "Voltar" no primeiro passo faz a mesma pergunta. | Feito. |
| P4 | H1 | Importar, abrir o arquivo | 2 | Enquanto um PDF grande é aberto e o grid é procurado, nada indica que o app está trabalhando. (Visto no código.) | Cursor de espera, como na leitura das cores. | Feito. |
| P5 | H10 | Ajuda | 2 | A Ajuda só explica a importação e a tela de bordar. Nada sobre Linhas, catálogo, meadas, lista de compras ou backup. | Um cartão curto para Linhas e outro para Backup. | Feito. |
| P6 | H9 | Nova pasta e Renomear | 2 | Enter com o nome vazio não faz nada e não diz por quê. | Mostrar "Digite um nome." sob o campo. | Feito, também na janela “Nova pasta” da importação. |
| P7 | H2, H9 | Importar, erro de arquivo | 2 | "Cancelar" avisa que "o que você já conferiu neste gráfico será perdido", mas nada foi conferido. | Sair direto, sem perguntar. | Feito. |
| P8 | H9 | Importar, passo Projeto | 1 | Com o nome vazio, "Criar projeto" fica apagado sem explicação. | Texto "Digite um nome para o projeto." sob o campo. | Feito. |
| P9 | H1 | Linhas e Meadas gastas | 1 | O botão "−" continua ativo no zero; o clique não faz nada. | Desativar o "−" no zero. | Feito. |
| P10 | H2 | Tela de bordar | 1 | "Dados do gráfico" não diz que ali se anota o designer e a fonte. | Renomear para "Designer e fonte". | Feito, no botão e na janela. |
| P11 | H8 | Linhas | 1 | Toda linha sem estoque e sem pedido diz "0 meadas" e "Tudo certo", o que dilui o que importa. | Mostrar "—" quando nada é pedido. | Feito em “Projetos pedem” e “Situação”. |
| P12 | H8 | Boas-vindas e Meadas gastas | 1 | Uma moldura verde envolve a lista inteira; o título das boas-vindas e a primeira cor das meadas ficam colados nela. | Dar uma margem interna e não marcar o foco na área de rolagem. | Feito. |

## Pontos fortes observados

- Apagar tem "Desfazer", lixeira de 30 dias e pergunta antes do que é definitivo (H3, H5).
- A tela de bordar mostra a posição, o salvamento e o progresso (H1) e tem atalhos, também escritos no rodapé (H6, H7).
- Os erros de arquivo dizem o que houve e o que fazer (H9).

## O que não foi verificado

- Nada foi testado com pessoas nem em uma janela real do Windows. Barra de
  título, barra de tarefas, escala de tela (125 %, 150 %) e fontes podem mudar
  o que cabe.
- Nas capturas, alguns símbolos apareceram como quadradinhos no gráfico. Deve
  ser a falta de fontes do modo fora da tela, mas vale conferir no app real.
- Arrastar um arquivo do Explorador só foi testado por código.
- Leitor de tela, PDFs de várias páginas, gráficos vetoriais, backup
  (exportar e importar) e a janela de "Projeto concluído" não foram percorridos.
