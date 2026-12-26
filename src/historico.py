"""Registro durável por tentativa e exclusão entre processos."""
from contextlib import contextmanager
from pathlib import Path
import os
import sqlite3
from typing import Iterator
from uuid import uuid4

from .configuracao import dados_locais
from .planilha import Produto


@contextmanager
def exclusividade() -> Iterator[None]:
    """Mantém a exclusão até o fim da conferência, inclusive em outras sessões."""
    if os.name == 'nt':
        import win32api
        import win32event
        import winerror
        mutex = win32event.CreateMutex(None, False, r'Global\LumePrintManager.Workflow')
        try:
            if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
                raise RuntimeError('Outra operação Lume está em andamento.')
            yield
        finally:
            mutex.Close()
    else:
        import fcntl
        import tempfile
        with (Path(tempfile.gettempdir()) / 'lume-workflow.lock').open('a') as arquivo:
            try:
                fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError('Outra operação Lume está em andamento.') from exc
            yield


@contextmanager
def historico(caminho: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Abre o banco e recupera tentativas somente sob exclusão do chamador."""
    caminho = caminho or dados_locais() / 'historico.sqlite3'
    caminho.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(caminho)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA synchronous=FULL')
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS tentativas (
                id TEXT PRIMARY KEY, execucao TEXT NOT NULL, planilha TEXT NOT NULL,
                linha INTEGER, nome TEXT, codigo TEXT, quantidade INTEGER,
                modelo TEXT, impressora TEXT, modo TEXT, anterior TEXT,
                inicio TEXT DEFAULT CURRENT_TIMESTAMP, atualizado TEXT DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'pending', erro TEXT)""")
            db.execute("""UPDATE tentativas SET status=CASE WHEN status IN
                ('opening_dialog','sending','awaiting_physical_confirmation') THEN 'uncertain' ELSE 'cancelled' END,
                erro='Execução interrompida', atualizado=CURRENT_TIMESTAMP
                WHERE status IN ('pending','preparing','awaiting_authorization',
                                 'opening_dialog','sending','awaiting_physical_confirmation')""")
        yield db
    finally:
        db.close()


def iniciar(db: sqlite3.Connection, execucao: str, planilha: str, p: Produto,
            modelo: str, impressora: str, modo: str) -> tuple[str, sqlite3.Row | None]:
    """Vincula a nova tentativa ao último envio possível do mesmo lote."""
    chave = (planilha, p.linha, p.nome, p.codigo, p.quantidade, modelo, impressora.casefold())
    anterior = db.execute("""SELECT id,status,atualizado FROM tentativas
        WHERE planilha=? AND linha=? AND nome=? AND codigo=? AND quantidade=?
        AND modelo=? AND impressora=? AND status IN ('approved','uncertain')
        ORDER BY rowid DESC LIMIT 1""", chave).fetchone()
    tentativa = uuid4().hex
    with db:
        db.execute("""INSERT INTO tentativas
            (id,execucao,planilha,linha,nome,codigo,quantidade,modelo,impressora,modo,anterior)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (tentativa, execucao, *chave, modo, anterior['id'] if anterior else None))
    return tentativa, anterior


def registrar(db: sqlite3.Connection, tentativa: str, status: str, erro: str | None = None) -> None:
    """Retorna apenas após o commit. Uma intenção ausente impede o clique."""
    with db:
        resultado = db.execute("""UPDATE tentativas SET status=?,erro=?,atualizado=CURRENT_TIMESTAMP
            WHERE id=? AND status NOT IN ('approved','failed','cancelled','uncertain')""",
            (status, erro, tentativa))
        if resultado.rowcount != 1:
            raise RuntimeError('Tentativa ausente ou já encerrada.')


def consultar() -> list[sqlite3.Row]:
    with exclusividade(), historico() as db:
        return db.execute("""SELECT * FROM tentativas ORDER BY status='uncertain' DESC,
                           rowid DESC""").fetchall()
