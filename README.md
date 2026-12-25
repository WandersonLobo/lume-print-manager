# Lume Print Manager

**Lume Print** é o nome curto do aplicativo. A versão atual é **2.2**. A versão **2.3.0** está em planejamento e o nome previsto para o executável é `LumePrint.exe`. A identidade visual e os documentos de cada empresa ficam no ambiente local.

Consulte a [preparação para desenvolvimento paralelo](docs/preparacao.md) e o [registro de diagnóstico](docs/diagnosticos.md).

Aplicativo Windows: editor Excel, automação do BarTender por PyAutoGUI e controle de fila por pywin32. O BarTender continua responsável pelo layout, código de barras e dimensões. Use uma cópia do documento BTW para evitar alterações acidentais no original.

## Instalação e atualização

- Extraia o ZIP completo ou aplique o ZIP de atualização na pasta de instalação existente. O pacote de atualização não inclui `config.json`, `produtos.xlsx`, `.venv` nem o histórico.
- Se necessário, execute `instalar.bat`. O ambiente deve ter Python com Tcl/Tk e dependências instaladas. Se a instalação do Python estiver com DLL ausente, resolva esse problema antes de rodar a interface.
- Em uma instalação nova, antes de abrir a interface, copie `config.example.json` para `config.json` se o perfil ainda não existir. Ajuste o nome da impressora e prepare a planilha indicada no perfil com os cabeçalhos descritos abaixo. Em uma atualização, preserve o perfil, as planilhas e os modelos existentes.
- Execute `abrir_sistema.bat` (ou `.venv\Scripts\python.exe -m src.interface`).

## Seleção e calibração do modelo

1. Feche outras janelas/documentos do BarTender, especialmente documentos de mesmo nome. Clique em **Selecionar modelo BTW** e escolha o arquivo `.btw` (não um PNG ou SVG). A escolha é salva no JSON do perfil ativo. Trocar o modelo invalida a calibração desse perfil.
2. Clique em **Calibrar modelo**. O aplicativo abrirá o documento e o terminal de calibração. Maximize o BarTender, mantenha o zoom e a resolução constantes; o ponto de nome deve realmente permitir edição direta de texto com um clique e Ctrl+A (não seleção de todos os objetos). Verifique manualmente esse comportamento antes de calibrar. Se a sua instalação precisar de duplo clique, ajuste a ação em `fluxos.nome` para `duplo_clique` e recalibre. Se abrir uma janela de propriedades, não utilize esse fluxo direto sem adaptar.
3. Para cada instrução, aponte com o mouse para o controle e pressione F8. F9 cancela. Não clique em Imprimir durante a calibração. Use Alt+Tab para ler as instruções do terminal.

| Ordem | Ponto | Local |
|---|---|---|
| 1 | campo_nome_direto | Texto editável do nome na tela principal; sem abrir propriedades |
| 2 | objeto_codigo | Código de barras na tela principal |
| 3 | campo_codigo | Campo de valor nas propriedades do código (abra manualmente) |
| 4 | ok_codigo | Botão OK das propriedades |
| 5 | campo_quantidade | Campo de cópias na janela Ctrl+P (feche antes as propriedades) |
| 6 | botao_imprimir | Botão Imprimir (apenas capture, não clique) |

Ao terminar, feche a janela de impressão sem imprimir. Os perfis antigos são migrados para o fluxo 3 e requerem nova calibração. Use **Selecionar configuração** para carregar um JSON diferente para cada formato; mantenha um JSON independente para cada modelo. Se precisar, copie o JSON antes de escolher o novo modelo. A interface não muda mídia ou dimensões no driver.

## Impressão

- Abra/edite a planilha com a aba `Produtos` e colunas `Nome`, `Codigo_Barras`, `Quantidade`. Duplo clique edita célula, Enter confirma, Esc cancela. Mantenha o código como texto. Feche a planilha no Excel para evitar conflito de gravação.
- Escolha o intervalo inclusivo de linhas Excel (linha 2 em diante). Se o fim ficar vazio, segue até a primeira linha com campo obrigatório vazio. Dados inválidos são rejeitados antes de imprimir.
- Clique **Imprimir** e confirme o total e o modelo. A interface minimiza e o documento BTW é aberto pela associação de arquivos do Windows. A automação espera o título do documento correto, maximiza a janela e usa os pontos calibrados. O Windows pode impedir a ativação automática; nesse caso, volte ao modelo correto dentro do tempo de espera. Se não houver correspondência, interrompe sem clicar.
- Por produto: clique direto no nome → Ctrl+A → colagem do nome via clipboard (preserva acentos) → duplo clique no código → clique no campo → Ctrl+A → colagem do código → OK → Ctrl+P → quantidade → imprimir → espera da fila → aprovação física → próxima linha. No primeiro produto, há uma revisão visual antes do envio. Não use o teclado ou mouse durante os cliques automáticos.
- Na aprovação, o aplicativo reaparece. Confira as etiquetas e clique **Aprovar**. O fluxo retorna ao modelo. **Pausar após lote** permite concluir o lote e impede o próximo; **Cancelar** impede novos envios, mas não cancela fisicamente os trabalhos já recebidos pela impressora. O canto superior esquerdo do monitor ativa o fail-safe do PyAutoGUI.
- Faça o primeiro teste com um produto e uma única cópia. Verifique nome, código, impressora, quantidade e posicionamento. O aplicativo não lê o conteúdo interno dos campos do BarTender; a revisão é indispensável. A fila do Windows não comprova saída física. Não reenvie automaticamente um lote incerto. O histórico `impressoes.log` registra envios e aprovações; os status visuais são da sessão.

## Personalização e testes

`config.json`: `modelo_btw`, `modelo_calibrado`, `impressora` (nome exato no Windows), `pontos`, `fluxos`, `tempos` em segundos (inclusive `abrir_modelo`, padrão 40 segundos), `revisar_primeiro`. Confira o nome da impressora em `listar_impressoras.bat`. Os cliques usam pontos e geometria calibrados, não coordenadas fixas distribuídas. Recalibre ao mudar resolução, zoom, DPI, posição ou layout. `simular.bat` valida a planilha sem abrir BarTender ou imprimir. `imprimir.bat` oferece modo CLI; `calibrar.bat` calibra o perfil padrão após definir o modelo na interface.

Módulos: `modelo.py` (seleção/abertura/identificação BTW), `automacao.py` (cliques/foco/fila), `calibracao.py`, `controle.py` (lotes/pausa/cancelamento/aprovação), `interface.py`, `editor.py`, `planilha.py`, `configuracao.py`. Testes: `python -m pytest -q` (pytest é dependência de desenvolvimento). A integração real com o BarTender e a impressora local deve ser validada no Windows.
