"""
Baixa os documentos do site do IFMS, converte para texto e gera o manifesto.csv.

Instalação:
    pip install requests beautifulsoup4 pypdf

Uso:
    python baixar_documentos.py --descobrir   # lista as subpáginas de Documentos Institucionais
    python baixar_documentos.py               # baixa tudo que está em PAGINAS

Resultado:
    conhecimento/<categoria>/   PDFs (ou páginas) baixados + um .txt de cada um
    manifesto.csv               uma linha por documento (revise as colunas
                                publico, versao e situacao antes de usar no RAG)
"""

import csv
import hashlib
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

BASE = "https://www.ifms.edu.br"
DESTINO = Path("conhecimento")
MANIFESTO = Path("manifesto.csv")
PAUSA = 1.0  # segundos entre requisições, para não sobrecarregar o site
HEADERS = {"User-Agent": "Mozilla/5.0 (projeto academico - chatbot IFMS Nova Andradina)"}

# categoria -> página que lista os documentos
PAGINAS = {
    "regulamentos": BASE + "/centrais-de-conteudo/documentos-institucionais/regulamentos",
    "estatuto_regimentos": BASE + "/acesso-a-informacao/institucional/estatuto-e-regimentos",
    "calendarios": BASE + "/centrais-de-conteudo/documentos-institucionais/calendarios",
    "boletim-obras": BASE + "/centrais-de-conteudo/documentos-institucionais/boletim-de-obras",
    "diretrizes": BASE + "/centrais-de-conteudo/documentos-institucionais/diretrizes",
    "formularios-requerimentos": BASE + "/centrais-de-conteudo/documentos-institucionais/formularios-e-requerimentos",
    "instrucoes-normativas-servico": BASE + "/centrais-de-conteudo/documentos-institucionais/instrucoes-normativas-e-de-servico",
    "legislacao-atos-normativos": BASE + "/centrais-de-conteudo/documentos-institucionais/legislacao_e_atos_normativos",
    "manuais-guias-catalogos": BASE + "/centrais-de-conteudo/documentos-institucionais/manuais-guias-catalogos",
    "planos": BASE + "/centrais-de-conteudo/documentos-institucionais/planos",
    "politicas": BASE + "/centrais-de-conteudo/documentos-institucionais/politicas",
    "projetos-pedagogicos": BASE + "/centrais-de-conteudo/documentos-institucionais/programas",
    "relatorios-de-auditoria": BASE + "/centrais-de-conteudo/documentos-institucionais/relatorios-de-auditoria",
    "relatorios-avaliacao-curso": BASE + "/centrais-de-conteudo/documentos-institucionais/relatorios-de-avaliacao-de-cursos",
    "relatorio-comissoes": BASE + "/centrais-de-conteudo/documentos-institucionais/relatorios-de-comissoes/relatorios-de-comissoes",
    "relatorio-gestao": BASE + "/centrais-de-conteudo/documentos-institucionais/relatorios-de-gestao",
    "resolucoes": BASE + "/centrais-de-conteudo/documentos-institucionais/resolucoes",      
}
# Para incluir PPCs, resoluções, formulários etc., rode --descobrir, copie a URL
# da subpágina e adicione uma linha nova aqui em cima.

# Só aceita links que contenham este trecho (calendários: apenas Nova Andradina)
FILTROS = {"calendarios": "/na-"}

# Categorias cujo PDF é só baixado, sem converter para texto
# (o texto do calendário sai fora de ordem; montar a tabela à mão)
SEM_TEXTO = ("calendarios",)

COLUNAS = ["titulo", "area", "publico", "versao", "url", "situacao",
           "arquivo", "arquivo_txt", "observacao"]

RE_VERSAO = re.compile(r"(?:Resolu[çc][ãa]o|Res\.)[^0-9]{0,15}\d{1,3}/\d{4}", re.I)


def slug(texto):
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:80] or "documento"


def limpar(texto):
    return " ".join(texto.split())


def baixar(url):
    time.sleep(PAUSA)
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r


def pdf_para_texto(caminho):
    leitor = PdfReader(str(caminho))
    return "\n".join((p.extract_text() or "") for p in leitor.pages).strip()


