import json
import os
import traceback
from contextlib import contextmanager

import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv

load_dotenv()

# Pool de conexões (reaproveita conexões em vez de abrir uma a cada uso)
_pool = pooling.MySQLConnectionPool(
    pool_name="chatbot_pool",
    pool_size=5,
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 3306)),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME", "chatbotif"),
    charset="utf8mb4",
)


@contextmanager
def get_cursor(dictionary=True):
    """Entrega um cursor; faz commit se tudo der certo e rollback se der erro."""
    conn = _pool.get_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()  # devolve a conexão ao pool

# USUÁRIOS
def criar_usuario(nome, email=None, perfil="aluno", curso=None, identificador_canal=None):
    sql = """
        INSERT INTO usuarios (nome, email, perfil, curso, identificador_canal)
        VALUES (%s, %s, %s, %s, %s)
    """
    with get_cursor() as cur:
        cur.execute(sql, (nome, email, perfil, curso, identificador_canal))
        return cur.lastrowid


def buscar_usuario_por_canal(identificador_canal):
    with get_cursor() as cur:
        cur.execute(
            "SELECT * FROM usuarios WHERE identificador_canal = %s",
            (identificador_canal,),
        )
        return cur.fetchone()

# CONVERSAS E STATUS
def _id_status(cur, codigo):
    cur.execute("SELECT id FROM status_atendimento WHERE codigo = %s", (codigo,))
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"Status inexistente: {codigo}")
    return row["id"]


def abrir_conversa(usuario_id, canal="web"):
    with get_cursor() as cur:
        status_id = _id_status(cur, "aberto")
        cur.execute(
            "INSERT INTO conversas (usuario_id, status_id, canal) VALUES (%s, %s, %s)",
            (usuario_id, status_id, canal),
        )
        conversa_id = cur.lastrowid
        cur.execute(
            "INSERT INTO conversas_status_historico (conversa_id, status_id) VALUES (%s, %s)",
            (conversa_id, status_id),
        )
        return conversa_id


def mudar_status(conversa_id, codigo_status, alterado_por="sistema", observacao=None):
    """Atualiza o status atual e registra a mudança no histórico (na mesma transação)."""
    with get_cursor() as cur:
        status_id = _id_status(cur, codigo_status)
        encerra = codigo_status in ("resolvido", "encerrado")
        cur.execute(
            """
            UPDATE conversas
               SET status_id = %s,
                   encerrada_em = IF(%s, NOW(), encerrada_em)
             WHERE id = %s
            """,
            (status_id, encerra, conversa_id),
        )
        cur.execute(
            """
            INSERT INTO conversas_status_historico
                (conversa_id, status_id, alterado_por, observacao)
            VALUES (%s, %s, %s, %s)
            """,
            (conversa_id, status_id, alterado_por, observacao),
        )

# MENSAGENS
def salvar_mensagem(conversa_id, remetente, conteudo,
                    fontes=None, tempo_resposta_ms=None, modelo=None):
    """
    remetente: 'usuario', 'chatbot' ou 'atendente'
    fontes: lista/dict com os trechos recuperados pelo RAG (vira JSON)
    """
    sql = """
        INSERT INTO mensagens
            (conversa_id, remetente, conteudo, fontes_recuperadas, tempo_resposta_ms, modelo)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    fontes_json = json.dumps(fontes, ensure_ascii=False) if fontes is not None else None
    with get_cursor() as cur:
        cur.execute(sql, (conversa_id, remetente, conteudo, fontes_json,
                          tempo_resposta_ms, modelo))
        return cur.lastrowid


def avaliar_resposta(mensagem_id, avaliacao, avaliada_por=None):
    """avaliacao: 'correta', 'parcial' ou 'incorreta' (base da taxa de acerto)."""
    with get_cursor() as cur:
        cur.execute(
            """
            UPDATE mensagens
               SET avaliacao_resposta = %s, avaliada_por = %s, avaliada_em = NOW()
             WHERE id = %s AND remetente = 'chatbot'
            """,
            (avaliacao, avaliada_por, mensagem_id),
        )


def historico_conversa(conversa_id, limite=50):
    """Últimas mensagens em ordem cronológica (útil para dar contexto ao chatbot)."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT * FROM (
                SELECT remetente, conteudo, criado_em
                  FROM mensagens
                 WHERE conversa_id = %s
                 ORDER BY criado_em DESC
                 LIMIT %s
            ) ultimas
            ORDER BY criado_em ASC
            """,
            (conversa_id, limite),
        )
        return cur.fetchall()

# LOGS DE ERROS
def registrar_erro(componente, descricao, nivel="erro",
                   conversa_id=None, mensagem_id=None, detalhes=None):
    """Nunca deixa o próprio registro de log derrubar o chatbot."""
    try:
        with get_cursor() as cur:
            cur.execute(
                """
                INSERT INTO logs_erros
                    (conversa_id, mensagem_id, nivel, componente, descricao, detalhes)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (conversa_id, mensagem_id, nivel, componente, descricao[:500], detalhes),
            )
    except Exception as e:
        print(f"[ALERTA] Falha ao gravar log de erro: {e}")

# INDICADORES
def taxa_de_acerto():
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(avaliacao_resposta = 'correta') AS corretas
              FROM mensagens
             WHERE remetente = 'chatbot' AND avaliacao_resposta IS NOT NULL
            """
        )
        r = cur.fetchone()
        if not r["total"]:
            return None
        return round(100 * r["corretas"] / r["total"], 2)

# EXEMPLO DE USO (rode: python db.py)
if __name__ == "__main__":
    try:
        usuario_id = criar_usuario("Maria Teste", "maria@teste.com", "aluno", "Informática")
        conversa_id = abrir_conversa(usuario_id, canal="web")

        salvar_mensagem(conversa_id, "usuario", "Quando começa a matrícula?")
        mudar_status(conversa_id, "em_atendimento")

        msg_id = salvar_mensagem(
            conversa_id, "chatbot",
            "A matrícula começa conforme o calendário acadêmico.",
            fontes=[{"documento": "calendario_academico.pdf", "trecho": "..."}],
            tempo_resposta_ms=820,
            modelo="exemplo-v1",
        )
        avaliar_resposta(msg_id, "correta", avaliada_por="avaliador1")
        mudar_status(conversa_id, "resolvido")

        for m in historico_conversa(conversa_id):
            print(f"[{m['remetente']}] {m['conteudo']}")
        print("Taxa de acerto:", taxa_de_acerto(), "%")

    except Exception as e:
        registrar_erro("teste", str(e), nivel="erro", detalhes=traceback.format_exc())
        raise