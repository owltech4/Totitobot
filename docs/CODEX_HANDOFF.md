# Codex — handoff técnico e próximos passos

## Objetivo
Motor determinístico de pesquisa quantitativa para dados brasileiros. Separar
correção de cálculo, validade econômica, licenciamento e demanda comercial.

## Estado
Base original: a01a533bf00e868d01c1154778d7935b7a694b1e. O comando original
`python main.py` falhava por importação de STOCKS ausente; não havia suíte de testes.
Esta branch implementa CLI offline, metodologia experimental, CSV/XLSX/PNG,
metadados, validações e testes. Leia README, arquivos e histórico antes de alterar.

## Tarefa Codex (próximo marco)
1. Revisar o diff e executar `python -m unittest discover -s tests -v` em Python 3.12.
   Rodar em ambiente virtual limpo, instalar as versões fixadas e executar a demo
   de ponta a ponta sem internet após instalar dependências.
2. Auditar limites numéricos, casos de erros, determinismo e vazamento temporal.
   Melhorar validação de datas de sessão, calendário autorizado, ajuste de preços
   e eventos corporativos; adicionar fixtures independentes e testes automatizados.
3. Avaliar desempenho e robustez de exportação em amostras sintéticas maiores,
   registrando comandos e contagens reais, sem inventar métricas.
4. Preparar contrato de entrada para skill de agente (CSV autorizado do usuário
   e scripts portáveis). Não incluir credenciais, dados reais ou dependências
   não permitidas por marketplace. Não incluir IA, automação de ordens,
   recomendação personalizada, promessa de retorno ou chamadas de dados ao vivo.
5. Somente depois de autorização explícita sobre dados e revisão regulatória,
   avaliar integração de provedor licenciado e validação econômica fora da amostra.
   Não publicar uma skill paga nem alterar main sem autorização.

## Três contrapontos a validar
- Dados: acesso via API não é autorização de redistribuição; verificar termos e escopo.
- Valor: indicadores descritivos não comprovam vantagem econômica; avaliar baseline
  e testes fora da amostra quando houver dados autorizados.
- Produto: competição e demanda não comprovadas; validar utilidade e disposição a
  pagar antes de construir SaaS ou serviços caros.

## Aceite
- Testes realmente executados; quantidades e falhas documentadas.
- Relatórios legíveis, rastreáveis e identificados como sintéticos ou dados próprios.
- Ausência de look-ahead nos casos testados e ranking determinístico.
- Verificar CI remoto e dependências em instalação limpa.
- Manter PR em rascunho e não fazer merge, push forçado ou publicação comercial.
