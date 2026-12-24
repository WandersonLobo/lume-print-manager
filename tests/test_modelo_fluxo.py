import json
from pathlib import Path
from lume.modelo import titulo_modelo, caminho_modelo
from lume.configuracao import carregar
from lume.controle import Controle, imprimir
from lume.planilha import Produto
from test_editor_controle import AutoFake, CFG


def test_titulo_modelo(tmp_path):
    p=tmp_path/'Lume 100.btw'; p.touch()
    assert caminho_modelo({'modelo_btw':str(p)}) == p
    assert titulo_modelo('ELGIN Special Edition BarTender UltraLite - [Lume 100.btw *]',p,'BarTender UltraLite')
    assert not titulo_modelo('BarTender UltraLite - [Outro Lume 100.btw]',p,'BarTender UltraLite')
    assert not titulo_modelo('Bloco de Notas - [Lume 100.btw]',p,'BarTender UltraLite')


def test_migracao_fluxo(tmp_path):
    config=Path(__file__).resolve().parents[1]/'config.json'
    c=json.loads(config.read_text(encoding='utf-8'));c.pop('versao_fluxo',None);c['pontos']={'objeto_nome':{}}
    c['fluxos']['nome']=[{'acao':'duplo_clique','ponto':'objeto_nome'}]
    p=tmp_path/'perfil.json';p.write_text(json.dumps(c),encoding='utf-8')
    atual=carregar(p)
    assert atual['pontos']=={} and atual['modelo_calibrado']==''
    assert [x['acao'] for x in atual['fluxos']['nome']]==['clique','preencher']
    assert atual['fluxos']['nome'][0]['ponto']=='campo_nome_direto'


def test_ordem_dos_lotes():
    chamadas=[]
    class Auto(AutoFake):
        def abrir_documento(self):chamadas.append('abrir')
        def executar(self,fluxo,valor=''):chamadas.append((fluxo,valor));super().executar(fluxo,valor)
        def aguardar_fila(self,*args):chamadas.append('fila')
    controle=Controle()
    def emitir(t,v):
        if t=='aprovacao':chamadas.append('aprovar');controle.aprovar.set()
    imprimir([Produto(2,'A','0001',2),Produto(3,'B','0002',3)],CFG,controle,emitir,Auto)
    assert chamadas==['abrir',('nome','A'),('codigo','0001'),('abrir_impressao',''),('quantidade','2'),('imprimir',''),'fila','aprovar',('nome','B'),('codigo','0002'),('abrir_impressao',''),('quantidade','3'),('imprimir',''),'fila','aprovar']
