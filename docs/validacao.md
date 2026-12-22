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
