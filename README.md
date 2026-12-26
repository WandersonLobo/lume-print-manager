# Lume Print Manager

**Lume Print** é o nome curto do aplicativo. A versão estável **2.3.0** (`LumePrint.exe` e checksum SHA-256) está disponível na aba *Releases*. Consulte o [guia de operação e recuperação](docs/operacao.md), o [roteiro de homologação física](docs/homologacao.md) e o [registro de mudanças](CHANGELOG.md) antes de imprimir.

Consulte a [preparação para desenvolvimento paralelo](docs/preparacao.md) e o [registro de diagnóstico](docs/diagnosticos.md).

Aplicativo Windows: editor Excel, automação do BarTender por PyAutoGUI (e adaptadores opcionais em modo híbrido) e controle de fila por pywin32/Win32. O BarTender continua responsável pelo layout, código de barras e dimensões. O aplicativo abre cópias operacionais do `.btw` na mesma pasta sem alterar o original.

## Requisitos externos e restrições

- Windows 10/11 com **ELGIN Special Edition BarTender UltraLite** instalado e associado à extensão `.btw`, além do driver da impressora térmica instalado (ex.: Elgin L42 Pro Full).
- O BarTender UltraLite, drivers proprietários, modelos `.btw` e planilhas não acompanham o repositório nem o executável `LumePrint.exe`.
- Para executar pelo código-fonte: Python 3.10+ com Tcl/Tk e dependências de `requirements.txt` (`requirements-dev.txt` adiciona `pytest`, `pyinstaller` e `pywinauto==0.6.9` para UIA opcional).
- **Limitações conhecidas do BarTender UltraLite**: a edição UltraLite não expõe API oficial de automação para alteração de objetos/impressão em lote, exigindo calibração por coordenadas (ou seletores UIA/Win32 validados localmente no modo híbrido), manutenção de zoom/resolução constantes, apenas um documento ativo por janela e ausência de documentos homônimos abertos simultaneamente. A prévia nativa e a abertura de diálogo via UIA permanecem desabilitadas por padrão até validação local.

## Instalação e atualização

- Extraia o ZIP completo ou aplique o ZIP de atualização na pasta de instalação existente. O pacote de atualização não inclui `config.json`, `produtos.xlsx`, `.venv` nem o histórico.
- Se necessário, execute `instalar.bat`. O ambiente deve ter Python com Tcl/Tk e dependências instaladas. Se a instalação do Python estiver com DLL ausente, resolva esse problema antes de rodar a interface.
- Em uma instalação nova, antes de abrir a interface, copie `config.example.json` para `config.json` se o perfil ainda não existir. Ajuste o nome da impressora e prepare a planilha indicada no perfil com os cabeçalhos descritos abaixo. Em uma atualização, preserve o perfil, as planilhas e os modelos existentes.
- Execute `abrir_sistema.bat` (ou `.venv\Scripts\python.exe -m src.interface`).

## Seleção e calibração do modelo

1. Feche outras janelas/documentos do BarTender, especialmente documentos de mesmo nome. Clique em **Selecionar modelo BTW** e escolha o arquivo `.btw` (não um PNG ou SVG). A escolha é salva no JSON do perfil ativo. Trocar o modelo invalida a calibração desse perfil.
2. Clique em **Calibrar modelo**. O aplicativo abrirá o documento e o terminal de calibração. Maximize o BarTender, mantenha o zoom e a resolução constantes; o ponto de nome deve abrir a edição direta com o texto anterior inteiramente selecionado após um clique. O aplicativo só cola o novo nome quando confirma o foco nesse editor e a seleção completa. Verifique manualmente esse comportamento antes de calibrar. Se a sua instalação precisar de duplo clique, ajuste a ação em `fluxos.nome` para `duplo_clique` e recalibre. Se abrir uma janela de propriedades, não utilize esse fluxo direto sem adaptar.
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
- Para cada linha, confira o layout, nome e código. Confira também a impressora e a quantidade no diálogo antes de autorizar o envio. Não use teclado ou mouse durante a automação.
- Após a fila, confira fisicamente todas as etiquetas. **Pausar após lote** aguarda essa aprovação antes de interromper o avanço. **Cancelar** impede novos envios e não retira trabalhos já recebidos pela impressora.
- Consulte **Histórico** antes de retomar. O SQLite registra tentativas e identifica envios incertos. Consulte o [procedimento de reimpressão](docs/operacao.md#interrupções-e-reimpressão).

## Personalização e testes

`config.json`: `modelo_btw`, `modelo_calibrado`, `impressora` (nome exato no Windows), `pontos`, `fluxos`, `tempos` em segundos (inclusive `abrir_modelo`, padrão 40 segundos), `revisar_primeiro`. Confira o nome da impressora em `listar_impressoras.bat`. Os cliques usam pontos e geometria calibrados, não coordenadas fixas distribuídas. Recalibre ao mudar resolução, zoom, DPI, posição ou layout. `simular.bat` valida a planilha sem abrir BarTender ou imprimir. `imprimir.bat` oferece modo CLI; `calibrar.bat` calibra o perfil padrão após definir o modelo na interface.

Módulos: `modelo.py` (seleção/abertura/identificação BTW), `automacao.py` (cliques/foco/fila), `calibracao.py`, `controle.py` (lotes/pausa/cancelamento/aprovação), `interface.py`, `editor.py`, `planilha.py`, `configuracao.py`. Testes: `python -m pytest -q` (pytest é dependência de desenvolvimento).

## Licença

Distribuído sob a licença **MIT** — consulte [LICENSE](LICENSE). A licença cobre exclusivamente o código do Lume Print Manager; o BarTender UltraLite e os drivers de impressora são softwares externos proprietários não redistribuídos neste repositório.
