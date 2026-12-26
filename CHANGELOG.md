# Changelog

Todas as alterações relevantes do **Lume Print Manager** são registradas neste arquivo.

## [2.3.0] - Em preparação (pendente de homologação física final)

### Adicionado

- Histórico durável em SQLite (`historico.sqlite3`) com recuperação segura de tentativas interrompidas (`uncertain` / `cancelled`) e mutex global entre processos.
- Aprovação explícita e independente por lote (`revisao`, `autorizar` e `fisica`), com bloqueio de reenvio automático em lotes já aprovados ou incertos (`reimpressao`).
- Cópias operacionais isoladas (`Lume-*.btw`) com verificação de integridade SHA-256 preservando o modelo original.
- Seleção de impressora na interface e seleção de modo (`legado` / `hibrido`), mantendo UIA/prévia nativa bloqueados por padrão até validação local.
- Observador Win32 de criação de trabalho no spooler (`FindFirstPrinterChangeNotification`) para detectar envios rápidos antes do esvaziamento da fila.
- Suíte de testes automatizados incluindo testes de regressão para múltiplos lotes, UI, pausa, cancelamento, erros e recuperação segura.

### Corrigido

- Remoção da espera síncrona `apos_enviar` dentro do passo `imprimir` antes do monitoramento da fila, evitando interrupção prematura após o primeiro lote em impressoras térmicas USB rápidas.
- Inclusão explícita de `win32timezone` no empacotamento (`LumePrint.spec`) e carregamento em `src/automacao.py`, evitando `ModuleNotFoundError` em `win32print.EnumJobs` ao detectar trabalhos reais no executável.
- Reorganização do empacotamento da interface Tkinter para garantir que a barra de ações e o botão de aprovação permaneçam visíveis na janela padrão (`1050x750`) e mínima (`900x650`).
- Normalização do marcador de documento alterado (`*`) no título do BarTender entre edições consecutivas.
- Proteção da edição direta do campo de nome exigindo foco no editor `RichEdit20W` e seleção integral do texto anterior.

### Limitações conhecidas (BarTender UltraLite)

- Requer instalação local prévia do ELGIN Special Edition BarTender UltraLite e do driver da impressora térmica (não distribuídos com o Lume Print Manager).
- O modo `legado` depende de resolução, zoom e geometria consistentes com a calibração; documentos homônimos não devem permanecer abertos simultaneamente.
- Seletores UIA e prévia nativa dependem de mapeamento e validação específicos de cada estação antes da habilitação em `config.json`.
