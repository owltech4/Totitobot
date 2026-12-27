# Motor de risco de carteira

## Executar

Com as dependências existentes instaladas, a demonstração inteira funciona offline.

```sh
python portfolio_risk.py --demo --backtest --as-of 2025-12-31 --output-dir outputs/risk
python serve.py --reports outputs/risk
```

Abra http://127.0.0.1:8080 ou abra outputs/risk/risk.html diretamente. O comando padrão `python serve.py` também gera a demo de ranking e a demo de risco. A página de ranking oferece acesso ao relatório de carteira. Cada demonstração gera seus próprios dados fictícios.

Para processar insumos locais autorizados:

```sh
python portfolio_risk.py --csv prices.csv --positions positions.csv --as-of 2025-12-31 --currency BRL --confidence 0.99 --window 250 --simulations 20000 --seed 2025 --scenarios scenarios.json --backtest --output-dir outputs/portfolio
```

A opção --scenarios é facultativa. O schema de preços permanece ticker,date,open,high,low,close,volume. Posições usam ticker,quantity. Cada ticker deve ocorrer uma vez, com quantidade positiva e finita. A moeda declarada deve ser comum a todos os ativos. Preços e quantidades têm de usar a mesma base de ajustes. Um split pode exigir ajuste retrospectivo de quantidades para manter a unidade econômica. O motor não converte câmbio ou verifica a autorização de uso.

```csv
ticker,quantity
ATIVO-A,100
ATIVO-B,50
```

Um cenário declara o retorno fracionário de cada posição. Todos os tickers devem aparecer exatamente uma vez. Choques de -1 significam perda integral. A faixa aceita é -1 a +10. Os nomes são apenas rótulos fornecidos pelo operador.

```json
[
  {
    "name": "Hipótese de crise",
    "shocks": {"ATIVO-A": -0.30, "ATIVO-B": -0.20}
  }
]
```

Os cenários padrão aplicam quedas uniformes de 20% e 40%. São hipóteses sintéticas sem probabilidade atribuída. As perdas por posição e da carteira aparecem no dashboard.

## Modelo e cálculos

O escopo inicial é uma carteira comprada de ações à vista, sem alavancagem, derivativos ou passivos, em uma única moeda. O horizonte é sempre uma sessão, sem extrapolação por raiz do tempo. A exposição x_i é a quantidade vezes o último fechamento. Os retornos simples diários são r_ti = P_ti/P_(t−1)i − 1. Cada perda histórica reaplica o vetor de retornos à exposição atual, L_t = −sum(x_i r_ti). Os valores de VaR e ES são monetários. A perda de estresse usa a mesma convenção de sinal.

| Método | Estimativa |
|---|---|
| Histórico | Quantil da distribuição empírica de perdas, com inversa da CDF. Usa a observação ordenada ceil(c × n), contando a partir de um. |
| Paramétrico normal | −xᵀμ + Φ⁻¹(c) × sqrt(xᵀΣx), com média diária amostral e covariância com divisor n−1. |
| Monte Carlo normal | Sorteios multivariados normais com a mesma média e covariância. Decomposição simétrica de autovalores permite covariância singular. O quantil é calculado pela mesma convenção empírica. |

O VaR exibido tem piso em zero. O JSON preserva também raw_quantile. ES histórico e Monte Carlo integram a cauda empírica superior de massa (1−c), incluindo fração da observação de fronteira. ES normal usa a expressão analítica −xᵀμ + σφ(z)/(1−c), também com piso zero.

A atribuição normal segue a decomposição de Euler, componente_i = −x_i μ_i + z x_i(Σx)_i/σ. No caso σ=0, permanece a parcela de média. As atribuições empíricas usam as perdas de cada posição nos cenários cujo total iguala o quantil. Havendo empate, usam a média desses cenários. São atribuições ao cenário do quantil e podem mudar abruptamente com a amostra. Se o VaR bruto for não positivo, as componentes exibidas são zeradas. As componentes somam o VaR do respectivo modelo, dentro da precisão numérica. Elas podem ser negativas quando uma posição diversifica a perda estimada. O relatório também mostra valor, peso, volatilidade e VaR normal de cada posição isolada.

