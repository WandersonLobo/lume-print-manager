import threading
from openpyxl import Workbook, load_workbook
from src.editor import EditorPlanilha
from src.controle import Controle, imprimir
from src.planilha import Produto, ler_produtos

CFG={'aba':'Produtos','colunas':{'nome':'Nome','codigo':'Codigo_Barras','quantidade':'Quantidade'},'tempos':{'retorno_ao_programa':1},'revisar_primeiro':False}

def test_editor(tmp_path):
    p=tmp_path/'dados.xlsx'; w=Workbook();s=w.active;s.title='Produtos';s.append(list(CFG['colunas'].values()));s.append(['A','0001',1]);s.append([None,None,None]);s.append(['B','0002',2]);w.save(p)
    e=EditorPlanilha(p,CFG);assert len(e.linhas)==3
    e.editar(2,1,'0000250');e.editar(2,0,'=Texto literal');e.editar(2,2,'4');e.salvar();e.fechar()
    w=load_workbook(p);s=w.active;assert s['B2'].value=='0000250' and s['A2'].data_type=='s';assert s['C2'].value==4;assert s['A4'].value=='B';w.close()
    produtos,motivo=ler_produtos(p,'Produtos',CFG['colunas'],2,None,500);assert len(produtos)==1 and 'linha 3' in motivo

def perfil_fake(tmp_path):
    modelo = tmp_path / 'teste.btw'
    modelo.write_bytes(b'fake')
    return dict(CFG, modelo_btw=str(modelo), planilha=str(tmp_path/'teste.xlsx'),
                max_copias_por_produto=500, impressora='Fake')


class AutoFake:
    def preparar_validacao(self):return 1
    def revalidar(self, estado):assert estado == 1
    def __init__(self, cfg):
        self.enviados = 0
        self.cfg = cfg
        self.modelo = cfg.get('modelo_btw', '')
    def exigir_fila_vazia(self):pass
    def armar(self):pass
    def abrir_documento(self):pass
    def executar(self,fluxo,valor=''):
        self.checkpoint()
        if fluxo=='imprimir':self.enviados+=1
    def aguardar_fila(self,*args):pass


def test_aprovacao_e_pausa(tmp_path):
    controle=Controle();eventos=[];pausado=threading.Event();auto=AutoFake(CFG)
    def emitir(t,v):
        eventos.append((t,v))
        if t=='aprovacao':
            if auto.enviados==1:controle.pausar.set()
            controle.aprovar.set()
        if t=='estado' and v.startswith('Pausado'):pausado.set()
    thread=threading.Thread(target=imprimir,args=([Produto(2,'A','01',1),Produto(3,'B','02',1)],perfil_fake(tmp_path),controle,emitir,lambda _:auto),kwargs={'banco':tmp_path/'db'},daemon=True)
    thread.start()
    try:
        assert pausado.wait(2);assert auto.enviados==1
        controle.pausar.clear();thread.join(2);assert auto.enviados==2 and not thread.is_alive()
    finally:controle.cancelar.set();thread.join(2)


def test_cancelar_sem_proximo_envio(tmp_path):
    controle=Controle();auto=AutoFake(CFG);eventos=[]
    def emitir(t,v):
        eventos.append((t,v))
        if t=='aprovacao':
            if v[0]=='fisica':controle.cancelar.set()
            else:controle.aprovar.set()
    imprimir([Produto(2,'A','01',1),Produto(3,'B','02',1)],perfil_fake(tmp_path),controle,emitir,lambda _:auto,banco=tmp_path/'db')
    assert auto.enviados==1 and ('linha',(2,'Conferir envio')) in eventos
