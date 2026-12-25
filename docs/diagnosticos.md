# Inspeção local do BarTender

As cinco capturas disponíveis identificaram a janela principal e os botões da barra de ferramentas. Ainda falta comprovar acesso aos campos internos de edição do nome, código e quantidade e aos controles do diálogo de impressão. Um botão na barra indica uma ação disponível. Sua presença não comprova acesso ao diálogo correspondente.

## Reproduzir a inspeção atual

No Windows, instale a dependência opcional com `python -m pip install pywinauto==0.6.9` no ambiente virtual ativo. Use um documento descartável com dados fictícios e uma única janela principal do BarTender. Execute na raiz, pelo CMD, escolhendo um nome novo para cada captura.

```bat
if not exist local mkdir local
python diagnostico_bartender.py > local\diagnostico_modelo.txt 2>&1
```

O script existente enumera as janelas do processo pelos backends Win32 e UIA. A saída pode conter títulos, identificadores, caminhos, valores de campos e erros. Guarde as capturas em `local/`. Compartilhe somente conclusões revisadas e anonimizadas.

## Evidência necessária

A próxima inspeção deve incluir atraso para que o operador possa abrir o diálogo desejado e dar foco ao campo. Identifique a janela ativa no instante da captura e confira seu processo e sua relação com o documento. Registre separadamente as propriedades de nome e código, a prévia e o diálogo de impressão. Feche o diálogo sem enviar trabalhos.

Compare as árvores dos dois backends em capturas repetidas com dados sintéticos. Registre quais controles são identificáveis e quais permitem leitura ou edição verificável. Só adote seletores após reproduzir a identificação. O script atual inspeciona imediatamente todas as janelas do processo.
