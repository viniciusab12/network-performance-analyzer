# Registro de validação

Uma etapa só fecha quando o critério é atendido e o resultado está anotado aqui.

## Etapa 0: ambiente

- Critério: pytest executa sem erro e o primeiro commit está no GitHub.
- Data: 22/12/2026
- Sistema: Windows, Python 3.15.2, pytest 9.2.0
- Resultado do pytest: 3 passed
- Problemas encontrados:
  - pyproject.toml não salvo: o pip instalou o pacote como "npa 0.0.0", sem o pytest. Corrigido salvando o arquivo e reinstalando.
  - test_ambiente.py criado em tests/fixtures: corrigido movendo para tests/.
- Repositório: https://github.com/viniciusab12/network-performance-analyzer

## Etapa 1: parser do ping

- Critério: o parser interpreta resposta, tempo<1ms, tempo esgotado e destino inacessível a partir de saídas reais.
- Data: 22/12/2026
- Rede: Wi-Fi, 192.168.2.0/24, gateway 192.168.2.1
- Capturas: ping -n 5 em 8.8.8.8, 127.0.0.1, 192.0.2.1 (RFC 5737) e 192.168.2.250 (IP livre da rede local)
- Resultado do pytest: 17 passed
- Teste de mutação: com "sucesso" sempre verdadeiro, test_inacessivel_nao_conta_como_resposta falhou, como esperado.
- Observações:
  - O Windows conta "Host de destino inacessível" como pacote recebido (0% de perda). O parser decide o sucesso pela presença de TTL=.
  - A saída do ping está na página de código 850, com quebras de linha \r\n.
  - tempo<1ms é registrado como 0,5 ms, com a marcação abaixo_resolucao.
- Problemas encontrados:
  - ping_parser.py foi sobrescrito por engano durante o teste de mutação. Restaurado e confirmado com 17 passed.
  - O editor deixou de aceitar algumas teclas (Delete, Enter); o registro da Etapa 1 foi gravado diretamente no arquivo.
- Limitações:
  - Resolução de 1 ms do ping do Windows.
  - O formato em inglês foi testado com linhas digitadas, não capturadas.
  - Mensagens não previstas (por exemplo, "Falha geral") não viram tentativa; o coletor da Etapa 2 vai registrá-las como erro.

## Etapa 2: coletor

- Critério: uma sessão real de 30 minutos com todas as tentativas previstas gravadas e sem atraso acumulado.
- Data: 22/12/2026
- Ambiente: Wi-Fi, roteador cerca de 5 m acima e 3 a 5 m ao lado do notebook, uso leve, carregador ligado.
- Partes: 2.1 configuração validada; 2.2 execução do ping com subprocess sem shell; 2.3 gravação em SQLite; 2.4 laço de coleta e linha de comando.
- Resultado do pytest: 52 passed
- Sessão 1 (teste de 1 minuto): 60 horários previstos, 0 pulados, 180 tentativas gravadas, maior atraso de 3 ms.
- Sessão 2 (30 minutos, 17:20:07 a 17:50:06, horário de Brasília): 5.400 tentativas gravadas (1.800 por destino), 0 horários pulados, 0 perdas, maior atraso de 13 ms.
- Observações:
  - Com -w 1000, um IP livre da rede local aparece como "Esgotado o tempo limite"; com -w 4000, como "Host de destino inacessível". O prazo de 1 s termina antes de a resolução ARP falhar. Nos dois casos a tentativa conta como perda.
  - Na sessão 2 houve 8 horários com RTT acima de 100 ms. Em todos, gateway e destinos externos subiram no mesmo segundo (ex.: 180 ms nos três às 17:30:37). Isso indica que o atraso ocorreu antes do roteador (enlace Wi-Fi ou computador), sem confirmação com uma única sessão.
  - Não houve anotações de eventos durante a sessão 2.
- Limitações:
  - Uma única sessão de 30 minutos, em Wi-Fi.
  - Os valores de RTT acima foram conferidos com consultas avulsas; o cálculo oficial das métricas é a Etapa 3.
  - O resumo da coleta (horários pulados e maior atraso) só aparece na tela; não é salvo no banco.

## Etapa 3: métricas

