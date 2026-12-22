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
- Repositório: https://github.com/SEU_USUARIO/network-performance-analyzer