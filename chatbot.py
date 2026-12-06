"""
Chatbot do IFMS Campus Nova Andradina:
busca nos documentos (Chroma + bge-m3) -> resposta com Llama 3.2 (Ollama) -> registro no MySQL.

Pré-requisitos:
    - Ollama rodando, com os modelos:  ollama pull llama3.2:3b   e   ollama pull bge-m3
    - índice criado com indexar.py (pasta chroma_db)
    - MySQL ligado, banco chatbot_ifms criado e o módulo modulo/db.py configurado (.env)

Uso:
    python chatbot.py
"""

import re
import time
import traceback
from datetime import date

from langchain_chroma import Chroma
from langchain_ollama import ChatOllama, OllamaEmbeddings

from modulo import db

# ---------------------------------------------------------------------
# CONFIGURAÇÃO
# ---------------------------------------------------------------------
MODELO_LLM = "llama3.2:3b"
MODELO_EMBEDDINGS = "bge-m3"
PASTA_INDICE = "chroma_db"
COLECAO = "ifms"

K = 4                       # quantos trechos a busca devolve
CORTE_DISTANCIA = 0.85      # acima disso o trecho é considerado irrelevante (valor provisório)
TEMPERATURA = 0.1           # baixa: respostas mais fiéis ao contexto
NUM_CTX = 4096              # janela de contexto enviada ao modelo
MAX_TOKENS_RESPOSTA = 400

# PALIATIVO: documentos que ainda estão no índice, mas não devem ser usados nas respostas.
# Quando o índice for refeito sem eles, esta lista pode ficar vazia.
EXCLUIR_TITULOS = [
    "Plano de Desenvolvimento Institucional",
    "RA 007",
    "Termo de Convênio de Estágio",
]

PERFIS = ("aluno", "docente", "servidor", "visitante")
PERFIL_PARA_PUBLICO = {"aluno": "aluno", "docente": "servidor", "servidor": "servidor"}

MSG_NAO_ENCONTREI = ("Não encontrei essa informação nos documentos do campus. "
                     "Procure a secretaria acadêmica ou a coordenação do seu curso.")
MSG_ERRO = ("Desculpe, tive um problema técnico ao processar sua pergunta. "
            "Tente novamente em instantes.")

SYSTEM_PROMPT = """Você é o assistente virtual do IFMS Campus Nova Andradina. \
Responda em português, de forma clara e curta, usando SOMENTE as informações do CONTEXTO fornecido.

Regras:
- Se o contexto não contiver a resposta, diga que não encontrou a informação e sugira procurar a \
secretaria acadêmica ou a coordenação do curso. Nunca invente.
- Diga de qual documento tirou a informação (use o nome que aparece em "Fonte").
- Para datas do calendário, informe a data completa e a quem ela se aplica (cursos técnicos, \
graduação etc.). Se houver datas diferentes para públicos diferentes, liste todas.
- Não use informações que não estejam no contexto, mesmo que você ache que sabe a resposta.

Hoje é {hoje}."""

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]

# ---------------------------------------------------------------------
# MODELOS E ÍNDICE
# ---------------------------------------------------------------------
banco = Chroma(
    collection_name=COLECAO,
    embedding_function=OllamaEmbeddings(model=MODELO_EMBEDDINGS),
    persist_directory=PASTA_INDICE,
)
llm = ChatOllama(
    model=MODELO_LLM,
    temperature=TEMPERATURA,
    num_ctx=NUM_CTX,
    num_predict=MAX_TOKENS_RESPOSTA,
)


class ErroComponente(Exception):
    """Erro em uma etapa específica (retriever ou llm), para registrar no log."""

    def __init__(self, componente, original):
        super().__init__(str(original))
        self.componente = componente
        self.original = original


# ---------------------------------------------------------------------
# BUSCA
# ---------------------------------------------------------------------
def hoje_texto():
    d = date.today()
    return f"{d.day:02d}/{d.month:02d}/{d.year} ({DIAS[d.weekday()]})"


def detectar_ano(texto):
    """Se a pergunta cita exatamente um ano (2020 a 2039), devolve esse ano."""
    anos = set(re.findall(r"\b(20[23]\d)\b", texto))
    return int(anos.pop()) if len(anos) == 1 else None


def montar_filtro(publico=None, ano=None):
    condicoes = []
    if publico in ("aluno", "servidor"):
        condicoes.append({"publico": {"$in": [publico, "ambos"]}})
    if EXCLUIR_TITULOS:
        condicoes.append({"titulo": {"$nin": EXCLUIR_TITULOS}})
    if ano:
        # com um ano na pergunta, só entram frases do calendário daquele ano;
        # documentos e FAQ não são afetados
        condicoes.append({"$or": [
            {"tipo": {"$in": ["documento", "faq"]}},
            {"calendario": ano},
        ]})
    if not condicoes:
        return None
    return condicoes[0] if len(condicoes) == 1 else {"$and": condicoes}


def buscar(consulta, publico=None, ano=None, k=K):
    return banco.similarity_search_with_score(
        consulta, k=k, filter=montar_filtro(publico, ano)
    )


