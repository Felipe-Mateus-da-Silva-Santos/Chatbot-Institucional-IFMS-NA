# Chatbot Institucional IFMS – Campus Nova Andradina

Protótipo de chatbot de apoio acadêmico que responde dúvidas sobre calendário, regulamentos e procedimentos do campus a partir de documentos institucionais oficiais. Usa **RAG** (Geração Aumentada por Recuperação) com modelos abertos executados **localmente**, e registra conversas, fontes consultadas, avaliações e erros em **MySQL**.

> **Status:** em desenvolvimento. O que está descrito nas seções "Visão geral" a "Como usar" está implementado e foi testado. Os itens planejados estão na seção [Trabalhos futuros](#trabalhos-futuros).

## Sumário

- [Visão geral](#visão-geral)
- [Arquitetura](#arquitetura)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Requisitos](#requisitos)
- [Instalação e configuração](#instalação-e-configuração)
- [Como usar](#como-usar)
- [Banco de dados](#banco-de-dados)
- [Avaliação e resultados preliminares](#avaliação-e-resultados-preliminares)
- [Limitações conhecidas](#limitações-conhecidas)
- [Trabalhos futuros](#trabalhos-futuros)
- [Privacidade e segurança](#privacidade-e-segurança)
- [Contexto do projeto](#contexto-do-projeto)

## Visão geral

- **Problema:** informações como calendário acadêmico, matrícula e regulamentos estão dispersas em documentos institucionais, o que dificulta o acesso dos estudantes e sobrecarrega os setores de atendimento.
- **Solução:** um chatbot que recupera trechos dos documentos oficiais e gera a resposta usando **somente** esse contexto, indicando as fontes consultadas. Quando não encontra trechos suficientemente relevantes, informa que não encontrou a resposta, sem chamar o modelo de linguagem.
- **Público:** estudantes e servidores (docentes e técnico-administrativos). O perfil informado no início da conversa filtra os documentos: aluno vê documentos de aluno e de público geral; servidor e docente veem os de servidor e de público geral.
- **Execução local:** o modelo de linguagem e o modelo de busca rodam no Ollama, sem API paga. Foi desenvolvido e testado em um notebook com GPU NVIDIA RTX 3050 de 4 GB.

## Arquitetura

```mermaid
flowchart TD
    subgraph Indexacao["Indexação (indexar.py)"]
        A["Documentos institucionais e calendários"] --> B["Texto + catálogo (manifesto.csv)"]
        B --> C["Trechos de 1000 caracteres + embeddings bge-m3"]
        C --> D[("Índice vetorial Chroma")]
    end
    subgraph Consulta["Consulta (chatbot.py)"]
        E["Pergunta + perfil do usuário"] --> F["Busca k=4, filtros e corte de distância 0,85"]
        D --> F
        F --> G["Llama 3.2 3B via Ollama"]
        G --> H["Resposta + fontes"]
    end
    H --> I[("MySQL: usuários, conversas, mensagens, erros")]
```

Parâmetros principais (definidos no início de `chatbot.py` e `indexar.py`):

| Parâmetro | Valor |
|---|---|
| Modelo de geração | `llama3.2:3b` (Ollama), temperatura 0,1, contexto de 4096 tokens, até 400 tokens de resposta |
| Modelo de busca (embeddings) | `bge-m3` (Ollama) |
| Banco vetorial | Chroma (arquivos locais em `chroma_db/`) |
| Divisão dos textos | trechos de 1000 caracteres, sobreposição de 150 |
| Trechos recuperados | 4 por pergunta |
| Corte de distância | 0,85 (valor provisório; trechos acima disso são descartados) |
| Filtros | perfil (aluno ou servidor, mais "ambos") e ano, quando a pergunta cita um ano (calendário) |

Detalhes de comportamento:

- Perguntas curtas de acompanhamento (até 5 palavras, como "e para os cursos técnicos?") reaproveitam a pergunta anterior na busca, e as 2 últimas trocas da sessão são enviadas ao modelo.
- O calendário acadêmico de 2026 e 2027 foi transcrito para uma tabela e convertido em frases autocontidas (`calendario_frases.jsonl`), porque o texto extraído dos PDFs do calendário sai fora de ordem.
- Falhas técnicas são registradas em `logs_erros` e o status da conversa muda para "erro", voltando a "em_atendimento" na próxima resposta bem-sucedida.

## Estrutura do repositório

```
.
├── modulo
│   └── db.py                      # acesso ao MySQL (usuários, conversas, mensagens, erros, status)
├── .gitignore
├── baixar_documentos.py           # baixa os documentos do site do IFMS e gera o manifesto.csv
├── calendario_frases.jsonl        # frases do calendário 2026 e 2027 para a busca
├── chatbot.py                     # chatbot no terminal: busca + Llama 3.2 + registro no MySQL
├── esquema_banco_chatbotif.sql    # esquema do banco de dados (MySQL 8)
├── indexar.py                     # cria o índice vetorial a partir do manifesto, do calendário e do FAQ
├── manifesto.csv                  # lista de documentos (título, área, público, versão, situação, URL)
└── testar_busca.py                # testa só a recuperação de trechos, sem o modelo de linguagem
```

Gerados localmente e **não versionados**: `.env` (senha do banco), `conhecimento/` (documentos baixados e textos extraídos) e `chroma_db/` (índice vetorial).

## Requisitos

- Python 3.10 ou mais novo (desenvolvido com Python 3.13 no Windows)
- MySQL 8.0 ou mais novo (o esquema usa a collation `utf8mb4_0900_ai_ci`, que não existe no MySQL 5.7 nem no MariaDB)
- [Ollama](https://ollama.com) instalado e em execução
- Os dois modelos do Ollama:

```
ollama pull llama3.2:3b
ollama pull bge-m3
```

Os modelos não ficam no repositório. Com GPU de 4 GB, modelos de geração de 3 a 4 bilhões de parâmetros são o limite prático.

## Instalação e configuração

**1. Clone o repositório e instale as bibliotecas**

```
git clone https://github.com/Felipe-Mateus-da-Silva-Santos/Chatbot-Institucional-IFMS-NA.git
cd Chatbot-Institucional-IFMS-NA
pip install mysql-connector-python python-dotenv requests beautifulsoup4 pypdf langchain-ollama langchain-chroma chromadb langchain-text-splitters langchain-core
```

**2. Crie o banco de dados**

No MySQL Workbench (ou na linha de comando), execute o arquivo `esquema_banco_chatbotif.sql`. Depois confira se a tabela de status tem 6 linhas:

```sql
SELECT codigo FROM status_atendimento;
-- esperado: aberto, em_atendimento, aguardando_humano, resolvido, encerrado, erro
```

Se vier vazia, o `chatbot.py` falha com "Status inexistente". Nesse caso, insira os status:

```sql
INSERT INTO status_atendimento (codigo, descricao) VALUES
  ('aberto',            'Conversa iniciada, aguardando resposta'),
  ('em_atendimento',    'Chatbot respondendo ao usuário'),
  ('aguardando_humano', 'Encaminhada para atendimento humano'),
  ('resolvido',         'Dúvida do usuário resolvida'),
  ('encerrado',         'Conversa encerrada'),
  ('erro',              'Atendimento interrompido por falha do sistema');
```

**3. Crie o usuário do banco e o arquivo `modulo/.env`**

```sql
CREATE USER 'chatbot_user'@'localhost' IDENTIFIED BY 'escolha_uma_senha';
GRANT ALL PRIVILEGES ON chatbotif.* TO 'chatbot_user'@'localhost';
FLUSH PRIVILEGES;
```

Crie o arquivo `modulo/.env` (ele não é versionado):

```
DB_HOST=localhost
DB_PORT=3306
DB_USER=chatbot_user
DB_PASSWORD=escolha_uma_senha
DB_NAME=chatbotif
```

O valor de `DB_NAME` precisa ser o mesmo nome do banco criado pelo esquema.

## Como usar

Todos os comandos são executados na pasta raiz do repositório, com o MySQL ligado e o Ollama aberto.

**1. Obter os documentos (opcional)**

Os documentos não estão no repositório. O `manifesto.csv` versionado é a lista revisada pelo autor. Para baixar os documentos e gerar o texto de cada um:

```
python baixar_documentos.py
```

Esse passo cria `conhecimento/` e **gera um novo `manifesto.csv`**, guardando o anterior como `manifesto_anterior.csv`. As revisões manuais das colunas `publico` e `situacao` não são preservadas automaticamente: compare os dois arquivos e transfira o que for necessário. Para listar outras páginas do site com documentos, use `python baixar_documentos.py --descobrir`.

**2. Revisar o manifesto**

Colunas que o indexador usa:

| Coluna | Valores | Efeito |
|---|---|---|
| `situacao` | `vigente`, `revogado`, `substituido`, `excluido` | só `vigente` é indexado |
| `publico` | `aluno`, `servidor`, `ambos` | define quem recebe o documento nas respostas |
| `arquivo_txt` | caminho do texto extraído | documentos sem texto são ignorados |

**3. Criar o índice**

```
python indexar.py
```

Reconstrói o índice do zero (apaga e recria `chroma_db/`). Indexa os documentos vigentes do manifesto, o `calendario_frases.jsonl` e, se existir, um `faq.csv` com as colunas `pergunta`, `resposta`, `categoria` e `publico`.

**4. Testar só a busca**

```
python testar_busca.py
```

Mostra os 4 trechos mais próximos de cada pergunta, com a distância (menor é mais parecido). Comece a pergunta com `aluno:` ou `servidor:` para filtrar pelo público.

**5. Conversar com o chatbot**

```
python chatbot.py
```

O programa pede o nome e o perfil (aluno, docente, servidor ou visitante), abre uma conversa e responde às perguntas mostrando as fontes consultadas. Depois de cada resposta, é possível avaliá-la com `c` (correta), `p` (parcial) ou `i` (incorreta); a nota é gravada no banco. Digite `sair` para encerrar.

## Banco de dados

| Tabela | Conteúdo |
|---|---|
| `usuarios` | nome, perfil e canal do usuário |
| `conversas` | uma por atendimento, com status atual |
| `status_atendimento` | status possíveis (aberto, em_atendimento, aguardando_humano, resolvido, encerrado, erro) |
| `conversas_status_historico` | cada mudança de status, com autor e horário |
| `mensagens` | perguntas e respostas, fontes recuperadas (JSON), tempo de resposta, modelo e avaliação |
| `logs_erros` | falhas por componente (`retriever` ou `llm`), com descrição e detalhes técnicos |
| `avaliacoes_sus` | tabela reservada para o questionário de usabilidade (ainda não utilizada) |

Exemplo de consulta da taxa de acerto:

```sql
SELECT COUNT(*) AS total,
       SUM(avaliacao_resposta = 'correta') AS corretas,
       ROUND(100 * SUM(avaliacao_resposta = 'correta') / COUNT(*), 2) AS taxa_acerto_pct
  FROM mensagens
 WHERE remetente = 'chatbot' AND avaliacao_resposta IS NOT NULL;
```

## Avaliação e resultados preliminares

Primeira rodada de testes: 15 perguntas em 4 sessões (perfis aluno e servidor), cobrindo calendário, regulamentos, perguntas sem resposta na base, pergunta de acompanhamento e falhas de conexão com o Ollama. Doze respostas foram avaliadas manualmente.

Critério: **correta** é a resposta fiel aos documentos e completa no essencial, ou a recusa quando a informação não existe na base; **parcial** é a resposta certa, porém incompleta ou com detalhe não sustentado; **incorreta** é a que contradiz o documento, responde outra coisa ou recusa quando a informação existe.

| Tipo de pergunta | n | Corretas | Parciais | Incorretas |
|---|---|---|---|---|
| Calendário | 5 | 4 | 1 | 0 |
| Regulamentos (aluno) | 2 | 1 | 1 | 0 |
| Regulamento de férias (servidor) | 3 | 0 | 0 | 3 |
| Sem resposta na base ou fora do perfil | 2 | 1 | 1 | 0 |
| **Total** | **12** | **6** | **3** | **3** |

- Tempo médio de resposta: 20,6 s (mínimo 8,8 s; máximo 28,6 s; 13 respostas), no hardware descrito acima.
- As falhas de conexão com o Ollama foram registradas no banco, com mensagem de erro ao usuário e atualização do status da conversa.

**Estes números são preliminares:** amostra pequena (12 respostas), um único avaliador (o desenvolvedor) e apenas 3 perguntas de servidor.

## Limitações conhecidas

- **O corte de distância sozinho não separa perguntas sem resposta de perguntas respondíveis:** nos testes, o melhor trecho de uma pergunta respondível teve distância 0,823, e o de uma pergunta sem resposta de assunto próximo, 0,755.
- **Falso negativo de busca:** uma pergunta sobre o parcelamento de férias não recuperou o regulamento existente (hipótese: diferença de vocabulário entre a pergunta e o texto).
- **Mistura de documentos:** um regulamento de pós-graduação foi entregue ao modelo em perguntas de estudantes de outros níveis. Não há metadado de nível de ensino.
- **Fidelidade do modelo:** o Llama 3.2 de 3 bilhões de parâmetros chegou a trocar o nome de um setor citado no regulamento.
- **Documentos inadequados na base:** a lista `EXCLUIR_TITULOS` em `chatbot.py` é um paliativo que os remove só das consultas. A correção definitiva é marcá-los como `excluido` no manifesto e reindexar.
- **Desempenho:** cerca de 20 s por resposta no hardware de teste.
- **Atualização do índice:** `indexar.py` recria tudo a cada execução, sem atualização incremental.
- **Calendário:** a tabela do calendário foi transcrita e conferida manualmente; um novo calendário exige repetir o processo.
- **Sem interface web:** a conversa acontece no terminal.

## Trabalhos futuros

Planejados e **ainda não implementados**:

- Encaminhamento a atendente humano quando os trechos recuperados forem insuficientes, com limiar calibrado (o status `aguardando_humano` já existe no banco).
- Referências com página e artigo dos documentos consultados.
- Atualização incremental do índice, a partir de novos documentos.
- Botões de avaliação para os usuários e painel administrativo com estatísticas.
- Simplificação de linguagem, com verificação de que prazos e regras não mudam.
- Entrada e saída por voz.
- Busca combinada (palavras-chave e vetores) e metadado de nível de ensino.
- Avaliação ampliada: mais perguntas, segundo avaliador e teste de usabilidade com estudantes (SUS).

## Privacidade e segurança

- O arquivo `.env` (senha do banco) não é versionado; use `modulo/.env.example` como modelo, se disponível.
- O repositório não contém conversas, usuários nem documentos baixados.
- O protótipo grava o nome digitado pelo usuário. Em testes com estudantes, use identificadores anônimos (por exemplo, "aluno01"), em conformidade com a LGPD (Lei nº 13.709/2018).

## Contexto do projeto

Projeto de Iniciação Científica e Tecnológica do IFMS – Campus Nova Andradina (Edital nº 033/2026 – Propi/IFMS, ID 3141), com execução prevista de 01/09/2026 a 31/08/2027.

- **Autoria:** Felipe Mateus da Silva Santos
- **Orientação:** Dra. Patrícia Fernanda da Silva Freitas
