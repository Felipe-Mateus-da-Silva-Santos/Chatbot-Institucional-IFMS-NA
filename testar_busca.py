"""
Testa a busca no índice (sem o modelo de linguagem), para ver se os trechos certos aparecem.

Uso (depois de rodar indexar.py):
    python testar_busca.py

Distância menor = trecho mais parecido com a pergunta.
"""

from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings

COLECAO = "ifms"
PASTA_INDICE = "chroma_db"
MODELO_EMBEDDINGS = "bge-m3"

banco = Chroma(
    collection_name=COLECAO,
    embedding_function=OllamaEmbeddings(model=MODELO_EMBEDDINGS),
    persist_directory=PASTA_INDICE,
)


def buscar(pergunta, publico=None, k=4):
    """Devolve (trecho, distância). 'ambos' sempre entra, qualquer que seja o filtro."""
    filtro = None
    if publico in ("aluno", "servidor"):
        filtro = {"publico": {"$in": [publico, "ambos"]}}
    return banco.similarity_search_with_score(pergunta, k=k, filter=filtro)


if __name__ == "__main__":
    print("Digite a pergunta (vazio ou 'sair' encerra).")
    while True:
        entrada = input("\nPergunta> ").strip()
        if entrada.lower() in ("", "sair", "exit"):
            break

        publico = None
        for p in ("aluno", "servidor"):
            if entrada.lower().startswith(p + ":"):
                publico, entrada = p, entrada[len(p) + 1:].strip()

        for doc, dist in buscar(entrada, publico):
            m = doc.metadata
            print(f"\n[{dist:.3f}] {m.get('titulo')} "
                  f"(tipo: {m.get('tipo')}, público: {m.get('publico')})")
            print("   " + doc.page_content[:350].replace("\n", " "))