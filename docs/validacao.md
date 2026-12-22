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
