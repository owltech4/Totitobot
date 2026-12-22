# Arquitetura e operação

## Fluxo

`main.py` lê insumos locais com limite de tamanho, chama `load_csv` para validar, normalizar e aplicar o corte temporal e passa as séries ao motor de indicadores. A metodologia técnica v1 continua versionada separadamente da versão do produto. O ranking ordena por score e ticker. `src/research.py` calcula risco, consulta fundamentos e percorre o histórico para simulação. Cada exportador recebe a mesma lista ordenada. O relatório PDF resume o ranking; o CSV e o Excel contêm todas as colunas.

`src/publication.py` usa criação exclusiva de lock entre escritores cooperativos e uma pasta temporária no mesmo volume. Publica metadata.json por último. Uma exceção durante publicação remove os arquivos publicados pela execução. Após interrupção abrupta, descarte a pasta incompleta e escolha outra. Use pastas próprias com controle de escrita. O servidor carrega uma cópia dos artefatos prontos em memória; para atualizar, gere outra pasta e reinicie. Responde a uma lista fixa de rotas e usa ETag, sem aceitar uploads ou caminhos de arquivos pela rede. É um serviço de usuário único no loopback. O modo HTML também funciona sem servidor.

## Modelo histórico

O sinal usa apenas janelas completas até o fechamento da sessão t. Na sessão observada seguinte, uma carteira fictícia igualmente ponderada entra na abertura e sai no fechamento. A cada sessão, estratégia e benchmark recomeçam em caixa. Para um ativo, o fator líquido é (close/open) × (1−c)/(1+c), com c em fração por lado. As médias de cada carteira são compostas ao longo do tempo. O benchmark é o universo então elegível com a mesma ponderação, execução e custos. Um top N que abranja todo o universo reproduz o benchmark.

O ranking e o simulador exigem observações consecutivas na união das sessões fornecidas durante a janela do sinal. Uma pausa superior a quatro dias corridos reinicia o aquecimento e expira o sinal anterior. As duas carteiras amanhecem em caixa. Se o sinal expirar, a sessão recebe retorno e custo zero. O JSON separa seleção no fechamento e execução na sessão seguinte. Após o primeiro sinal, sessões sem ativos elegíveis também contam como caixa na estatística. Se faltar a cotação seguinte de qualquer ativo elegível para uma execução válida, ou se o volume daquela sessão for zero, o estudo termina com um erro identificável. Isso inclui o benchmark. Volume positivo ainda não garante liquidez de abertura ou fechamento. O patrimônio de cada carteira é composto pelos fatores líquidos diretamente e registrado por sessão. Janelas usam observações, sem calendário oficial. O experimento assume execução integral, moeda comum, ajustes coerentes, liquidez suficiente e custo proporcional constante. Não modela spread variável, impostos, lotes, capacidade, pagamentos de deslistagem ou slippage dinâmico.

O retorno excedente diário emparelha estratégia e benchmark. Com pelo menos 20 sessões, um bootstrap circular de blocos de comprimento arredondado de n^(1/3), semente 2025 e 500 reamostragens fornece intervalo percentil aproximado de 95% para a média diária. O JSON registra os limites. Séries curtas, seleção prévia de parâmetros e mudanças de regime limitam a interpretação. A demo testa mecânica; a validação econômica exige universo point-in-time autorizado, hipótese pré-especificada e amostra temporal reservada.

## Configuração

| Variável | Padrão | Uso |
|---|---|---|
| TOTITO_TOP_N | 5 | Tamanho do ranking CLI; argumento explícito prevalece |
| TOTITO_OUTPUT_DIR | outputs/demo | Destino CLI |
| TOTITO_MAX_BYTES | 33554432 | Limite por CSV em bytes |
| TOTITO_COST_BPS | 10 | Custo simulado por lado, em pontos-base |
| TOTITO_HOST | 127.0.0.1 | Interface de escuta |
| TOTITO_ALLOWED_HOSTS | vazio | Nomes adicionais aceitos em Host, separados por vírgula, sem porta. Loopback e localhost já são aceitos. |
| TOTITO_PORT | 8080 | Porta do dashboard |
| OTEL_EXPORTER_OTLP_TRACES_ENDPOINT | vazio | URL OTLP/HTTP completa, terminada em /v1/traces |

