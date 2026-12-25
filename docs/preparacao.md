# Base de desenvolvimento do Lume Print Manager

A preparação da versão 2.3.0 parte de `3d03b5b` na branch local `chore/prepare-v2.3`. A versão de referência continua sendo 2.2. Cada equipe deve usar o mesmo SHA final da preparação e um diretório de trabalho próprio. Confira a origem de cada branch com `git merge-base --is-ancestor <SHA> HEAD`. O código de saída esperado é zero.

## Testes em uma cópia limpa

No Windows, use Python 3.10 ou superior com Tcl/Tk. Na raiz de uma cópia nova, pelo PowerShell, execute um comando por vez.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe main.py --help
```

Na árvore recebida, duas falhas de coleta em `test_modelo_fluxo.py` e `test_planilha.py` interromperam a suíte. O pacote disponível é `src`. A CLI também usava o pacote antigo. O teste de migração dependia de um perfil particular. Agora ele lê `config.example.json` e grava apenas no diretório temporário de teste.

Resultado após as correções em uma exportação Git limpa no Windows, com Python 3.14.11, openpyxl 3.1.5 e pytest 9.2.0 — 15 aprovados, zero falhas e zero pulados. Os testes usam planilhas temporárias e automação simulada. A integração física com o BarTender e a impressora permanece pendente.

## Arquivos e privacidade

- `src/` contém o aplicativo. `tests/` gera exemplos sintéticos. `docs/` guarda instruções e conclusões revisadas.
- `config.example.json` é o perfil público. Mantenha os campos de modelo vazios e a impressora fictícia. Use caminhos relativos nos exemplos.
- O aplicativo procura `config.json` na raiz e resolve a planilha em relação ao perfil. O histórico fica em `impressoes.log`. Preserve as instalações existentes. Para novos dados, use `local/` e aponte o perfil para a planilha desejada.
- Mantenha documentos comerciais, marcas de clientes, modelos, capturas, credenciais, caminhos pessoais, históricos, bancos e cópias de segurança fora do conteúdo distribuído. Use `git archive` do commit revisado para gerar uma cópia pública do código.
- Revise cada caminho com `git status --short --ignored` e `git check-ignore -v -- caminho`. Adicione arquivos específicos e confira `git diff --cached` localmente. O Git aplica as regras de exclusão por nome e caminho. Revise também o conteúdo de exemplos e documentos antes de versionar.

## Coordenação das branches

| Branch | Responsabilidade proposta | Contrato atual |
| --- | --- | --- |
| `feat/bartender-data-editing` | Edição dos campos nome e código | Recebe texto de `Produto`. Preserva acentos e zeros à esquerda. Informa falha de foco ou edição ao chamador. |
| `feat/bartender-print-engine` | Diálogo, quantidade e fila em `src/automacao.py` | Valida o documento e a fila. Distingue envio possível de aprovação física. |
| `feat/print-workflow` | Sequência de lotes em `src/controle.py` e interação em `src/interface.py` | Preserva a revisão inicial configurável, a pausa entre lotes, o cancelamento e a aprovação por lote. |

A interface chama `imprimir` com produtos, configuração, controle e callback de eventos. A fábrica opcional `criar_auto` permite testar sem periféricos. A CLI em `main.py` também chama a automação diretamente. Preserve os dois pontos de entrada.

Coordene alterações em `Automacao.executar`, nos nomes dos fluxos, em `config.example.json` e nas simulações compartilhadas antes de editar esses pontos em paralelo. Em caso de envio incerto, interrompa o lote e exija conferência. Use dados fictícios nos testes e consulte as [limitações dos diagnósticos](diagnosticos.md) antes de definir seletores.
