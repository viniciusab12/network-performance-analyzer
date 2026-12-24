# Network Performance Analyzer

Ferramenta em Python para medir e analisar o desempenho de uma rede com dados
reais de ping: RTT, perda de pacotes, variação de RTT e disponibilidade.

Em desenvolvimento. Concluídas: Etapas 0 a 6 (coleta, métricas,
dashboard, alertas com localização provável e validação com falhas provocadas).

## Instalação (Windows, PowerShell)

Requer Python 3.12 ou mais recente.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,dashboard]"
Copy-Item config.example.toml config.toml
```

No config.toml, troque o endereço do gateway pelo "Gateway Padrão" do ipconfig.

## Uso

Coleta de 30 minutos (uma tentativa por segundo para cada destino):

```powershell
python -m npa.cli --interface Wi-Fi --duracao 30 --obs "descrição do ambiente"
```

Relatório de uma sessão no terminal:

```powershell
python -m npa.relatorio --sessao 2
```

Dashboard, acessível só neste computador:

```powershell
streamlit run dashboard/app.py --server.address localhost
```

Testes:

```powershell
python -m pytest
```

## Validação com falhas provocadas

Requer o Clumsy 0.3 de 64 bits (https://jagt.github.io/clumsy/) baixado na pasta
Downloads e permissão de administrador. As falhas atingem só os pings deste
computador. O primeiro script extrai e testa o Clumsy; o segundo faz a coleta de
30 minutos com quatro falhas.

```powershell
.\scripts\testar_clumsy.ps1
.\scripts\validar_falhas.ps1 -Interface Wi-Fi
```

## Documentação

- docs/metricas.md: definição de cada métrica e dos métodos de cálculo.
- docs/calibracao.md: como os limites dos alertas foram escolhidos e o que falta testar.
- docs/validacao.md: o que foi testado em cada etapa, com resultados e limitações.

## Uso responsável

As medições são feitas apenas para os destinos definidos na configuração.
Testes de throughput devem usar somente equipamentos próprios ou autorizados.
