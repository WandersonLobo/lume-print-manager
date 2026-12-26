import json
from pathlib import Path
from src.modelo import titulo_modelo, caminho_modelo
from src.configuracao import carregar
from src.controle import Controle, imprimir
from src.planilha import Produto
from test_editor_controle import AutoFake, perfil_fake


def test_titulo_modelo(tmp_path):
    p=tmp_path/'Exemplo 01.btw'; p.touch()
    assert caminho_modelo({'modelo_btw':str(p)}) == p
    assert titulo_modelo('BarTender UltraLite - [Exemplo 01.btw *]',p,'BarTender UltraLite')
    assert not titulo_modelo('BarTender UltraLite - [Outro Exemplo 01.btw]',p,'BarTender UltraLite')
    assert not titulo_modelo('Bloco de Notas - [Exemplo 01.btw]',p,'BarTender UltraLite')


def test_migracao_fluxo(tmp_path):
    config=Path(__file__).resolve().parents[1]/'config.example.json'
    c=json.loads(config.read_text(encoding='utf-8'));c.pop('versao_fluxo',None);c['pontos']={'objeto_nome':{}}
    c['fluxos']['nome']=[{'acao':'duplo_clique','ponto':'objeto_nome'}]
    p=tmp_path/'perfil.json';p.write_text(json.dumps(c),encoding='utf-8')
    atual=carregar(p)
    assert atual['pontos']=={} and atual['modelo_calibrado']==''
    assert [x['acao'] for x in atual['fluxos']['nome']]==['clique','preencher']
    assert atual['fluxos']['nome'][0]['ponto']=='campo_nome_direto'


def test_ordem_dos_lotes(tmp_path):
    chamadas=[]
    class Auto(AutoFake):
        def abrir_documento(self):chamadas.append('abrir')
        def executar(self,fluxo,valor=''):chamadas.append((fluxo,valor));super().executar(fluxo,valor)
        def aguardar_fila(self,*args):chamadas.append('fila')
    controle=Controle()
    def emitir(t,v):
        if t=='aprovacao':chamadas.append(v[0]);controle.aprovar.set()
    imprimir([Produto(2,'A','0001',2),Produto(3,'B','0002',3)],perfil_fake(tmp_path),controle,emitir,Auto,banco=tmp_path/'db')
    assert chamadas==['abrir',('nome','A'),('codigo','0001'),'revisao',('abrir_impressao',''),('quantidade','2'),'autorizar',('imprimir',''),'fila','fisica',('nome','B'),('codigo','0002'),'revisao',('abrir_impressao',''),('quantidade','3'),'autorizar',('imprimir',''),'fila','fisica']