- Critério: métricas calculadas pelo projeto, com testes conferidos à mão, e relatório de sessão coerente com os valores conferidos na Etapa 2.
- Data: 22/12/2026
- Partes: 3.1 carga em DataFrame; 3.2 estatísticas de RTT; 3.3 perda, variação de RTT e disponibilidade; 3.4 relatório (python -m npa.relatorio --sessao N).
- Dependências: pandas 3.1.2, numpy 2.5.5, tzdata.
- Resultado do pytest: 92 passed
- Definições: docs/metricas.md
- Sessão 2 (Wi-Fi, 30 min), por destino (gateway, Cloudflare DNS, Google DNS):
  - Mediana do RTT: 2,0 / 17,0 / 23,0 ms. P95: 13 / 26 / 32 ms. P99: 50 / 64 / 68 ms.
  - Variação de RTT: 5,14 / 4,98 / 4,94 ms. Desvio padrão: 9,6 / 9,2 / 9,2 ms.
  - Perda: 0 em 1.800 nos três destinos; limite superior de Wilson (95%): 0,21%.
  - Disponibilidade observada: 100%, sem interrupções.
- Sessão 1 (60 respostas por destino): P95 e P99 não informados, como define a regra de amostras mínimas.
- Observações:
  - Com o método do posto mais próximo, o P95 e o P99 do Google DNS são 32 e 68 ms. A conferência avulsa da Etapa 2, com outro método de percentil, dava 33 e 71 ms. O método está documentado em docs/metricas.md.
  - Variação de RTT, desvio padrão e cauda (P95 menos mediana) são parecidos nos três destinos. Junto com os picos simultâneos da Etapa 2, isso indica que a maior parte da instabilidade ocorre antes do roteador. Ainda é uma única sessão, em Wi-Fi.
- Limitações:
  - A detecção de interrupções foi testada só com dados fictícios: a sessão real não teve falhas. Validação com falha real prevista para a Etapa 6.
  - O limite de 10 falhas seguidas para interrupção é um valor inicial, ainda não calibrado.

## Etapa 4: dashboard (MVP concluído)

- Critério: dashboard com dados reais, cartões por destino, gráficos no tempo e filtros por sessão, destino e período.
- Data: 22/12/2026
- Dependências opcionais (grupo dashboard): streamlit 1.69.0, plotly 7.2.0.
- Partes: 4.1 dependências; 4.2 lista de sessões (LEFT JOIN, sessões sem tentativas aparecem com zero); 4.3 página com cartões e tabela; 4.4 gráficos e filtros.
- Resultado do pytest: 103 passed (inclui testes da página com o simulador AppTest do Streamlit).
- Verificação manual com a sessão 2: cartões e tabela iguais ao relatório do terminal; aviso de nenhuma perda; filtros de destino e período recalculam as métricas.
- Observações:
  - A primeira versão do gráfico de RTT sobrepunha as três linhas, e a última desenhada escondia os picos das outras. Trocada por um painel por destino com o mesmo eixo de tempo: os picos simultâneos (17:30, 17:34, 17:40, 17:45, 17:49) aparecem alinhados na vertical.
  - O Streamlit expõe a página na rede local por padrão (Network URL). O README orienta rodar com --server.address localhost.
- Limitações:
  - O gráfico de perdas só foi visto com o aviso de nenhuma perda; o caso com perdas reais depende da validação da Etapa 6.
  - Uma lacuna de coleta liga os pontos vizinhos no gráfico de RTT; ela é sinalizada no aviso acima dos cartões.

## Etapa 5: alertas e localização

- Critério: eventos de degradação detectados em sessões reais, com limites configuráveis, histerese e localização provável, e uma sessão nova para testar os limites sem alterá-los.
- Data: 22 a 24/12/2026
- Partes: 5.1 janelas de 60 s; 5.2 classificação e eventos com histerese; 5.3 localização; 5.4 limites no config.toml, tabela de eventos no dashboard e calibração.
- Resultado do pytest: 150 passed
- Limites e justificativa: docs/calibracao.md
- Sessões usadas para escolher os limites (Wi-Fi, 30 min, 5.400 tentativas cada, sem lacunas):
  - Sessão 2 (casa, 22/12, 17:20): 0 eventos.
  - Sessão 4 (casa, 22/12, 20:05): 0 perdas; 3 eventos, um por destino, entre 20:33 e 20:36, severidade Atenção, localização Rede local.
  - Sessão 6 (rede da viagem, 23/12, 23:45): 6 eventos, todos Rede local: 23:45:44 (280 s, Degradado) e 00:13:24 (100 s, Atenção), nos três destinos.
- Sessões 3 (54 s) e 5 (cerca de 3 min): interrompidas, não usadas.
- Sessão de confirmação 7 (rede da viagem, 24/12, 17:59:59 a 18:29:58), com os limites já definidos: 5.400 tentativas, sem lacunas, 7 eventos em 3 momentos:
  - 18:05:59, cerca de 100 s, três destinos, Atenção, Rede local.
  - 18:13:19, 250 s, três destinos, Degradado, Rede local. Picos de até 602 ms quase iguais nos três.
  - 18:27:09, 90 s, só Cloudflare DNS, Atenção, "Destino ou rota até ele".