O serviço valida Host antes de entregar relatórios, carrega arquivos regulares da pasta selecionada e autoriza o script do dashboard por hash do template instalado. Use uma pasta sob controle do operador e regenere o HTML após atualizar a versão. Para um nome de serviço de contêiner usado no scrape, acrescente esse nome a TOTITO_ALLOWED_HOSTS. O fluxo offline dispensa segredos. Para tracing opcional na venv, instale `python -m pip install -r requirements-otel.txt` e configure um coletor de confiança. O servidor propaga o traceparent recebido, exporta spans HTTP em lote e registra rotas normalizadas, duração e status. O SDK administra a fila e as tentativas de entrega. O caminho de pesquisa não depende da telemetria. A imagem padrão contém apenas o perfil offline. O uso do GitHub conectado na entrega permitiu ler e versionar o código; o produto distribuído dispensa MCP.

`/healthz` confirma que o serviço carregou os relatórios. `/metrics` expõe disponibilidade do processo, contadores de requisições e erros, duração acumulada e volume de chamadas pagas (zero no motor offline). Latência média por janela = rate(totitobot_request_seconds_sum[5m]) / rate(totitobot_requests_total[5m]). O servidor tenta ler uma publicação em curso até três vezes. Configure um scrape Prometheus com job_name totitobot, intervalo de 15 s e o endereço alcançável do serviço. Carregue ops/alerts.yml via rule_files e conecte o Alertmanager ao canal do operador. A distribuição padrão não contrata monitoramento.

## Custos operacionais

A demo local faz zero chamadas de mercado e zero chamadas de LLM. Seu custo por tarifa dessas APIs é zero. A execução usa CPU, memória, armazenamento e eletricidade do equipamento; não foram medidos em dinheiro. Licenciamento de cotações e suporte comercial exigem orçamento próprio. Não há assinatura de VM necessária para o modo independente.

Runners padrão do GitHub são gratuitos em repositórios públicos. Em repositório privado, após a franquia, use os minutos faturáveis por job, arredondados para cima. Exemplo ilustrativo para runners padrão x64 de dois núcleos: cinco minutos Linux a US$ 0,006 e cinco Windows a US$ 0,010 somam US$ 0,08 de computação. Armazenamento e coleta externa têm bases separadas. Consulte as tarifas vigentes na estimativa de cada implantação. [Regras de cobrança](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Tarifas oficiais](https://docs.github.com/en/billing/reference/actions-runner-pricing)

## Preparação para produção

- [ ] Confirmar direitos dos preços, fundamentos, uso comercial e compartilhamento dos relatórios em cada mercado pretendido; revisar apresentação e obrigações regulatórias com responsável qualificado.
- [ ] Validar moeda, calendário, eventos corporativos, disponibilidade histórica de resultados, constituição do universo e tratamento de saídas com fonte licenciada.
- [ ] Validar parâmetros congelados fora da amostra, custos e sensibilidade por regime. Documentar resultados negativos e incerteza estatística.
- [ ] Verificar CI do commit de entrega em ambas as plataformas, navegação, build e health check do contêiner, tracing e regras de alerta.
- [ ] Revisar dependências, licenças, avisos de segurança e integridade do pacote; exercitar recuperação após interrupção e restauração de arquivos.
- [ ] Para serviço compartilhado, definir autenticação, TLS, quotas, segregação dos relatórios, retenção e monitoração externa antes da exposição.
- [ ] Validar instalação no ambiente de um comprador, utilidade, demanda, custo de suporte e aceitação do ZIP pela Agensi.