def html_para_texto(html):
    sopa = BeautifulSoup(html, "html.parser")
    for tag in sopa(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    return re.sub(r"\n{3,}", "\n\n", sopa.get_text("\n")).strip()


def inferir_publico(area):
    """Palpite inicial a partir do título da seção. Revise no CSV."""
    a = area.lower()
    if any(k in a for k in ("gestão de pessoas", "gestao de pessoas",
                            "administração", "administracao")):
        return "servidor"
    if any(k in a for k in ("ensino", "extensão", "extensao", "pesquisa", "estudant")):
        return "aluno"
    return "ambos"


def coletar_links(url_pagina, filtro=None):
    """Lista os PDFs (e subpáginas) encontrados em uma página."""
    sopa = BeautifulSoup(baixar(url_pagina).text, "html.parser")
    caminho_pagina = urlparse(url_pagina).path.rstrip("/")
    achados, vistos = [], set()

    for a in sopa.find_all("a", href=True):
        url = urljoin(url_pagina, a["href"]).split("#")[0]
        caminho = urlparse(url).path
        eh_pdf = caminho.lower().endswith(".pdf")
        eh_subpagina = caminho.startswith(caminho_pagina + "/")
        if not (eh_pdf or eh_subpagina) or url in vistos:
            continue
        if filtro and filtro not in url:
            continue
        vistos.add(url)

        contexto = limpar(a.parent.get_text(" ")) if a.parent else ""
        titulo = limpar(a.get_text(" ")) or Path(caminho).stem
        secao = a.find_previous(["h2", "h3", "h4"])
        achados.append({
            "titulo": titulo,
            "url": url,
            "area": limpar(secao.get_text(" ")) if secao else "",
            "contexto": contexto,
        })
    return achados


def processar(categoria, item):
    obs = []
    pasta = DESTINO / categoria
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{slug(item['titulo'])}-{hashlib.md5(item['url'].encode()).hexdigest()[:6]}"
    versao = RE_VERSAO.search(item["contexto"])
    registro = {
        "titulo": item["titulo"],
        "area": item["area"],
        "publico": inferir_publico(item["area"]),
        "versao": limpar(versao.group(0)) if versao else "",
        "url": item["url"],
        "situacao": "revogado" if "revogad" in item["contexto"].lower() else "vigente",
        "arquivo": "",
        "arquivo_txt": "",
    }

    try:
        r = baixar(item["url"])
        tipo = r.headers.get("Content-Type", "").lower()
        if "pdf" in tipo or item["url"].lower().endswith(".pdf"):
            arq = pasta / f"{nome}.pdf"
            arq.write_bytes(r.content)
            registro["arquivo"] = str(arq)
            if categoria in SEM_TEXTO:
                obs.append("calendário: montar tabela manualmente")
                texto = ""
            else:
                texto = pdf_para_texto(arq)
                if len(texto) < 200:
                    obs.append("pouco texto: pode ser PDF escaneado (precisa de OCR)")
                    texto = ""
        else:
            arq = pasta / f"{nome}.html"
            arq.write_text(r.text, encoding="utf-8")
            registro["arquivo"] = str(arq)
            texto = html_para_texto(r.text)
            obs.append("era uma página HTML, não um PDF")

        if texto:
            arq_txt = pasta / f"{nome}.txt"
            arq_txt.write_text(texto, encoding="utf-8")
            registro["arquivo_txt"] = str(arq_txt)
    except Exception as e:  # um documento com problema não pode parar os demais
        obs.append(f"erro: {e}")

    registro["observacao"] = "; ".join(obs)
    return registro


def descobrir():
    """Mostra as subpáginas de Documentos Institucionais (PPCs, resoluções etc.)."""
    url = BASE + "/centrais-de-conteudo/documentos-institucionais"
    sopa = BeautifulSoup(baixar(url).text, "html.parser")
    achados = {}
    for a in sopa.find_all("a", href=True):
        link = urljoin(url, a["href"]).split("#")[0]
        if "/documentos-institucionais/" in link and not link.lower().endswith(".pdf"):
            achados[link] = limpar(a.get_text(" "))
    for link, nome in sorted(achados.items()):
        print(f"{nome or '(sem nome)'}\n    {link}")


def main():
    if "--descobrir" in sys.argv:
        descobrir()
        return

    registros, urls_vistas = [], set()
    for categoria, url_pagina in PAGINAS.items():
        print(f"\n== {categoria} ==")
        try:
            itens = coletar_links(url_pagina, FILTROS.get(categoria))
        except Exception as e:
            print(f"  não consegui abrir a página: {e}")
            continue
        for item in itens:
            if item["url"] in urls_vistas:  # a mesma URL pode aparecer em duas listas
                continue
            urls_vistas.add(item["url"])
            print(f"  baixando: {item['titulo'][:70]}")
            registros.append(processar(categoria, item))

    if MANIFESTO.exists():  # não perder edições manuais da versão anterior
        MANIFESTO.replace("manifesto_anterior.csv")
    with open(MANIFESTO, "w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUNAS)
        escritor.writeheader()
        escritor.writerows(registros)

    com_obs = sum(1 for r in registros if r["observacao"])
    print(f"\nPronto: {len(registros)} documentos em {MANIFESTO} "
          f"({com_obs} com observações para revisar).")


if __name__ == "__main__":
    main()
