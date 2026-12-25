"""Interface Tkinter; operações de impressão ficam em uma thread dedicada."""
import logging
import queue
import threading
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from .configuracao import carregar, salvar as salvar_config
from .modelo import caminho_modelo, abrir_modelo
from .editor import EditorPlanilha
from .planilha import ler_produtos
from .controle import Controle, imprimir


class Aplicativo:
    def __init__(self, root, base: Path):
        self.root, self.base = root, base
        self.config_path = base / 'config.json'
        self.cfg = carregar(self.config_path)
        self.editor = EditorPlanilha(self.config_path.parent / self.cfg['planilha'], self.cfg)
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
        self.root.geometry('1000x650')
        self.root.minsize(780, 510)
        style = ttk.Style(root)
        if 'clam' in style.theme_names(): style.theme_use('clam')
        style.configure('Treeview', rowheight=30, font=('Segoe UI', 10))
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'))
        style.configure('TButton', padding=(10, 7))
        self.montar()
        self.atualizar()
        root.protocol('WM_DELETE_WINDOW', self.fechar)
        root.after(100, self.processar_eventos)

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
        for texto, acao in [('Selecionar modelo BTW',self.selecionar_modelo),('Abrir modelo',self.abrir_btw),('Calibrar modelo',self.calibrar_modelo)]:
            b = ttk.Button(modelos,text=texto,command=acao); b.pack(side='left',padx=(0,5)); self.editar_botoes.append(b)
        ttk.Label(principal,textvariable=self.modelo_info,wraplength=900).pack(anchor='w',pady=(0,8))
        area = ttk.Frame(principal)
        area.pack(fill='both',expand=True)
        self.tabela=ttk.Treeview(area,columns=('linha','nome','codigo','quantidade','estado'),show='headings',selectmode='browse')
        for col, titulo, largura, stretch in [('linha','Linha Excel',90,False),('nome','Nome do produto',340,True),('codigo','Código de barras',150,True),('quantidade','Quantidade',100,False),('estado','Status',170,True)]:
            self.tabela.heading(col,text=titulo);self.tabela.column(col,width=largura,stretch=stretch,anchor='w' if col in ('nome','estado') else 'center')
        scroll=ttk.Scrollbar(area,orient='vertical',command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=scroll.set)
        self.tabela.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y')
        self.tabela.bind('<Double-1>',self.editar_celula)
        self.tabela.tag_configure('aprovado',foreground='#137447')
        self.tabela.tag_configure('atencao',foreground='#a34e00')
        ttk.Label(principal,text='Duplo clique em Nome, Código ou Quantidade para editar. Enter salva a célula. Esc cancela a edição.').pack(anchor='w',pady=(8,3))
        ttk.Label(principal,textvariable=self.resumo).pack(anchor='w')
        intervalo=ttk.LabelFrame(principal,text='Intervalo de impressão (linhas do Excel)',padding=8)
        intervalo.pack(fill='x',pady=9)
        ttk.Label(intervalo,text='De').pack(side='left')
        self.campo_inicio=ttk.Entry(intervalo,textvariable=self.inicio,width=8);self.campo_inicio.pack(side='left',padx=6)
        ttk.Label(intervalo,text='Até').pack(side='left')
        self.campo_fim=ttk.Entry(intervalo,textvariable=self.fim,width=8);self.campo_fim.pack(side='left',padx=6)
        ttk.Label(intervalo,text='Vazio = até a primeira linha incompleta').pack(side='left',padx=8)
        controles=ttk.Frame(principal);controles.pack(fill='x')
        self.btn_imprimir=ttk.Button(controles,text='Imprimir',command=self.iniciar);self.btn_imprimir.pack(side='left',padx=(0,6))
        self.btn_pausar=ttk.Button(controles,text='Pausar após lote',command=self.pausar,state='disabled');self.btn_pausar.pack(side='left',padx=(0,6))
        self.btn_cancelar=ttk.Button(controles,text='Cancelar',command=self.cancelar,state='disabled');self.btn_cancelar.pack(side='left',padx=(0,6))
        self.btn_aprovar=ttk.Button(controles,text='Aprovar',command=self.aprovar,state='disabled');self.btn_aprovar.pack(side='left')
        ttk.Label(principal,textvariable=self.status,wraplength=920,font=('Segoe UI',10,'bold')).pack(fill='x',pady=(10,0))

    def ocupado(self):
        return self.controle is not None or self.calibrando

    def atualizar(self):
        for iid in self.tabela.get_children(): self.tabela.delete(iid)
        for i, vals in enumerate(self.editor.linhas,2):
            estado=self.estados.get(i,'Pendente')
            tag='aprovado' if estado=='Aprovado' else 'atencao' if estado=='Conferir envio' else ''
            self.tabela.insert('', 'end', iid=str(i), values=(i,*(v if v is not None else '' for v in vals),estado),tags=(tag,))
        self.arquivo.set(f'{self.editor.caminho.name} • {self.config_path.name} • {self.cfg["impressora"]}' + (' • alterações não salvas' if self.editor.alterado else ''))
        modelo = self.cfg.get('modelo_btw') or 'Nenhum modelo selecionado'
        calibrado = bool(self.cfg.get('pontos') and self.cfg.get('modelo_calibrado') == modelo)
        self.modelo_info.set(f'Modelo: {modelo} • ' + ('Calibrado' if calibrado else 'Calibração necessária'))
        self.resumo.set(f'{len(self.editor.linhas)} linha(s) na tabela • mantenha os zeros à esquerda no código.')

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

    def salvar(self):
        self.terminar_edicao()
        try:self.editor.salvar();self.atualizar();self.status.set('Planilha salva.');return True
        except Exception as e:messagebox.showerror('Não foi possível salvar',f'{e}\nFeche o arquivo no Excel, se estiver aberto.');return False

    def confirmar_alteracoes(self):
        self.terminar_edicao()
        if not self.editor.alterado:return True
        resposta=messagebox.askyesnocancel('Alterações','Salvar as alterações antes de continuar?')
        return False if resposta is None else self.salvar() if resposta else True

    def abrir(self):
        if not self.confirmar_alteracoes():return
        caminho=filedialog.askopenfilename(filetypes=[('Excel','*.xlsx')],initialdir=self.editor.caminho.parent)
        if caminho:
            try:
                novo=EditorPlanilha(Path(caminho),self.cfg);self.editor.fechar();self.editor=novo;self.estados.clear();self.atualizar()
            except Exception as e:messagebox.showerror('Planilha inválida',str(e))

    def perfil(self):
        self.terminar_edicao()
        caminho=filedialog.askopenfilename(filetypes=[('Configuração JSON','*.json')],initialdir=self.config_path.parent)
        if not caminho:return
        try:
            cfg=carregar(Path(caminho))
            if cfg['aba']!=self.cfg['aba'] or cfg['colunas']!=self.cfg['colunas']:
                raise ValueError('Use um perfil com os mesmos campos da planilha aberta.')
            self.cfg=cfg;self.config_path=Path(caminho);self.atualizar()
            self.status.set('Configuração selecionada. Confira o modelo e a calibração.')
        except Exception as e:messagebox.showerror('Configuração inválida',str(e))

    def selecionar_modelo(self):
        self.terminar_edicao()
        caminho = filedialog.askopenfilename(filetypes=[('Modelo BarTender','*.btw')])
        if not caminho:
            return
        try:
            novo = dict(self.cfg)
            novo['modelo_btw'] = str(Path(caminho).resolve())
            if novo['modelo_btw'] != self.cfg.get('modelo_btw'):
                novo['pontos'] = {}
                novo['modelo_calibrado'] = ''
            caminho_modelo(novo)
            salvar_config(self.config_path, novo)
            self.cfg = novo
            self.atualizar()
            self.status.set('Modelo selecionado. Calibre antes de imprimir, se necessário.')
        except Exception as e:
            messagebox.showerror('Modelo inválido', str(e))

    def abrir_btw(self):
        try:
            abrir_modelo(self.cfg)
        except Exception as e:
            messagebox.showerror('Não foi possível abrir o modelo',str(e))

    def calibrar_modelo(self):
        self.terminar_edicao()
        try:
            caminho_modelo(self.cfg)
            salvar_config(self.config_path,self.cfg)
            processo = subprocess.Popen([sys.executable, str(self.base/'main.py'), '--config', str(self.config_path), '--calibrar'], creationflags=subprocess.CREATE_NEW_CONSOLE)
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
        self.terminar_edicao();r=self.editor.adicionar();self.atualizar();self.tabela.selection_set(str(r));self.tabela.see(str(r))

    def limpar(self):
        self.terminar_edicao();sel=self.tabela.selection()
        if sel and messagebox.askyesno('Limpar linha','Limpar os três campos? A numeração das demais linhas será preservada.'):
            r=int(sel[0]);self.editor.limpar(r);self.estados.pop(r,None);self.atualizar()

    def bloquear(self, ativo):
        estado='disabled' if ativo else 'normal'
        for w in [*self.editar_botoes,self.campo_inicio,self.campo_fim,self.btn_imprimir]:w.configure(state=estado)
        for w in (self.btn_pausar,self.btn_cancelar):w.configure(state='normal' if ativo else 'disabled')
        self.btn_aprovar.configure(state='disabled')
        self.btn_pausar.configure(text='Pausar após lote')

    def iniciar(self):
        if self.ocupado():return
        if not self.salvar():return
        try:
            inicio=int(self.inicio.get());fim=int(self.fim.get()) if self.fim.get().strip() else None
            produtos,motivo=ler_produtos(self.editor.caminho,self.cfg['aba'],self.cfg['colunas'],inicio,fim,self.cfg['max_copias_por_produto'])
            if not produtos:raise ValueError(motivo)
            modelo = caminho_modelo(self.cfg)
            if not self.cfg['pontos'] or self.cfg.get('modelo_calibrado') != str(modelo):raise ValueError('Calibre o modelo selecionado antes de imprimir.')
        except Exception as e:messagebox.showerror('Não foi possível iniciar',str(e));return
        total=sum(p.quantidade for p in produtos)
        ja=[p.linha for p in produtos if self.estados.get(p.linha) in ('Aprovado','Conferir envio')]
        aviso=f'\nAtenção: linhas já aprovadas ou com envio incerto: {ja}. Verifique antes de reimprimir.' if ja else ''
        if not messagebox.askyesno('Confirmar impressão',f'{len(produtos)} produtos / {total} etiquetas.\n{motivo}{aviso}\n\nModelo: {modelo.name}. Confira a impressora e que a fila está vazia. O sistema abrirá o BarTender automaticamente.'):return
        self.controle=Controle();self.bloquear(True)
        self.worker=threading.Thread(target=imprimir,args=(produtos,self.cfg,self.controle,lambda t,v:self.eventos.put((t,v))),daemon=False)
        self.root.iconify()
        self.worker.start()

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
            self.btn_aprovar.configure(state='disabled')
            if not self.controle.pausar.is_set(): self.root.iconify()
            self.controle.aprovar.set()

    def processar_eventos(self):
        try:
            while True:
                tipo,valor=self.eventos.get_nowait()
                if tipo=='estado':self.status.set(valor)
                elif tipo=='linha':
                    r,estado=valor;self.estados[r]=estado;self.atualizar();self.tabela.selection_set(str(r));self.tabela.see(str(r))
                elif tipo=='aprovacao':
                    etapa,msg=valor;self.status.set(msg)
                    if self.controle and not self.controle.cancelar.is_set():self.btn_aprovar.configure(state='normal')
                    # Neste ponto a thread está bloqueada aguardando aprovação.
                    self.root.deiconify();self.root.lift();self.root.bell()
                elif tipo=='fim':
                    self.controle=None;self.bloquear(False);self.status.set(valor);self.root.deiconify();self.root.lift();self.root.bell()
        except queue.Empty:pass
        self.root.after(100,self.processar_eventos)

    def fechar(self):
        if self.calibrando:
            messagebox.showinfo('Calibração','Finalize ou cancele com F9 no terminal antes de fechar.');return
        if self.ocupado():
            if messagebox.askyesno('Impressão em andamento','Cancelar novos envios? Após a interrupção, feche novamente.'):
                self.cancelar()
            return
        if self.confirmar_alteracoes():self.editor.fechar();self.root.destroy()


def main():
    base=Path(__file__).resolve().parent.parent
    logging.basicConfig(filename=base/'impressoes.log',encoding='utf-8',level=logging.INFO,format='%(asctime)s | %(levelname)s | %(message)s')
    root=tk.Tk()
    try:Aplicativo(root,base)
    except Exception as e:messagebox.showerror('Erro ao abrir',str(e));root.destroy();return
    root.mainloop()

if __name__=='__main__':main()
