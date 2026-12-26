# Lume Print Manager 2.3 em preparação

## Instalação e dados locais

Use Windows com BarTender UltraLite associado a .btw e o driver instalado. Por Python, o perfil padrão e o log ficam na raiz do projeto. O executável sem argumentos abre a interface e mantém o console para a CLI e a calibração. O perfil e o log do executável ficam em %LOCALAPPDATA%\LumePrint. Na ausência do perfil padrão, o programa cria uma cópia de config.example.json. Abra uma planilha se a indicada no perfil estiver ausente.

O banco historico.sqlite3 em %LOCALAPPDATA%\LumePrint é compartilhado pela CLI, interface e executável do mesmo usuário. Outras contas e máquinas têm históricos independentes. Proteja o diretório, os perfis, as cópias BTW e os logs como dados privados. Preserve o banco nas atualizações. O log antigo não é importado. Confira manualmente os lotes anteriores à migração.

## Preparação

1. Feche outros documentos BarTender. Use um JSON por modelo. Selecione o perfil e o BTW. Mudar o arquivo ou seu conteúdo exige nova calibração para operações por coordenadas. Em perfis v3 sem assinatura, confirme o modelo original antes do primeiro uso. A primeira execução registra o SHA-256 atual e preserva os pontos. Mudanças anteriores ao registro são indetectáveis.
2. O aplicativo cria um arquivo Lume-*.btw exclusivo junto ao original e confere os bytes. A pasta precisa permitir escrita. Abrir, calibrar e imprimir usam cópias distintas. Confirme fontes, imagens, vínculos e simbologia. Recursos dependentes do nome do arquivo ou dados externos exigem inspeção humana. Cancele se não puder confirmá-los. Feche sem salvar e remova somente as cópias descartáveis depois de fechar o BarTender.
3. Mantenha legado. Calibre com zoom, DPI e geometria fixos conforme o README. F8 captura e F9 cancela. Feche o diálogo sem imprimir. No executável, o botão relança o próprio programa com --calibrar em outro console.
4. Selecione a impressora instalada. A escolha define a fila monitorada. No legado, configure a mesma impressora no BarTender antes de iniciar. O aplicativo não troca automaticamente a impressora do diálogo. Em caso de divergência, cancele e prepare outra execução.
5. Abra o Excel, edite e confira o intervalo inclusivo a partir de 2. A primeira linha incompleta encerra a leitura. Os códigos devem ser texto. Imprimir grava edições pendentes antes da leitura. Confirme os totais.

## Operação por linha

Confira nome, código e layout na prévia ou diretamente no BarTender. Volte ao Lume sem editar os campos. Depois confira impressora, quantidade e dados do lote no diálogo. Use **Autorizar envio** apenas se tudo coincidir. Nunca clique em Imprimir no próprio BarTender. Se o Windows não devolver o foco, volte ao mesmo diálogo dentro do tempo configurado.

O programa compara documento, processo, janela, geometria, títulos acessíveis e fila. Controles proprietários podem ocultar valores. A confirmação humana é obrigatória mesmo com UIA. Não toque na preparação após conferi-la. O SQLite confirma `sending` antes do comando final. A observação do spooler inicia imediatamente no comando de envio (por `EnumJobs` e notificação Win32 de criação de trabalho) mantendo o prazo mínimo `apos_enviar` antes da conferência física; fila vazia não prova impressão física. Conte e confira as etiquetas antes de **Aprovar saída física** para liberar a linha seguinte.

Na CLI, --simular valida somente os dados. --revisar-antes e revisar_primeiro permanecem aceitos. A revisão ocorre em cada lote, inclusive quando a revisão inicial estava desativada. As confirmações são INICIAR, REVISADO, ENVIAR e APROVAR. Uma reimpressão também requer REIMPRIMIR.

## Interrupções e reimpressão

- Use **Pausar após lote** e **Retomar** para parar entre linhas. Cancelar ou usar o fail-safe não desfaz envios ao driver. Um mutex global impede execuções simultâneas do Lume no mesmo Windows.
- Abra **Histórico** com a execução parada. A consulta ou o início da execução recupera opening_dialog, sending e awaiting_physical_confirmation como uncertain. Etapas anteriores interrompidas ficam cancelled. Falhas anteriores ao envio ficam failed. Horários em UTC.
- Confira fila, impressora, material produzido e histórico. Se o resultado estiver indefinido, suspenda a operação. Para prosseguir, selecione só as linhas que faltam.
- O controle compara caminho absoluto da planilha, aba, linha, nome, código, quantidade, caminho e assinatura do BTW e impressora. Trocar o modo de integração mantém o alerta. Mover arquivos, reordenar linhas ou alterar dados pode produzir nova identidade. Confira essas mudanças manualmente.
- Em lote aprovado ou incerto, autorize **Reimprimir lote** apenas após verificar a necessidade. A nova tentativa referencia a anterior e exige todas as conferências. Nenhuma falha aciona reenvio automático.

Se a abertura do diálogo não for confirmada após o comando, pode ter ocorrido envio direto. A operação também para se o trabalho desaparecer antes de ser observado. Investigue a saída física e a fila antes de qualquer nova tentativa. Feche manualmente um diálogo residual sem imprimir.

## Integração e build

O modo hibrido requer src.integracao_dados e src.integracao_impressao. A ausência dos módulos interrompe a operação. No JSON, edicao.nome, edicao.codigo e impressao.modo aceitam calibrado ou uia dentro de integracao. Use somente seletores comprovados. Se a prévia estiver indisponível, interrompa e desmarque a opção para conferência manual em outra execução. A calibração existente captura o conjunto completo do perfil. A impressão exige pontos apenas nas operações calibradas.

O ambiente de desenvolvimento Windows instala pywinauto==0.6.9. Em instalações Python com apenas requirements.txt, adicione essa dependência opcional para UIA, edição Win32 pelos adaptadores e prévia nativa. A prévia exige seletores UIA mesmo com impressão calibrada. Mantenha nome e código em calibrado até verificar cada campo individualmente.

Em híbrido calibrado, compare o nome da cópia operacional exibido na autorização com o documento ativo, além da impressora e das cópias. Só depois da autorização individual e da recuperação do foco o Lume registra a conferência no motor. Em UIA, mantenha integracao.impressao.abertura_validada em false até comprovar que abrir o diálogo não envia etiquetas. O motor relê os controles antes de enviar. Uma falha encerra a execução sem mudar de adaptador. Consulte docs/integracao-dados.md e docs/integracao-impressao.md nas respectivas entregas para mapear os seletores.

Em uma worktree limpa no Windows com Python e Tcl/Tk, execute em PowerShell.

~~~powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m PyInstaller LumePrint.spec
dist/LumePrint.exe --help
dist/LumePrint.exe --simular --inicio 2 --planilha caminho\teste.xlsx
~~~

Refaça o build após integrar os adaptadores e instalar as dependências deles. Valide em estação controlada a abertura da interface congelada, F8/F9, foco após as aprovações, diálogos e recursos do BTW, prévia, quantidade, impressora, spooler e saída física. Comece com um único produto sintético e uma cópia somente quando houver autorização para teste físico.