Monte Carlo usa gerador NumPy local e semente configurável. A simulação é reproduzível no mesmo ambiente de dependências e não usa modelos de IA. É uma segunda estimativa da hipótese normal, com erro de amostragem. As caudas não são truncadas, portanto retornos simulados podem ultrapassar a perda integral. Janelas pequenas tornam o quantil histórico discreto e impreciso. O dashboard informa a quantidade esperada de observações na cauda.

## Backtesting do VaR

Cada previsão usa exatamente window retornos anteriores à sessão avaliada. Para uma perda em t, a última observação de ajuste é t−1. O relatório registra fit_through, session, o VaR de cada modelo e a perda observada. A semente Monte Carlo da previsão deriva apenas da semente base e da posição temporal da previsão. A condição de violação é perda > VaR, estritamente.

O teste é uma avaliação hipotética dos pesos atuais, mantidos constantes e rebalanceados diariamente, em unidades de capital. Os valores var_fraction e realized_loss_fraction são frações, não moeda. Os pesos da fotografia atual podem incorporar seleção ex post do investidor. Por isso o resultado não representa o histórico real da carteira nem evidencia ausência de viés de sobrevivência. Para reconstruir uma carteira real seriam necessárias posições históricas, fluxos, custos e universo point-in-time.

A cobertura incondicional de Kupiec compara a taxa observada de violações com 1−c usando razão de verossimilhança. O p-valor usa qui-quadrado com um grau de liberdade. O teste de independência de Christoffersen compara as transições entre violações e não violações com uma sequência independente. Quando um dos estados anteriores nunca ocorre, a independência é não identificável e recebe null. A cobertura condicional usa a soma das duas estatísticas e dois graus de liberdade. Os testes são assintóticos. Eventos raros, amostras pequenas, retornos discretos e janelas de estimação sobrepostas limitam sua interpretação. O relatório evita declarar aprovação automática com base em p-valor.

## Integridade e limites

Todas as posições devem ter marcas em cada sessão observada a partir da primeira data comum. O calendário usa a união das sessões dos símbolos válidos no CSV. A inclusão de símbolo adicional pode revelar uma sessão ausente nos ativos detidos. Nenhuma marca é preenchida ou removida silenciosamente. Uma lacuna superior a quatro dias corridos exige revisão do calendário e gera falha, inclusive em feriados longos. Sessões ausentes para todos os símbolos ainda podem passar despercebidas.

Há limites de 100 posições, 5.001 marcas sincronizadas, janela de 20 a 1.260 retornos, 1.000 a 100.000 simulações e dois milhões de células simuladas. O backtest aceita até 1.000 previsões fora da amostra. O CSV respeita TOTITO_MAX_BYTES, limitado a 128 MiB neste comando. Arquivos de posições e cenários são limitados a 64 KiB. Números não finitos e dimensões inválidas são rejeitados. As saídas são preparadas em staging com lock exclusivo, sem sobrescrever estudo anterior. risk.json é publicado por último como marcador do relatório.

Não há entrada de imagens, requisições a provedores, ordens ou envio da carteira a terceiros. O HTML embute seus próprios dados, usa textContent para rótulos e escapa o JSON. O serviço local usa a validação de Host e a CSP existentes, com hashes para ambos os dashboards. A opção --reports aceita uma pasta de ranking, risco ou ambos. Os relatórios contêm posições e valores e devem ser compartilhados conforme a autorização dos insumos.

A exportação de PNG e PDF usa somente a biblioteca padrão. Pillow e Matplotlib foram removidos das dependências de execução. Esta funcionalidade reutiliza NumPy já presente e não adiciona dependência de pacote. A instalação limpa, testes, navegador e contêiner são registrados nos checks do novo PR.

## Fontes metodológicas

A interpretação e as limitações dos testes devem ser consideradas antes de qualquer uso de decisão. O material do BIS contextualiza a relação entre VaR, expected shortfall e backtesting. Este motor não declara certificação ou adequação prudencial. [BIS — Market risk](https://www.bis.org/publications/201901-standards-minimum-capital-requirements-market-risk)

As probabilidades de cauda da razão de verossimilhança usam distribuições qui-quadrado de um e dois graus de liberdade, calculadas com erfc e exp para evitar uma nova dependência. [Referência da distribuição qui-quadrado](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.chi2.html)
