# Bombman Python - Projeto de Manutenção de Software

![Logo do Bombman](https://github.com/drummyfish/bombman/blob/master/resources/logo.png?raw=true)

Este repositório contém o **Bombman**, um jogo de código aberto inspirado em Bomberman, utilizado como base para as atividades da disciplina **Manutenção de Software**.

O trabalho do grupo envolveu manutenções corretivas, adaptativas e evolutivas, além de refatorações e ampliação dos testes automatizados. As seções abaixo descrevem as alterações incorporadas ao projeto durante a disciplina. Obs.: O jogo original não foi desenvolvido pelo grupo.

![Captura de tela do jogo](screenshot.png)

## Requisitos

- Python 3.8 ou superior (testado com Python 3.14).
- `pygame-ce` 2.5.0 ou superior — dependência recomendada e utilizada no arquivo `requirements.txt`.
- Como alternativa, o pacote original `pygame` 2.0.0 ou superior também é compatível.

## Instalação e execução

Na pasta do projeto, instale as dependências:

```bash
python -m pip install -r requirements.txt
```

Para iniciar o jogo:

```bash
python bombman.py
```

O projeto utiliza recursos de entrada do SDL2 disponíveis a partir do Pygame 2. Por isso, a execução com Pygame 1.x é recusada com uma mensagem explicativa.

## Testes automatizados

A suíte de testes automatizados está no arquivo `test.py`. Para executá-la:

```bash
python test.py
```

Ao final da execução, o script informa a quantidade de falhas. Se algum teste falhar, o processo termina com código de saída diferente de zero; se todos passarem, é exibida a mensagem `all tests passed`.

### Cenários cobertos

A suíte contempla os testes existentes do jogo e cenários adicionais de regressão e de limites, incluindo:

- **Configuração e partidas:** quantidade de partidas, estados do jogo, limite de tempo, encerramento por empate e opção de reiniciar a partida pelo menu de pausa.
- **Mapas:** carregamento dos arquivos disponíveis, dimensões do tabuleiro, posições iniciais dos jogadores, contagem de blocos e seleção aleatória.
- **Movimentação e bombas:** movimentação dos jogadores, posicionamento e explosão de bombas, alcance das chamas, destruição de blocos e reações em cadeia.
- **Inteligência artificial:** avaliação de posições, identificação de rotas de fuga e comportamento diante de obstáculos e perigos.
- **Itens e efeitos:** coleta de itens, item aleatório, multibombas, detonador, doenças/maldições, duração dos efeitos, lava, bombas de mola e luva de arremesso.
- **Controles e configurações:** mapeamento de teclas, resolução, volume, tela cheia, controle pelo mouse e resolução de conflitos entre teclas.
- **Interface:** informações de efeitos ativos, renderização do HUD em diferentes resoluções e navegação/renderização das abas do tutorial.

Os testes de mapa também percorrem os arquivos disponíveis no diretório de mapas para verificar se podem ser carregados e se possuem dimensões, posições iniciais e contagem de blocos consistentes.

## Alterações realizadas durante a disciplina

As alterações estão organizadas por assunto para facilitar a consulta. Os links ao final de cada tópico levam às respectivas Pull Requests incorporadas à branch principal do repositório.

### 1. Refatorações e organização do código

#### Menu e configurações

- Consolidação de trechos duplicados responsáveis por aplicar e salvar configurações no `SettingsMenu`.
- Parametrização dos ajustes de volume e resolução, evitando a repetição de lógica para ações de aumento e diminuição.
- Substituição de uma cadeia de condicionais por uma tabela de consulta (`lookup table`) no carregamento das configurações.
- Movimentação da formatação dos rótulos de ligado/desligado para uma função de módulo reutilizável, retirando essa responsabilidade do `SettingsMenu`.

#### Estrutura do jogo e mapas

- Introdução da classe `RoundInfo` para agrupar informações relacionadas à partida, como o número da partida e o limite de partidas.
- Extração do gerenciamento de eventos de som e animação para a classe `EventQueue`, reduzindo responsabilidades concentradas em `GameMap`.
- Simplificação de `bombs_on_tile` com uma compreensão de lista (*list comprehension*).
- Encapsulamento das coleções retornadas por `get_bombs()` e `get_players()`, que passaram a ser disponibilizadas como tuplas, evitando alterações externas nas coleções internas.

#### Inteligência artificial e movimentação

- Simplificação da escolha da melhor direção de fuga em `AI.play`, substituindo comparações manuais por `max()` e uma estrutura de ações.
- Extração de condições booleanas em variáveis explicativas para facilitar a leitura da lógica de decisão da IA.
- Reutilização de uma função auxiliar para obter as posições vizinhas de um bloco, eliminando cálculo duplicado em `AI.rate_tile`.
- Simplificação de `AI.should_lay_multibomb` com cláusulas de guarda (*guard clauses*), reduzindo condicionais aninhadas.
- Substituição de um número mágico relacionado à tolerância de centralização por uma constante nomeada.
- Remoção de código morto, decomposição de condicionais relacionadas a itens/doenças e extração da atualização de estados de transição do jogador para um método específico.

### 2. Compatibilidade e correções

#### Compatibilidade com Pygame 2

- Adaptação da leitura de teclado para as constantes e os códigos de tecla utilizados pelo Pygame 2.
- Correção do remapeamento de teclas, considerando a diferença entre *scancode* e *key code*.
- Adaptação da leitura da roda do mouse ao evento `MOUSEWHEEL`.
- Ajuste da captura de caracteres digitados, utilizando `event.unicode`, inclusive para a detecção de códigos de trapaça.
- Substituição de valores numéricos e nomes antigos por constantes compatíveis com a versão atual.
- Inclusão de uma verificação que impede a inicialização com Pygame 1.x.
- Criação do arquivo `requirements.txt` e atualização das instruções de instalação para documentar as dependências atuais.

#### Correções de funcionamento

- Correção de uma falha que causava o encerramento do jogo ao iniciar uma partida após a extração de `EventQueue`. A correção removeu uma implementação antiga duplicada de `get_and_clear_animation_events`, que ainda tentava acessar um atributo que não existia mais.
- Correção de um erro na tela de resultados quando duas ou mais equipes terminavam empatadas.
- Correção de operações de divisão inteira para compatibilidade com Python 3 e ajuste relacionado ao efeito de terremoto.
- Correção da concessão de item aleatório, garantindo que o item sorteado seja aplicado corretamente ao jogador.

### 3. Funcionalidades e melhorias de jogabilidade

#### Limite de tempo

- Inclusão de uma opção de limite de tempo na configuração da partida.
- Disponibilização das opções de tempo desligado ou de 1 a 5 minutos.
- Exibição de um cronômetro durante a partida.
- Encerramento da partida em empate quando o tempo chega ao fim.

#### Reinício de partida

- Inclusão da opção **Restart Game** no menu de pausa.
- Solicitação de confirmação antes de reiniciar.
- Reinício da partida atual no mesmo mapa, preservando as estatísticas acumuladas no início da rodada, em vez de avançar para uma nova partida da sequência.

#### Seleção de mapas

- Aprimoramento da seleção aleatória por meio de uma lista (*bag*) de mapas embaralhada.
- Prevenção de repetição de mapas dentro de um ciclo da lista e tentativa de evitar que o mesmo mapa seja selecionado consecutivamente quando a lista é renovada.
- Tratamento do caso em que não há mapas disponíveis.
- Ajuste da renovação da lista aleatória para ocorrer quando a quantidade de mapas restantes chega à metade do total (com limite mínimo de um mapa).

#### Novos mapas

Foram adicionados cinco mapas:

- Colosseum
- Convenyor
- Diamond
- Lava River
- Portals

Também foram realizadas pequenas alterações no mapa `Classic`, incluindo o aumento do espaço disponível para o surgimento dos jogadores na região central. Os novos mapas foram testados conforme registrado na Pull Request correspondente.

### 4. Interface e orientação ao jogador

#### Tutorial

- Criação de uma tela de tutorial com os comandos do teclado.
- Ampliação do tutorial para apresentar informações em abas separadas: **Controles**, **Power-Ups** e **Maldições**.
- Inclusão de descrições dos itens e das maldições disponíveis no jogo.

#### HUD de efeitos ativos

- Inclusão de uma área de interface que apresenta os power-ups e as maldições ativos no jogador.
- Exibição do tempo restante dos efeitos temporários e das teclas de ação relacionadas.
- Adaptação da posição do HUD à resolução: barra superior em resoluções compactas e painel lateral em resoluções widescreen.
- Inclusão de um indicador acima do jogador enquanto ele estiver sob efeito de uma maldição.

## Estimativa de esforço: previsto x realizado

A avaliação do projeto solicita a comparação entre o esforço estimado e o esforço real de todas as solicitações de mudança da Entrega 5.

O histórico de commits e Pull Requests permite identificar as alterações realizadas, mas não registra, por si só, as horas previstas e efetivamente trabalhadas. Por esse motivo, os valores devem ser preenchidos a partir dos apontamentos do grupo, sem estimativas inventadas.

| Solicitação de mudança (Entrega 5) | Esforço estimado | Esforço real |
|---|---:|---:|
| A preencher com os registros do grupo | — | — |

## Dificuldades e lições aprendidas

Durante a manutenção, foram tratados diferentes tipos de problemas em um código já existente. Entre os principais pontos técnicos trabalhados estão:

- **Compreensão e preservação do comportamento existente:** as refatorações buscaram melhorar a organização e a legibilidade sem alterar desnecessariamente o funcionamento das rotinas.
- **Compatibilidade entre versões:** a atualização para Pygame 2 exigiu rever o tratamento de teclado, mouse e eventos do SDL2, além de documentar corretamente as dependências.
- **Separação de responsabilidades:** a extração de classes, métodos e funções auxiliares reduziu duplicações e tornou partes do código mais específicas e reutilizáveis.
- **Testes de regressão:** a ampliação de `test.py` permitiu validar comportamentos importantes após alterações, incluindo seleção de mapas, efeitos dos itens, limite de tempo, HUD e tutorial.
- **Validação de casos de limite:** foram adicionadas verificações para situações como lista de mapas vazia, empate entre equipes, expiração de efeitos e encerramento da partida por tempo.

## Histórico das Pull Requests

As principais entregas incorporadas à branch principal podem ser consultadas no histórico do GitHub:

| Pull Request | Conteúdo |
|---|---|
| [#1 — Refatoração do menu de configurações](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/1) | Organização do `SettingsMenu`, parametrização e tabela de consulta. |
| [#2 — Refatorações de código](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/2) | `RoundInfo`, `EventQueue`, simplificação de `bombs_on_tile` e encapsulamento de coleções. |
| [#3 — Refatorações da IA](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/3) | Simplificações em `AI.play`, `AI.rate_tile` e `AI.should_lay_multibomb`. |
| [#4 — Correção de inicialização](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/4) | Correção de falha ao iniciar uma partida. |
| [#5 — Limite de tempo](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/5) | Configuração de duração e encerramento por tempo. |
| [#6 — Compatibilidade com Pygame 2](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/6) | Adaptação de controles, eventos e dependências. |
| [#7 — Refatorações adicionais](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/7) | Constantes, remoção de código morto, decomposição de condicionais e extração de método. |
| [#8 — Tutorial de controles](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/8) | Criação da tela de tutorial. |
| [#9 — Correção da tela de empate](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/9) | Correção de falha nos resultados de partidas empatadas. |
| [#10 — Reinício e seleção de mapas](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/10) | Reinício da partida atual e melhorias na seleção aleatória. |
| [#11 — Novos mapas](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/11) | Inclusão de cinco mapas e ajustes no `Classic`. |
| [#12 — Ajuste da seleção aleatória](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/12) | Ajustes na renovação da lista aleatória de mapas. |
| [#13 — HUD e tutorial ampliado](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/13) | Efeitos ativos, abas do tutorial e correções relacionadas. |
| [#14 — Ampliação dos testes](https://github.com/JoaoPborgignon/Manutencao_Bombman/pull/14) | Novos cenários de teste, validações de regressão e ajustes nos testes. |

## Licença

A versão original informa que, a partir da versão 0.95, o jogo e suas mídias utilizam recursos sob licença CC0. Consulte o arquivo `LICENSE.txt` incluído no repositório para obter as informações da licença.