# ---------------------------------------------------------------------
# RESPOSTA
# ---------------------------------------------------------------------
def responder(pergunta, publico=None, historico=None):
    """
    pergunta: texto do usuário
    publico: 'aluno', 'servidor' ou None (sem filtro)
    historico: lista de (pergunta, resposta) anteriores desta conversa
    """
    historico = historico or []
    inicio = time.time()

    # pergunta curta de acompanhamento ("e para servidores?"): reaproveita a anterior na busca
    consulta = pergunta
    if historico and len(pergunta.split()) <= 5:
        consulta = f"{historico[-1][0]} {pergunta}"

    try:
        resultados = buscar(consulta, publico, detectar_ano(consulta))
    except Exception as e:
        raise ErroComponente("retriever", e) from e

    fontes = [{
        "titulo": d.metadata.get("titulo"),
        "tipo": d.metadata.get("tipo"),
        "distancia": round(float(dist), 3),
        "usada": dist <= CORTE_DISTANCIA,
        "trecho": d.page_content[:200],
    } for d, dist in resultados]

    relevantes = [(d, dist) for d, dist in resultados if dist <= CORTE_DISTANCIA]
    if not relevantes:
        return {"resposta": MSG_NAO_ENCONTREI, "fontes": fontes, "encontrou": False,
                "usou_llm": False, "tempo_ms": int((time.time() - inicio) * 1000)}

    contexto = "\n\n".join(
        f"[{i}] Fonte: {d.metadata.get('titulo')}\n{d.page_content}"
        for i, (d, _) in enumerate(relevantes, 1)
    )
    mensagens = [("system", SYSTEM_PROMPT.format(hoje=hoje_texto()))]
    for p, r in historico[-2:]:          # só as 2 últimas trocas, para caber no contexto
        mensagens += [("human", p), ("ai", r)]
    mensagens.append(("human", f"CONTEXTO:\n{contexto}\n\nPERGUNTA: {pergunta}"))

    try:
        resposta = llm.invoke(mensagens).content.strip()
    except Exception as e:
        raise ErroComponente("llm", e) from e

    return {"resposta": resposta, "fontes": fontes, "encontrou": True,
            "usou_llm": True, "tempo_ms": int((time.time() - inicio) * 1000)}


# ---------------------------------------------------------------------
# ATENDIMENTO (liga a resposta ao banco de dados)
# ---------------------------------------------------------------------
def atender(conversa_id, publico, pergunta, historico):
    """Salva a pergunta, responde, salva a resposta e registra erros. Nunca levanta exceção."""
    db.salvar_mensagem(conversa_id, "usuario", pergunta)
    try:
        res = responder(pergunta, publico, historico)
    except ErroComponente as e:
        db.registrar_erro(e.componente, str(e.original), conversa_id=conversa_id,
                          detalhes=traceback.format_exc())
        msg_id = db.salvar_mensagem(conversa_id, "chatbot", MSG_ERRO)
        return {"resposta": MSG_ERRO, "msg_id": msg_id, "ok": False, "titulos": []}

    msg_id = db.salvar_mensagem(
        conversa_id, "chatbot", res["resposta"],
        fontes=res["fontes"],
        tempo_resposta_ms=res["tempo_ms"],
        modelo=MODELO_LLM if res["usou_llm"] else None,
    )
    titulos = list(dict.fromkeys(f["titulo"] for f in res["fontes"] if f["usada"]))
    return {"resposta": res["resposta"], "msg_id": msg_id, "ok": True, "titulos": titulos}


# ---------------------------------------------------------------------
# CONVERSA NO TERMINAL (para testes; o front-end virá depois)
# ---------------------------------------------------------------------
AVALIACOES = {"c": "correta", "p": "parcial", "i": "incorreta"}


def iniciar_usuario():
    nome = input("Seu nome: ").strip() or "Teste"
    perfil = ""
    while perfil not in PERFIS:
        perfil = input("Perfil (aluno / docente / servidor / visitante): ").strip().lower()
    identificador = f"terminal:{nome.lower()}"
    usuario = db.buscar_usuario_por_canal(identificador)
    usuario_id = usuario["id"] if usuario else db.criar_usuario(
        nome, perfil=perfil, identificador_canal=identificador)
    return usuario_id, PERFIL_PARA_PUBLICO.get(perfil)


def main():
    usuario_id, publico = iniciar_usuario()
    conversa_id = db.abrir_conversa(usuario_id, canal="outro")
    db.mudar_status(conversa_id, "em_atendimento")

    historico, status = [], "em_atendimento"
    print("\nPode perguntar (digite 'sair' para encerrar).")
    try:
        while True:
            pergunta = input("\nVocê> ").strip()
            if pergunta.lower() in ("sair", "exit", "quit"):
                break
            if not pergunta:
                continue

            print("(buscando e gerando a resposta...)")
            r = atender(conversa_id, publico, pergunta, historico)
            print(f"\nBot> {r['resposta']}")

            if not r["ok"]:
                if status != "erro":
                    db.mudar_status(conversa_id, "erro", observacao="falha ao responder")
                    status = "erro"
                continue

            if status == "erro":
                db.mudar_status(conversa_id, "em_atendimento")
                status = "em_atendimento"
            historico.append((pergunta, r["resposta"]))
            if r["titulos"]:
                print("\nFontes consultadas: " + "; ".join(r["titulos"]))

            nota = input("\nAvalie a resposta [c=correta, p=parcial, i=incorreta, Enter=pular]: ")
            if nota.strip().lower() in AVALIACOES:
                db.avaliar_resposta(r["msg_id"], AVALIACOES[nota.strip().lower()],
                                    avaliada_por=f"usuario:{usuario_id}")
    finally:
        db.mudar_status(conversa_id, "encerrado", alterado_por="usuario")
        print("\nConversa encerrada.")


if __name__ == "__main__":
    main()