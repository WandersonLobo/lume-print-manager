# Integração de impressão do Lume Print Manager 2.3

O pacote `src.integracao_impressao` mantém o BarTender responsável pelo BTW e pela prévia. A etapa 02 entrega o motor isolado. A CLI, a interface e o orquestrador da baseline continuam usando o código anterior até a integração.

## Contrato da etapa 03

Use o mesmo contexto mutável por sessão, em uma única thread de automação. Ele deve dispor de `cfg`, `hwnd`, `pid`, `checkpoint()`, `esperar(segundos)`, `janela_ativa()`, `verificar_foco(ponto=None)`, `armar()` e `executar_legado(fluxo, valor="")`. Os atributos privados da tentativa e da prévia são transitórios. Não os grave no perfil. O pacote aceita os módulos `gui`, `spool` e `pg` da automação existente e usa importação tardia de Pywin32 quando necessário.

Na baseline, `Automacao.executar` contém o executor calibrado e ainda falta `executar_legado`. Ao integrar, preserve o executor original sob esse nome e direcione apenas os três fluxos de impressão ao novo pacote. Encaminhar o executor legado de volta ao despachante causaria recursão. A escolha do modo global permanece com a integração. O motor lê apenas o modo interno.

| Função pública | Momento de uso |
| --- | --- |
| `exigir_fila_vazia(auto)` | Antes de preparar o lote e antes de registrar a intenção de envio. O motor repete a verificação antes da ação final. |
| `abrir_previa(auto)` | Com o documento armado, após editar os dados e antes do diálogo de impressão. |
| `fechar_previa(auto)` | Após revisão humana, com a prévia novamente em foco. Aguarda retorno ao mesmo documento e chama `armar()`. |
| `executar_impressao(auto, fluxo, valor="")` | Em sequência, `abrir_impressao`, `quantidade` com decimal positivo dentro do limite do perfil e `imprimir` após autorização. |
| `aguardar_fila(auto, quantidade, enviado_em)` | Após o comando final. Obtenha `enviado_em` com `time.monotonic()` imediatamente antes de chamar o passo `imprimir`. |

O motor compara HWND, PID, nome do modelo, título armado e proprietário da janela auxiliar. A identificação por título herda a limitação de arquivos homônimos da baseline. A etapa 03 deve manter a revisão de nome e código, a autorização do lote, o registro persistente da intenção antes do comando final e a aprovação física antes do próximo lote.

### Conferência no modo calibrado

O padrão sem `integracao.impressao.modo` é `calibrado`. O perfil v3 deve preservar Ctrl+P, clique em `campo_quantidade` seguido de preenchimento e um clique em `botao_imprimir`. São permitidas esperas adicionais. O executor legado mantém calibração, proteção de foco e verificação de pontos cobertos. A impressora é selecionada ou conferida pelo operador nesse modo.

Não há leitura automática dos valores calibrados. O contrato compartilhado não contém um evento para a aprovação desses campos. O módulo oferece a função auxiliar abaixo sem alterar as cinco assinaturas públicas. A etapa 03 deve chamá-la **somente depois de aprovação humana explícita do lote corrente**, entre `quantidade` e `imprimir`, com o diálogo de volta ao primeiro plano.

```python
from src.integracao_impressao.dialogo import confirmar_conferencia

confirmar_conferencia(
    auto,
    documento=modelo_conferido,
    impressora=impressora_conferida,
    quantidade=copias_conferidas,
)
```

Os argumentos devem corresponder ao caminho de `modelo_btw`, ao nome da impressora e à quantidade em inteiro. Não derive a aprovação de um valor salvo no perfil ou da revisão anterior à abertura do diálogo. Sem aprovação, `imprimir` levanta `ConferenciaNecessaria` e consome a tentativa. Uma divergência também interrompe o fluxo. Para desistir antes do envio em UIA, o auxiliar `src.integracao_impressao.dialogo.cancelar_dialogo(auto)` aciona o controle próprio e verifica o retorno. Em modo calibrado, o operador fecha o diálogo. O cancelamento cooperativo interrompe ações e esperas sem clicar em outros controles.

## Perfil UIA e prévia

Pywin32 atende à fila e à identificação das janelas. Para UIA e prévia nativa, disponibilize `pywinauto==0.6.9`, dependência opcional descrita em [diagnósticos](diagnosticos.md). O modo calibrado usa o PyAutoGUI já presente no executor legado. Não há dependência de um renderizador adicional.

Os [diagnósticos da etapa 00](diagnosticos.md) identificaram a barra principal e os botões externos. Ainda faltam provas das ações e dos controles internos. Nenhum seletor real acompanha o pacote. O perfil abaixo mantém a abertura UIA bloqueada.

