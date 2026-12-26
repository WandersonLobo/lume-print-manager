# Homologação física do Lume Print Manager 2.3.0

Execute este roteiro em estação controlada, com o operador responsável pela impressora e uma cópia descartável do BTW. A suíte automatizada e a simulação não comprovam impressão física nem os controles internos do BarTender. Registre data, estação, versão, SHA-256 do executável, modelo de teste, impressora, evidências e resultado de cada passo fora do repositório.

## Preparação sem envio

1. Abra o aplicativo e confirme que a CLI (`--help`) e a interface gráfica iniciam sem erro. Não inicie um lote.
2. Selecione uma **cópia de teste** do modelo BTW. Guarde o hash e os bytes do original antes do teste. Confirme que a cópia operacional é distinta.
3. Abra a cópia e compare layout, fontes, imagens, vínculos e simbologia com o modelo original. Pare se algum recurso mudar.
4. Importe uma planilha sintética com dois produtos distintos. Use pelo menos um código textual iniciado por `000`. Confira linhas, nome, código e quantidade.
5. Calibre a cópia para a mesma resolução, DPI, zoom e geometria da operação. Feche qualquer diálogo sem clicar em Imprimir.
6. Edite o nome do primeiro produto e confira o texto e os acentos no BarTender.
7. Edite o código de barras e confirme o valor visual e a simbologia.
8. Confira que todos os zeros à esquerda continuam presentes e que a edição de um campo não alterou o outro.
9. Abra a prévia nativa somente se os seletores locais estiverem comprovados; confirme o estado de prévia e o retorno ao mesmo documento. Caso contrário, use conferência manual e registre a limitação.
10. Confira a impressora selecionada no aplicativo e no diálogo do BarTender. Divergência bloqueia o teste.
11. Configure uma cópia. Leia novamente a quantidade no diálogo. Valor ilegível ou divergente bloqueia o teste.

## Envio físico controlado — autorização do operador obrigatória

12. **Pode resultar em impressão:** antes de abrir o diálogo, o operador confirma que a impressora está preparada e autoriza especificamente o teste de um lote. A abertura de diálogo não validada pode enviar diretamente. Mantenha `abertura_validada: false` para UIA até comprovação local de abertura sem envio.
13. **Envia uma etiqueta:** confira documento, nome, código, impressora e quantidade no diálogo. Autorize o lote no Lume somente após essa conferência. Nunca clique em Imprimir diretamente no BarTender. Registre o identificador da tentativa.
14. Conte e confira fisicamente a única etiqueta: texto, layout, impressão completa e correspondência com o lote.
15. Leia o código de barras com leitor e compare o texto lido, inclusive zeros iniciais, com a planilha.
16. **Aprovação posterior:** use “Aprovar saída física” apenas depois da conferência. Fila vazia ou trabalho que desapareceu não substituem essa etapa.
17. **Envia mais etiquetas:** prepare dois lotes diferentes, um de cada vez. Exija revisão, autorização e aprovação física separadas. Confira que a autorização do primeiro não libera o segundo.
18. Teste pausa entre lotes e cancelamento antes do envio de um lote seguinte. Confirme que não houve comando final adicional. Cancelar após possível envio exige reconciliação.
19. Simule uma interrupção controlada e confira a recuperação de tentativas incertas no histórico. **Uma reimpressão pode gerar duplicidade:** reconcilie fila e material físico; autorize explicitamente a nova tentativa apenas se necessária. Não repita automaticamente.
20. Feche a cópia operacional sem salvar. Compare o hash e os bytes do BTW original com o registro inicial.

## Critérios de aprovação e parada

Aprovar somente se cada campo, documento, impressora, quantidade, etiqueta física, leitura do código e registro do histórico corresponderem ao lote autorizado; o BTW original permanecer idêntico; pausa, cancelamento e bloqueio de duplicidade funcionarem; e cada ação de envio depender de autorização específica. Registre evidência dos controles e seletores UIA/Win32 antes de habilitá-los no perfil operacional.

Interrompa imediatamente diante de foco ou documento incerto, diálogo ambíguo, seletor sem evidência, prévia sem retorno confirmado, divergência de dados ou impressora, falha de persistência, fila inesperada, envio ou quantidade incertos, etiqueta defeituosa, ação repetida, alteração do BTW original ou qualquer impressão sem autorização. Isole o equipamento e reconcilie o histórico, a fila e a saída física antes de outra tentativa. Não declare prontidão para produção enquanto houver item pendente.
