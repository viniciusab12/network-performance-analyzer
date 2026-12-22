# Definição das métricas

Todas as métricas são calculadas por destino, a partir das tentativas gravadas no banco
(uma tentativa por destino por segundo). O código está em src/npa/analysis/metricas.py.

## Status de uma tentativa

| Status | Significado | Conta para |
|---|---|---|
| resposta | Chegou um Echo Reply (a linha do ping tem TTL=) | RTT |
| tempo_esgotado | Nenhuma resposta em 1.000 ms | Perda |
| inacessivel | O próprio PC ou um roteador avisou que não há caminho | Perda |
| erro | O ping não rodou ou a saída não foi reconhecida (falha local) | Fica fora de perda e disponibilidade |

Horários sem nenhuma tentativa gravada são lacunas de coleta (notebook suspenso, coletor parado).
Lacunas não contam como perda nem como indisponibilidade.

## RTT

Tempo entre o envio do ICMP Echo Request e a chegada do Echo Reply, informado pelo ping do Windows
com resolução de 1 ms. Respostas "tempo<1ms" são gravadas como 0,5 ms (ponto médio do intervalo de
0 a 1 ms), com a marcação abaixo_resolucao. Só as tentativas com resposta entram nas métricas de RTT.

- Média, mínimo e máximo: valores usuais.
- Mediana: valor do meio da lista ordenada (média dos dois do meio quando n é par).
- Desvio padrão: amostral, com divisão por n - 1.
- Percentis (P95, P99): método do posto mais próximo. O percentil p é o k-ésimo menor RTT, com
  k = ceil(p x n). O resultado é sempre um valor medido. A interpolação linear (padrão do Pandas)
  daria valores que nunca foram medidos.
- Amostras mínimas: o percentil p só é informado quando n x (1 - p) >= 10, ou seja, quando pelo
  menos 10 respostas ficam acima dele. Isso exige 200 respostas para o P95 e 1.000 para o P99.
  Abaixo disso, o relatório mostra "-".

## Perda

Perda (%) = perdidas / enviadas x 100, onde perdidas são tempo_esgotado e inacessivel, e enviadas
são todas as tentativas, exceto as de status erro.

Junto com a perda observada, o relatório mostra o limite superior do intervalo de Wilson com 95% de
confiança. Com 0 perdas em n tentativas, o limite é z² / (n + z²), com z = 1,96: para n = 1.800,
cerca de 0,21%. A regra de três (3/n) daria 0,17%; o método de Wilson foi escolhido porque também
vale quando há perdas.

## Variação de RTT

Média de |RTT(i) - RTT(i-1)| entre respostas de tentativas vizinhas (seq e seq + 1) da mesma
sessão. Pares separados por uma perda, uma lacuna ou uma troca de sessão não entram, porque o
intervalo entre as medidas deixaria de ser 1 s.

Não é o jitter da RFC 3550 (RTP), que é definido sobre o atraso em um sentido, medido com relógios no
emissor e no receptor, e usa suavização exponencial: J(i) = J(i-1) + (|D(i-1, i)| - J(i-1)) / 16.
O ping mede ida e volta somadas. A RFC 3393 define o IPDV, também em um sentido.

## Disponibilidade observada

Uma interrupção é uma sequência de pelo menos 10 falhas (tempo_esgotado ou inacessivel) em
tentativas vizinhas da mesma sessão. Uma resposta, uma lacuna ou um erro local encerram a sequência.
A interrupção começa no horário da primeira falha e dura falhas x intervalo.

Disponibilidade (%) = (1 - tempo interrompido / tempo observado) x 100, onde o tempo observado
conta só as tentativas medidas (sem lacunas e sem erros locais).

"Observada" indica que o valor vale apenas para os períodos medidos; não é a disponibilidade do
serviço da operadora.

Perda e disponibilidade são independentes: 50% de perda espalhada (uma falha a cada duas
tentativas) dá 100% de disponibilidade, porque o destino nunca ficou 10 s seguidos sem responder.

## Referências

- RFC 792: ICMP.
- RFC 2681: métrica de atraso de ida e volta (round-trip delay) do IPPM.
- RFC 7680: métrica de perda em um sentido do IPPM.
- RFC 3393: IP Packet Delay Variation (IPDV).
- RFC 3550, seção 6.4.1: jitter entre chegadas no RTP.
