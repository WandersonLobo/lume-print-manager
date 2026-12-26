# Edição de dados do BarTender

A etapa 03 deve chamar `src.integracao_dados.executar_dados(auto, fluxo, valor)` depois de abrir e armar o documento. Passe `nome` ou `codigo` e o texto original de Produto. O retorno é `None`. Propague cancelamentos e interrompa o lote em qualquer erro. Uma exceção pode ocorrer depois da escrita. Confira o documento antes de qualquer nova tentativa.

A base ainda chama a sequência calibrada por `Automacao.executar`. A etapa 03 deve expor essa sequência em `auto.executar_legado(fluxo, valor)` sem redirecioná-la novamente para a integração. Preserve a validação dos pontos e o retorno à janela principal. O adaptador exige o HWND e o PID armados, chama `verificar_foco()` e aplica `titulo_modelo` ao nome completo do BTW. Como o título pode omitir o caminho, evite abrir modelos homônimos.

## Perfil inicial

```json
{
  "integracao": {
    "modo": "legado",
    "edicao": {
      "nome": "calibrado",
      "codigo": "calibrado",
      "seletores": {}
    },
    "timeout_controle": 10
  }
}
```

Perfis antigos sem a seção e o modo global `legado` usam a sequência existente. Em `hibrido`, defina cada campo como `calibrado` ou `uia`. O calibrado delega uma vez e verifica o retorno ao documento. Não há confirmação do valor pelo legado.

## Mapeamento em modo uia

Instale a dependência opcional `pywinauto==0.6.9` indicada em [diagnósticos](diagnosticos.md). Configure um objeto em `edicao.seletores.nome` ou `edicao.seletores.codigo` somente com evidência reproduzível para o modelo ativo.

| Backend do seletor | Critérios exatos | Acesso |
| --- | --- | --- |
| `uia` (padrão) | `control_type` igual a `Edit` e pelo menos um entre `title` (nome acessível estável) e `auto_id` (Automation ID). `class_name` opcional. | ValuePattern gravável, Runtime ID e CurrentValue |
| `win32` (explícito) | `class_name` e `control_id` inteiro positivo estável | Edit nativo gravável, HWND e text_block |

Priorize UIA. Se o mapeamento só for possível em Win32, defina `backend` como `win32` no seletor antes da execução. Não há troca automática. Use o mesmo backend e pelo menos um critério comum com valores distintos quando houver dois seletores. Remova mapeamentos obsoletos. Não use o conteúdo editável como nome acessível. A correspondência entre seletor e função do objeto precisa de validação humana.

A busca abrange descendentes da janela principal armada da classe `BartendWindowClass` no mesmo processo. Ausência, invisibilidade e desabilitação permitem espera até o limite em segundos. O prazo é cooperativo e não interrompe uma chamada síncrona bloqueada pelo Windows. Ambiguidade interrompe imediatamente. Após escrever uma vez, o adaptador exige o mesmo controle e leitura literal idêntica. A confirmação vale para o campo e não comprova persistência no BTW ou atualização da etiqueta.

## Validação pendente

1. Siga [diagnósticos](diagnosticos.md) com modelo descartável e dados fictícios. Repita as capturas de ambos os backends com valores diferentes. Mantenha as saídas privadas em `local/`.
2. Verifique se cada campo está exposto diretamente na janela principal. O botão observado `Editar dados` não comprova acesso aos campos. Não há abertura automática de diálogos ou seleção de objetos gráficos. Mantenha o fluxo calibrado quando depender de propriedades modais ou faltar um seletor comprovado.
3. Sem imprimir, confira acentos, zeros iniciais, troca de produto, atualização visual e preservação da simbologia original. Confirme que editar um campo mantém o outro intacto.
4. Em ambiente controlado, valide perda de foco, cancelamento e retorno do legado. Confira que o orquestrador interrompe o lote sem repetir a escrita em caso de erro.

Para executar as simulações e a regressão do modelo, use `python -m pytest -q tests/test_integracao_dados.py tests/test_modelo_fluxo.py`.
