"""Interface Tkinter; operações de impressão ficam em uma thread dedicada."""
import logging
import os
import queue
import threading
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from .configuracao import carregar, salvar as salvar_config
from .modelo import caminho_modelo, abrir_modelo, assinatura, copia_operacional, vincular_perfil
from .configuracao import base_aplicativo, preparar_perfil, calibrados
from .historico import consultar, exclusividade
from .editor import EditorPlanilha
from .planilha import ler_produtos
from .controle import Controle, imprimir


class Aplicativo:
    def __init__(self, root, base: Path):
        self.root, self.base = root, base
        self.config_path = base / 'config.json'
        self.cfg = carregar(self.config_path)
        self.editor = None
        self.ocupacao = False
        self.modo = tk.StringVar()
        self.impressora = tk.StringVar()
        self.previa = tk.BooleanVar()
        self.eventos = queue.Queue()
        self.controle = None
        self.worker = None
        self.calibrando = False
        self.estados = {}
        self.celula = None
        self.inicio = tk.StringVar(value='2')
        self.fim = tk.StringVar()
        self.status = tk.StringVar(value='Pronto para editar a planilha.')
        self.arquivo = tk.StringVar()
        self.resumo = tk.StringVar()
        self.modelo_info = tk.StringVar()
        self.root.title('Lume Print Manager | Gerenciador de etiquetas')
        self.root.geometry('1050x750')
        self.root.minsize(900, 650)
        style = ttk.Style(root)
        if 'clam' in style.theme_names(): style.theme_use('clam')
        style.configure('Treeview', rowheight=30, font=('Segoe UI', 10))
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'))
        style.configure('TButton', padding=(10, 7))
        self.montar()
        self.atualizar()
        root.protocol('WM_DELETE_WINDOW', self.fechar)
        root.after(100, self.processar_eventos)
        caminho = self.config_path.parent / self.cfg['planilha']
        if caminho.is_file():
            self.carregar_excel(caminho)
        else:
            self.status.set('Abra uma planilha Excel para começar.')
        def listar():
            try:
                import win32print as spool
                nomes = [p[2] for p in spool.EnumPrinters(spool.PRINTER_ENUM_LOCAL | spool.PRINTER_ENUM_CONNECTIONS)]
                self.eventos.put(('impressoras', nomes))
            except Exception:
                logging.exception('Falha ao listar impressoras')
        threading.Thread(target=listar, daemon=True).start()

    def montar(self):
        principal = ttk.Frame(self.root, padding=20)
        principal.pack(fill='both', expand=True)
        ttk.Label(principal, text='L U M E', font=('Segoe UI', 23, 'bold')).pack(anchor='w')
        ttk.Label(principal, text='Gerenciador de etiquetas • Excel + BarTender').pack(anchor='w', pady=(0,14))
        arquivo = ttk.Frame(principal)
        arquivo.pack(fill='x')
        self.editar_botoes = []
        for texto, acao in [('Abrir Excel',self.abrir),('Salvar',self.salvar),('Adicionar linha',self.adicionar),('Limpar linha',self.limpar),('Selecionar configuração',self.perfil)]:
            b=ttk.Button(arquivo,text=texto,command=acao); b.pack(side='left',padx=(0,5)); self.editar_botoes.append(b)
        ttk.Label(principal,textvariable=self.arquivo,wraplength=900).pack(anchor='w',pady=8)
        modelos = ttk.Frame(principal); modelos.pack(fill='x',pady=(0,8))
        for texto, acao in [('Selecionar modelo BTW',self.selecionar_modelo),('Abrir modelo',self.abrir_btw),('Calibrar modelo',self.calibrar_modelo),('Histórico',self.historico)]:
            b = ttk.Button(modelos,text=texto,command=acao); b.pack(side='left',padx=(0,5)); self.editar_botoes.append(b)
        ttk.Label(principal,textvariable=self.modelo_info,wraplength=900).pack(anchor='w',pady=(0,8))
        opcoes = ttk.Frame(principal)
        opcoes.pack(fill='x', pady=(0, 8))
        ttk.Label(opcoes, text='Impressora').pack(side='left')
        self.lista = ttk.Combobox(opcoes, textvariable=self.impressora, width=35, state='readonly')
        self.estrategia = ttk.Combobox(opcoes, textvariable=self.modo, values=('legado','hibrido'),
                                       width=10, state='readonly')
        for campo in (self.lista, self.estrategia):
            campo.pack(side='left', padx=6)
            campo.bind('<<ComboboxSelected>>', self.opcoes)
        self.preview = ttk.Checkbutton(opcoes, text='Prévia nativa (híbrido)',
                                       variable=self.previa, command=self.opcoes)
        self.preview.pack(side='left')
        aviso = ttk.Label(principal, textvariable=self.status, wraplength=830,
                          font=('Segoe UI',10,'bold'))
        aviso.pack(fill='x', pady=(10,0))
        # Empacotar controles inferiores antes da tabela evita ocultação de btn_aprovar em janelas menores.
        controles=ttk.Frame(principal);controles.pack(side='bottom',fill='x')
        self.btn_imprimir=ttk.Button(controles,text='Imprimir',command=self.iniciar);self.btn_imprimir.pack(side='left',padx=(0,6))
        self.btn_pausar=ttk.Button(controles,text='Pausar após lote',command=self.pausar,state='disabled');self.btn_pausar.pack(side='left',padx=(0,6))
        self.btn_cancelar=ttk.Button(controles,text='Cancelar',command=self.cancelar,state='disabled');self.btn_cancelar.pack(side='left',padx=(0,6))
        self.btn_aprovar=ttk.Button(controles,text='Aprovar',command=self.aprovar,state='disabled');self.btn_aprovar.pack(side='left')
        intervalo=ttk.LabelFrame(principal,text='Intervalo de impressão (linhas do Excel)',padding=8)
        intervalo.pack(side='bottom',fill='x',pady=9)
        ttk.Label(intervalo,text='De').pack(side='left')
        self.campo_inicio=ttk.Entry(intervalo,textvariable=self.inicio,width=8);self.campo_inicio.pack(side='left',padx=6)
        ttk.Label(intervalo,text='Até').pack(side='left')
        self.campo_fim=ttk.Entry(intervalo,textvariable=self.fim,width=8);self.campo_fim.pack(side='left',padx=6)
        ttk.Label(intervalo,text='Vazio = até a primeira linha incompleta').pack(side='left',padx=8)
        ttk.Label(principal,textvariable=self.resumo).pack(side='bottom',anchor='w')
        ttk.Label(principal,text='Duplo clique em Nome, Código ou Quantidade para editar. Enter salva a célula. Esc cancela a edição.').pack(side='bottom',anchor='w',pady=(8,3))
        area = ttk.Frame(principal)
        area.pack(fill='both',expand=True)
        self.tabela=ttk.Treeview(area,columns=('linha','nome','codigo','quantidade','estado'),show='headings',selectmode='browse',height=7)
        for col, titulo, largura, stretch in [('linha','Linha Excel',90,False),('nome','Nome do produto',340,True),('codigo','Código de barras',150,True),('quantidade','Quantidade',100,False),('estado','Status',170,True)]:
            self.tabela.heading(col,text=titulo);self.tabela.column(col,width=largura,stretch=stretch,anchor='w' if col in ('nome','estado') else 'center')
        scroll=ttk.Scrollbar(area,orient='vertical',command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=scroll.set)
        self.tabela.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y')
        self.tabela.bind('<Double-1>',self.editar_celula)
        self.tabela.tag_configure('aprovado',foreground='#137447')
        self.tabela.tag_configure('atencao',foreground='#a34e00')

    def ocupado(self):
        return self.controle is not None or self.calibrando or self.ocupacao

    def tarefa(self, trabalho, concluir):
        """Executa E/S fora do Tk e devolve o resultado pela fila existente."""
        self.ocupacao = True
        self.bloquear(True)
        self.status.set('Aguarde…')
        def executar():
            try:
                resultado = trabalho()
            except Exception as exc:
                self.eventos.put(('erro', str(exc)))
            else:
                self.eventos.put(('resultado', (concluir, resultado)))
        threading.Thread(target=executar).start()

    def opcoes(self, evento=None):
        self.terminar_edicao()
        perfil = dict(self.cfg['integracao'], modo=self.modo.get(),
                      previa={'habilitada': self.previa.get()})
        self.gravar_perfil(dict(self.cfg, integracao=perfil, impressora=self.impressora.get()))

    def gravar_perfil(self, cfg):
        try:
            salvar_config(self.config_path, cfg)
            self.cfg = cfg
            self.estados.clear()
        except Exception as exc:
            messagebox.showerror('Perfil', str(exc))
        self.atualizar()

    def historico(self):
        def mostrar(linhas):
            janela = tk.Toplevel(self.root)
            janela.title('Histórico • envios incertos primeiro • UTC')
            texto = tk.Text(janela, width=110, wrap='word')
            texto.pack(fill='both', expand=True)
            texto.tag_configure('uncertain', foreground='#b03800')
            for r in linhas:
                texto.insert('end', f"{r['atualizado']} • {r['status']} • linha {r['linha']} • "
                             f"{r['nome']} / {r['codigo']} × {r['quantidade']} • {r['impressora']}\n"
                             f"{r['planilha']} • {r['modelo']}\nTentativa {r['id']} • "
                             f"{r['erro'] or ''}\n\n", r['status'])
            texto.configure(state='disabled')
        self.tarefa(consultar, mostrar)

    def atualizar(self):
        for iid in self.tabela.get_children(): self.tabela.delete(iid)
        for i, vals in enumerate(self.editor.linhas if self.editor else [],2):
            estado=self.estados.get(i,'Pendente')
            tag='aprovado' if estado=='Aprovado' else 'atencao' if estado=='Conferir envio' else ''
            self.tabela.insert('', 'end', iid=str(i), values=(i,*(v if v is not None else '' for v in vals),estado),tags=(tag,))
        self.impressora.set(self.cfg['impressora'])
        self.modo.set(self.cfg['integracao']['modo'])
        self.previa.set(self.cfg['integracao']['previa']['habilitada'])
        if self.editor:
            self.arquivo.set(f'{self.editor.caminho.name} • {self.config_path.name} • {self.cfg["impressora"]}' + (' • alterações não salvas' if self.editor.alterado else ''))
        else:
            self.arquivo.set('Nenhuma planilha aberta')
        modelo = self.cfg.get('modelo_btw') or 'Nenhum modelo selecionado'
        calibrado = bool(self.cfg.get('pontos') and self.cfg.get('modelo_calibrado') == modelo)
        estado = 'Calibrado' if calibrado else 'Calibração necessária'
        if not calibrados(self.cfg):
            estado = 'UIA sem coordenadas'
        revisao = 'Prévia nativa' if self.modo.get() == 'hibrido' and self.previa.get() else 'Conferência manual'
        self.modelo_info.set(f'Modelo: {modelo} • {estado} • {revisao}')
        self.resumo.set(f'{len(self.editor.linhas) if self.editor else 0} linha(s) na tabela • mantenha os zeros à esquerda no código.')

    def editar_celula(self,event):
        if self.ocupado(): return
        self.terminar_edicao()
        iid=self.tabela.identify_row(event.y); col=self.tabela.identify_column(event.x)
        if not iid or col not in ('#2','#3','#4'): return
        coluna=int(col[1:])-2
        x,y,w,h=self.tabela.bbox(iid,col)
        entrada=ttk.Entry(self.tabela)
        valor=self.editor.linhas[int(iid)-2][coluna]
        entrada.insert(0,'' if valor is None else str(valor));entrada.place(x=x,y=y,width=w,height=h)
        self.celula=(entrada,int(iid),coluna)
        entrada.focus_set();entrada.select_range(0,'end')
        entrada.bind('<Return>',lambda e:self.terminar_edicao())
        entrada.bind('<Escape>',lambda e:self.terminar_edicao(False))
        entrada.bind('<FocusOut>',lambda e:self.terminar_edicao())

    def terminar_edicao(self,salvar=True):
        if self.celula is None:return
        e,r,c=self.celula;self.celula=None
        texto=e.get();e.destroy()
        if salvar:
            antes=self.editor.linhas[r-2]
            self.editor.editar(r,c,texto)
            if antes!=self.editor.linhas[r-2]:self.estados.pop(r,None)
        self.atualizar()
        if self.tabela.exists(str(r)):self.tabela.selection_set(str(r));self.tabela.see(str(r))

    def salvar(self, depois=None):
        self.terminar_edicao()
        if not self.editor:
            return
        def salvo(_):
            self.atualizar()
            self.status.set('Planilha salva.')
            if depois:
                depois()
        self.tarefa(self.editor.salvar, salvo)

    def confirmar_alteracoes(self, depois):
        self.terminar_edicao()
        if self.editor and self.editor.alterado:
            resposta = messagebox.askyesnocancel('Alterações','Salvar as alterações antes de continuar?')
            if resposta is None:
                return
            if resposta:
                self.salvar(depois)
                return
        depois()

    def carregar_excel(self, caminho):
        def usar(novo):
            if self.editor:
                self.editor.fechar()
            self.editor = novo
            self.estados.clear()
            self.atualizar()
        self.tarefa(lambda: EditorPlanilha(caminho, self.cfg), usar)

    def abrir(self):
        def escolher():
            caminho = filedialog.askopenfilename(filetypes=[('Excel','*.xlsx')],
                initialdir=self.editor.caminho.parent if self.editor else self.base)
            if caminho:
                self.carregar_excel(Path(caminho))
        self.confirmar_alteracoes(escolher)

    def perfil(self):
        self.terminar_edicao()
        caminho=filedialog.askopenfilename(filetypes=[('Configuração JSON','*.json')],initialdir=self.config_path.parent)
        if not caminho:return
        try:
            cfg=carregar(Path(caminho))
            if self.editor and (cfg['aba']!=self.cfg['aba'] or cfg['colunas']!=self.cfg['colunas']):
                raise ValueError('Use um perfil com os mesmos campos da planilha aberta.')
            self.cfg=cfg;self.config_path=Path(caminho)
            self.estados.clear()
            self.atualizar()
            self.status.set('Configuração selecionada. Confira o modelo e a calibração.')
        except Exception as e:messagebox.showerror('Configuração inválida',str(e))

    def selecionar_modelo(self):
        self.terminar_edicao()
        caminho = filedialog.askopenfilename(filetypes=[('Modelo BarTender','*.btw')])
        if not caminho:
            return
        def selecionar():
            novo = dict(self.cfg, modelo_btw=str(Path(caminho).resolve()))
            digest = assinatura(caminho_modelo(novo))
            if (novo['modelo_btw'] != self.cfg.get('modelo_btw')
                    or novo.get('modelo_sha256', digest) != digest):
                novo.update(pontos={}, modelo_calibrado='', resolucao_calibrada=[])
            novo['modelo_sha256'] = digest
            return novo
        self.tarefa(selecionar, self.gravar_perfil)

    def abrir_btw(self):
        def abrir():
            with exclusividade():
                modelo = caminho_modelo(self.cfg)
                copia = copia_operacional(modelo, assinatura(modelo))
                abrir_modelo(dict(self.cfg, modelo_btw=str(copia)))
        self.tarefa(abrir, lambda _: self.status.set('Cópia aberta. Feche sem salvar antes de imprimir.'))

    def calibrar_modelo(self):
        self.terminar_edicao()
        try:
            caminho_modelo(self.cfg)
            salvar_config(self.config_path,self.cfg)
            cmd = [sys.executable]
            if not getattr(sys, 'frozen', False):
                cmd.append(str(self.base/'main.py'))
            processo = subprocess.Popen(cmd + ['--config', str(self.config_path), '--calibrar'], creationflags=subprocess.CREATE_NEW_CONSOLE,
                env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1') if getattr(sys, 'frozen', False) else None)
        except Exception as e:
            messagebox.showerror('Calibração',str(e)); return
        self.calibrando = True
        self.bloquear(True)
        self.btn_pausar.configure(state='disabled'); self.btn_cancelar.configure(state='disabled')
        self.status.set('Calibração em andamento. Siga o terminal; F9 cancela.')
        def verificar():
            if processo.poll() is None:
                self.root.after(250, verificar); return
            self.calibrando = False
            self.bloquear(False)
            try:
                self.cfg = carregar(self.config_path)
                self.atualizar()
                self.status.set('Calibração concluída. Feche a impressão do BarTender sem imprimir.' if processo.returncode == 0 else 'Calibração interrompida. Confira o terminal.')
            except Exception as e:
                messagebox.showerror('Calibração',str(e))
        self.root.after(250, verificar)

    def adicionar(self):
        if not self.editor:return
        self.terminar_edicao();r=self.editor.adicionar();self.atualizar();self.tabela.selection_set(str(r));self.tabela.see(str(r))

    def limpar(self):
        self.terminar_edicao();sel=self.tabela.selection()
        if sel and messagebox.askyesno('Limpar linha','Limpar os três campos? A numeração das demais linhas será preservada.'):
            r=int(sel[0]);self.editor.limpar(r);self.estados.pop(r,None);self.atualizar()

    def bloquear(self, ativo):
        estado='disabled' if ativo else 'normal'
        for w in [*self.editar_botoes,self.campo_inicio,self.campo_fim,self.btn_imprimir]:w.configure(state=estado)
        for campo in (self.lista, self.estrategia):
            campo.configure(state='disabled' if ativo else 'readonly')
        self.preview.configure(state=estado)
        for w in (self.btn_pausar,self.btn_cancelar):
            w.configure(state='normal' if self.controle else 'disabled')
        self.btn_aprovar.configure(state='disabled')
        self.btn_pausar.configure(text='Pausar após lote')

    def iniciar(self):
        if self.ocupado():return
        self.terminar_edicao()
        if not self.editor:
            messagebox.showerror('Impressão', 'Abra uma planilha.')
            return
        try:
            inicio = int(self.inicio.get())
            fim = int(self.fim.get()) if self.fim.get().strip() else None
        except ValueError:
            messagebox.showerror('Intervalo', 'Informe números inteiros.')
            return
        cfg = dict(self.cfg, planilha=str(self.editor.caminho.resolve()))

        def ler():
            if self.editor.alterado:
                self.editor.salvar()
            produtos, motivo = ler_produtos(self.editor.caminho, cfg['aba'], cfg['colunas'],
                                            inicio, fim, cfg['max_copias_por_produto'])
            if not produtos:
                raise ValueError(motivo)
            vincular_perfil(self.cfg, self.config_path)
            cfg.update(self.cfg, planilha=str(self.editor.caminho.resolve()))
            return produtos, motivo, caminho_modelo(cfg)

        def confirmar(resultado):
            self.atualizar()
            produtos, motivo, modelo = resultado
            total = sum(p.quantidade for p in produtos)
            if not messagebox.askyesno('Confirmar impressão',
                    f'{len(produtos)} produtos / {total} etiquetas. {motivo}\n'
                    f'{modelo.name} • {cfg["impressora"]}\nVerifique recursos externos e feche outros documentos.'):
                return
            self.controle = Controle()
            self.bloquear(True)
            self.worker = threading.Thread(target=imprimir,
                args=(produtos, cfg, self.controle, lambda t,v: self.eventos.put((t,v))))
            self.root.iconify()
            self.worker.start()
        self.tarefa(ler, confirmar)

    def pausar(self):
        if not self.controle:return
        if self.controle.pausar.is_set():
            self.root.iconify();self.controle.pausar.clear();self.btn_pausar.configure(text='Pausar após lote');self.status.set('Retomada solicitada. Aguarde a próxima instrução.')
        else:
            self.controle.pausar.set();self.btn_pausar.configure(text='Retomar');self.status.set('Pausa solicitada: o lote atual precisa ser concluído e aprovado.')

    def cancelar(self):
        if self.controle:
            self.controle.cancelar.set();self.btn_cancelar.configure(state='disabled');self.btn_aprovar.configure(state='disabled');self.btn_pausar.configure(state='disabled');self.status.set('Cancelando próximos envios. Confira eventuais etiquetas já enviadas.')

    def aprovar(self):
        if self.controle and str(self.btn_aprovar['state'])!='disabled':
            if self.etapa == 'reimpressao' and not messagebox.askyesno(
                    'Reimpressão intencional', self.status.get(), default='no'):
                self.cancelar()
                return
            self.btn_aprovar.configure(state='disabled')
            if self.etapa != 'fisica' or not self.controle.pausar.is_set(): self.root.iconify()
            self.controle.aprovar.set()

    def processar_eventos(self):
        try:
            while True:
                tipo,valor=self.eventos.get_nowait()
                if tipo == 'impressoras':
                    self.lista.configure(values=valor)
                elif tipo in ('resultado', 'erro'):
                    self.ocupacao = False
                    self.bloquear(False)
                    self.status.set('Pronto.')
                    if tipo == 'erro':
                        self.atualizar()
                        messagebox.showerror('Operação interrompida', valor)
                    else:
                        concluir, resultado = valor
                        concluir(resultado)
                elif tipo=='estado':self.status.set(valor)
                elif tipo=='linha':
                    r, estado = valor
                    self.estados[r] = estado
                    iid = str(r)
                    if self.tabela.exists(iid):
                        tag = 'aprovado' if estado == 'Aprovado' else 'atencao' if estado == 'Conferir envio' else ''
                        self.tabela.set(iid, 'estado', estado)
                        self.tabela.item(iid, tags=(tag,))
                        self.tabela.selection_set(iid)
                        self.tabela.see(iid)
                elif tipo=='aprovacao':
                    self.etapa, msg = valor
                    self.status.set(msg)
                    self.btn_aprovar.configure(text={'revisao':'Conferi os dados', 'autorizar':'Autorizar envio',
                        'reimpressao':'Reimprimir lote', 'fisica':'Aprovar saída física'}[self.etapa])
                    if self.controle and not self.controle.cancelar.is_set():self.btn_aprovar.configure(state='normal')
                    # Neste ponto a thread está bloqueada aguardando aprovação.
                    self.root.deiconify();self.root.lift();self.root.update_idletasks();self.root.bell()
                elif tipo=='fim':
                    self.controle=None;self.bloquear(False);self.status.set(valor);self.root.deiconify();self.root.lift();self.root.bell()
        except queue.Empty:pass
        self.root.after(100,self.processar_eventos)

    def fechar(self):
        if self.ocupacao:return
        if self.calibrando:
            messagebox.showinfo('Calibração','Finalize ou cancele com F9 no terminal antes de fechar.');return
        if self.ocupado():
            if messagebox.askyesno('Impressão em andamento','Cancelar novos envios? Após a interrupção, feche novamente.'):
                self.cancelar()
            return
        def encerrar():
            if self.editor:
                self.editor.fechar()
            self.root.destroy()
        self.confirmar_alteracoes(encerrar)


def main():
    base = base_aplicativo()
    preparar_perfil(base)
    logging.basicConfig(filename=base/'impressoes.log',encoding='utf-8',level=logging.INFO,format='%(asctime)s | %(levelname)s | %(message)s')
    root=tk.Tk()
    try:Aplicativo(root,base)
    except Exception as e:messagebox.showerror('Erro ao abrir',str(e));root.destroy();return
    root.mainloop()

if __name__=='__main__':main()
