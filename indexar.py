"""
Cria o índice de busca (banco vetorial) do chatbot.

Pré-requisitos:
    ollama pull bge-m3
    pip install langchain-ollama langchain-chroma chromadb langchain-text-splitters langchain-core

Uso:
    python indexar.py

O que entra no índice:
    1. documentos do manifesto.csv com situacao = vigente
    2. calendario_frases.jsonl (frases do calendário 2026 e 2027)

O índice é refeito do zero a cada execução (a pasta chroma_db é recriada).
"""

import csv
import io
import json
import shutil
import sys
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

MANIFESTO = Path("manifesto.csv")
CALENDARIO_JSONL = Path("calendario_frases.jsonl")
FAQ_CSV = Path("faq.csv")
PASTA_INDICE = Path("chroma_db")
COLECAO = "ifms"
MODELO_EMBEDDINGS = "bge-m3"
TAM_CHUNK = 1000       # caracteres por trecho
SOBREPOSICAO = 150     # caracteres repetidos entre trechos vizinhos
LOTE = 32              # quantos trechos enviar por vez ao Ollama
PUBLICOS_VALIDOS = {"aluno", "servidor", "ambos"}


def ler_csv(caminho):
    """Lê CSV em UTF-8 ou Windows-1252, com separador vírgula ou ponto e vírgula."""
    texto = None
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            texto = caminho.read_text(encoding=codificacao)
            break
        except UnicodeDecodeError:
            continue
    if not texto:
        return []
    primeira = texto.splitlines()[0]
    sep = ";" if primeira.count(";") > primeira.count(",") else ","
    return list(csv.DictReader(io.StringIO(texto), delimiter=sep))


def publico_valido(valor):
    valor = (valor or "").strip().lower()
    return valor if valor in PUBLICOS_VALIDOS else "ambos"


def docs_do_manifesto():
    divisor = RecursiveCharacterTextSplitter(
        chunk_size=TAM_CHUNK, chunk_overlap=SOBREPOSICAO
    )
    docs, ignorados = [], []
    for linha in ler_csv(MANIFESTO):
        titulo = (linha.get("titulo") or "").strip()
        situacao = (linha.get("situacao") or "").strip().lower()
        arquivo = (linha.get("arquivo") or "").lower()
        txt = (linha.get("arquivo_txt") or "").strip()

        if "calendarios" in arquivo:
            continue  # o calendário entra pelas frases do calendario_frases.jsonl
        if situacao != "vigente":
            ignorados.append((titulo, f"situação: {situacao or 'vazia'}"))
            continue
        if not txt or not Path(txt).exists():
            ignorados.append((titulo, "sem arquivo de texto"))
            continue

        texto = Path(txt).read_text(encoding="utf-8")
        base = {
            "tipo": "documento",
            "titulo": titulo,
            "area": (linha.get("area") or "").strip(),
            "publico": publico_valido(linha.get("publico")),
            "versao": (linha.get("versao") or "").strip(),
            "url": (linha.get("url") or "").strip(),
        }
        for i, parte in enumerate(divisor.split_text(texto)):
            # o título vai dentro do trecho para ajudar a busca
            docs.append(Document(
                page_content=f"Documento: {titulo}\n\n{parte}",
                metadata={**base, "chunk": i},
            ))
    return docs, ignorados


def docs_do_calendario():
    docs = []
    if not CALENDARIO_JSONL.exists():
        print(f"  (aviso) {CALENDARIO_JSONL} não encontrado: calendário fora do índice")
        return docs
    for linha in CALENDARIO_JSONL.read_text(encoding="utf-8").splitlines():
        if not linha.strip():
            continue
        reg = json.loads(linha)
        meta = dict(reg["metadata"])
        meta["titulo"] = f"Calendário Acadêmico {meta['calendario']}"
        meta["id_registro"] = reg["id"]
        docs.append(Document(page_content=reg["texto"], metadata=meta))
    return docs


def docs_do_faq():
    docs = []
    if not FAQ_CSV.exists():
        return docs
    for linha in ler_csv(FAQ_CSV):
        pergunta = (linha.get("pergunta") or "").strip()
        resposta = (linha.get("resposta") or "").strip()
        if not pergunta or not resposta:
            continue
        docs.append(Document(
            page_content=f"Pergunta frequente: {pergunta}\nResposta: {resposta}",
            metadata={
                "tipo": "faq",
                "titulo": "FAQ",
                "categoria": (linha.get("categoria") or "").strip(),
                "publico": publico_valido(linha.get("publico")),
            },
        ))
    return docs


def main():
    if not MANIFESTO.exists():
        sys.exit(f"Não achei {MANIFESTO}. Rode este script na pasta Chatbot.")

    if PASTA_INDICE.exists():
        try:
            shutil.rmtree(PASTA_INDICE)
        except PermissionError:
            sys.exit("Feche outros programas que usam a pasta chroma_db e tente de novo.")

    print("Lendo documentos...")
    docs_doc, ignorados = docs_do_manifesto()
    docs_cal = docs_do_calendario()
    docs_faq = docs_do_faq()
    todos = docs_doc + docs_cal + docs_faq

    print(f"  trechos de documentos: {len(docs_doc)}")
    print(f"  frases do calendário:  {len(docs_cal)}")
    print(f"  itens do FAQ:          {len(docs_faq)}")
    print(f"  TOTAL a indexar:       {len(todos)}")
    if ignorados:
        print(f"\nIgnorados ({len(ignorados)}):")
        for titulo, motivo in ignorados:
            print(f"  - {titulo[:70]} ({motivo})")
    if not todos:
        sys.exit("Nada para indexar.")

    print("\nGerando embeddings (pode levar vários minutos)...")
    banco = Chroma(
        collection_name=COLECAO,
        embedding_function=OllamaEmbeddings(model=MODELO_EMBEDDINGS),
        persist_directory=str(PASTA_INDICE),
    )
    for i in range(0, len(todos), LOTE):
        banco.add_documents(todos[i:i + LOTE])
        print(f"  {min(i + LOTE, len(todos))}/{len(todos)}")

    print(f"\nPronto. Índice salvo em {PASTA_INDICE}/. Teste com: python testar_busca.py")


if __name__ == "__main__":
    main()