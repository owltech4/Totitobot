# Exportação de relatórios sem Pillow

O aviso GHSA-rr9w-vmjp-9cg9 afeta Pillow até 13.0.0 e indica 13.1.0 como versão corrigida. Na verificação do índice oficial do PyPI nesta entrega, 13.0.0 continuava sendo a versão publicada mais recente. A correção adotada elimina Pillow e a dependência Matplotlib que o exigia. A auditoria obrigatória permanece ativa, sem exclusão desse aviso.

O gráfico ranking.png usa um escritor PNG determinístico da biblioteca padrão, com barras, escala 0–100, valores, tickers, data, origem e limite de 25 ativos. A legenda usa caracteres ASCII maiúsculos com transliteração de acentos. A origem Unicode e os metadados completos são preservados no bloco iTXt do PNG. A aparência e a tipografia mudaram.

O PDF usa texto vetorial em páginas A4 de até 24 posições, com Helvetica interna e codificação WinAnsi. Preserva ranking, métricas, origem e aviso. O conteúdo é emitido como strings hexadecimais para proteger a estrutura do arquivo. Não há leitura de PDFs ou imagens externas. O módulo src/report_graphics.py é limitado a esses dois formatos de saída. Excel, CSV, HTML, metadados e o motor quantitativo usam os mesmos contratos anteriores.

As dependências de execução ficam em NumPy, openpyxl e et_xmlfile. openpyxl funciona sem a extensão opcional de imagens. O teste de exportação bloqueia a importação de Pillow e Matplotlib para exercitar esse ambiente. Os testes também descomprimem o PNG, verificam CRC, dimensões, valores das barras e origem Unicode, além de conferir referências e paginação do PDF. A suíte anterior cobre o conteúdo do XLSX e os dois dashboards.

A instalação limpa e a auditoria no CI conferem a resolução efetiva das dependências, incluindo o perfil opcional OpenTelemetry. Ambientes virtuais antigos podem conservar bibliotecas removidas do arquivo de requisitos. Use uma venv nova ou reconstrua a imagem Docker para obter o conjunto verificado nesta entrega.

[Aviso do mantenedor](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9)