```json
{
  "integracao": {
    "modo": "legado",
    "impressao": {
      "modo": "calibrado",
      "abertura_validada": false,
      "seletores": {}
    },
    "previa": {"habilitada": true},
    "timeout_controle": 10
  }
}
```

`abertura_validada` é uma opção local do adaptador UIA. Só use `true` e modo interno `uia` após confirmar em ambiente controlado que a ação abre o diálogo sem emitir etiquetas. O reconhecimento do botão da barra não basta. Em `integracao.impressao.seletores`, cada entrada exige `control_type` e pelo menos um de `title` ou `auto_id`, com comparação exata. Use apenas valores estáveis verificados localmente. Os tipos abaixo descrevem o que o adaptador suporta. A presença desses tipos na edição ELGIN ainda precisa de validação.

| Chave | Tipo suportado e evidência requerida |
| --- | --- |
| `abrir_impressao` | Button na janela principal, com ação de abertura validada. |
| `janela_impressao` | Window única, ativa e vinculada ao documento. |
| `impressora` | ComboBox com seleção e leitura do nome exato. |
| `quantidade` | Edit com escrita e leitura das cópias. |
| `imprimir`, `cancelar` | Dois Button distintos no diálogo, com ações verificadas. |
| `abrir_previa`, `fechar_previa` | Button exclusivos para entrar e sair da prévia nativa. |
| `estado_previa` | Indicador visível exclusivo do estado de prévia, com tipo observado localmente. |

O adaptador usa [controles UIA do Pywinauto](https://pywinauto.readthedocs.io/en/latest/code/pywinauto.controls.uia_controls.html) na janela identificada. Lê impressora e quantidade após o preenchimento e novamente antes da ação final. Se a configuração mudar, os controles forem ambíguos ou os valores não puderem ser confirmados, interrompa. Não alterne para o legado na mesma tentativa.

A prévia depende de UIA mesmo quando a impressão é calibrada. O indicador deve aparecer depois da abertura e desaparecer no fechamento. Se houver janela auxiliar, ela deve deixar de estar visível. Um retorno incerto bloqueia o contexto. A etapa 03 pode oferecer revisão visual manual após resolver o estado da janela. Nunca prossiga presumindo que o documento correto voltou ao primeiro plano.

## Fila e resultados incertos

A consulta abre e fecha o handle a cada amostra, inclusive em erro. Verifica [estado da impressora](https://learn.microsoft.com/en-us/windows/win32/printdocs/printer-info-2) e [estado dos trabalhos](https://learn.microsoft.com/en-us/windows/win32/printdocs/job-info-1). Não cancela ou purga trabalhos. A partir da fila vazia, registra os JobIds observados. Um único ID é candidato ao lote. Outra aplicação pode ter enviado o trabalho entre consultas. Um nome BTW claramente divergente, IDs múltiplos, ausência de ID ou trabalho que sumiu antes de ser identificado tornam o resultado incerto.

A janela mínima é `apos_enviar + quantidade * segundos_por_etiqueta`. O prazo a partir de `enviado_em` usa o maior entre `limite_fila` e a janela mínima mais cinco segundos, como na baseline. A consulta respeita `intervalo_fila`, checkpoints e o fail-safe quando disponível. `timeout_controle` rege a espera por transições gráficas. Os prazos monotônicos são cooperativos e não interrompem chamadas nativas bloqueadas pelo driver ou provedor UIA.

A tentativa é consumida antes do acionamento final. Abertura sem confirmação, falha após início do comando ou observação inconclusiva da fila levantam `EnvioIncerto`. O timeout da fila também é `TimeoutError`. Exceções de cancelamento após o possível envio ficam encadeadas como causa. A etapa 03 deve marcar o lote para conferência, inclusive se o erro ocorrer na abertura antes do registro de envio. Não repetir, trocar de adaptador ou avançar automaticamente. Fila vazia não comprova saída física. A ausência de trabalho observado também não descarta envio.

## Validação pendente

1. Validar em ambiente isolado sem saída física o comportamento dos botões, a propriedade das janelas e a estabilidade dos seletores, inclusive o texto corrompido da prévia. Manter capturas privadas fora do Git.
2. Confirmar leitura e escrita de impressora e quantidade, retorno da prévia, cancelamento sem envio e comportamento diante de alteração do foco, com BTW descartável e dados sintéticos.
3. Depois da integração e de autorização específica para impressão física, conferir um lote controlado na Elgin L42 Pro Full, os JobIds, os tempos do driver, a quantidade e a aprovação física. Nenhuma dessas validações foi executada na etapa 02.

Os testes `tests/test_integracao_impressao*.py` injetam janelas, relógio e fila simulados. As regressões pertinentes estão em `tests/test_modelo_fluxo.py` e `tests/test_editor_controle.py`.