- Observações:
  - O usuário não notou lentidão durante a sessão 7. Os dois primeiros momentos têm piora visível no RTT, mas não há confirmação independente da causa.
  - A localização do evento das 18:27 é provavelmente errada: um pico de 192 ms atingiu Cloudflare e Google no mesmo segundo. A variação chegou a 17,2 ms na Cloudflare e 15,3 ms no Google, com limite de 15 ms, e só a primeira abriu evento.
  - Na sessão 6, as 3 perdas da Cloudflare e as 3 do Google ocorreram nos mesmos segundos (23:50:33, 23:52:16, 00:02:59), com o gateway respondendo em até 1 ms. Isso sugere perda depois do roteador, sem confirmação com só 3 casos.
- Problemas encontrados:
  - Código do config.py colado em tests/test_config.py; os dois arquivos foram restaurados.
  - Erros de sintaxe e de indentação ao colar testes, corrigidos antes do commit.
- Limitações:
  - A detecção ainda não foi testada com falhas de causa conhecida. Previsto para a Etapa 6.
  - Perto do limite, uma diferença de 1 a 2 ms entre destinos pode mudar a localização.

## Etapa 6: validação com falhas provocadas

- Critério: falhas de tipo, destino e horário conhecidos são detectadas, com a severidade e a localização definidas antes do teste.
- Data: 24/12/2026
- Ambiente: Wi-Fi, rede da viagem, gateway 192.168.100.1.
- Ferramenta: Clumsy 0.3 (64 bits), com filtro só para os pings de saída aos destinos medidos. As falhas existem apenas neste computador.
- Método: scripts/validar_falhas.ps1 testa o Clumsy nos três destinos, inicia a coleta de 30 minutos e aplica quatro falhas em horários registrados. Limites sem alteração desde a Etapa 5.
- Sessão 9 (19:16:02 a 19:46:01): 5.400 tentativas, 0 horários pulados, maior atraso de 51 ms.

| Falha | Horário | Medido durante a falha | Evento detectado | Localização |
|---|---|---|---|---|
| A: atraso nos três | 19:21:02 a 19:24:02 | medianas 75,5 / 80 / 78 ms | Degradado nos três, 19:20:32, 240 a 250 s | Rede local (100%, 100%, 95%) |
| B: atraso nos externos | 19:28:02 a 19:31:02 | medianas 1 / 84 / 83 ms | Degradado nos externos, 19:27:32, 240 s | Acesso ou operadora (68%) |
| C: perda de 20% no Google | 19:35:02 a 19:38:02 | 35 perdas em 180 (19,4%) | Degradado no Google, 19:34:02, 290 s | Destino ou rota até ele: Google DNS (79%) |
| D: queda de 30 s | 19:42:02 a 19:42:32 | 30 perdas em 30 nos três | 1 interrupção de 30 s em cada destino; Degradado por perda | Rede local (100%) |

Medianas na ordem gateway, Cloudflare DNS e Google DNS.

- Resultado: as 4 falhas foram detectadas, com a localização prevista.
- Observações:
  - Na falha B, a localização caiu para 68% porque um pico de até 490 ms atingiu também o gateway nesse período.
  - O evento da falha C começa cerca de 1 minuto antes dela: um pico às 19:34 abriu o evento, e a perda o manteve aberto.
  - Houve ainda um evento às 19:43:32 nos dois externos (Atenção, variação), sem falha provocada. Ele foi localizado em "Acesso ou operadora", mas o pico também atingiu o gateway. É o mesmo erro de localização perto do limite visto na sessão 7.
  - O Clumsy configurado com 50 ms acrescentou de 75 a 85 ms. Ele verifica os pacotes atrasados a cada 40 ms, aproximadamente. Vale o atraso medido.
- Problemas encontrados:
  - Sessão 8 (18:43 a 19:13): nenhuma falha foi aplicada. O Clumsy foi aberto minimizado e, nesse modo, não começou a filtrar. Corrigido com a janela normal e um teste antes da coleta, que impede o início se a falha não aparecer.
- Limitações:
  - Um único experimento, com uma repetição de cada falha, todas simuladas no próprio computador. Não houve falha real de roteador ou de operadora.
  - Só foram testadas falhas intensas (atraso de cerca de 80 ms, perda de 20%). Falhas próximas dos limites não foram testadas.
  - O início exibido é o da primeira janela de 60 s afetada. Na sessão 9, ele ficou de 30 a 60 s antes da falha.
