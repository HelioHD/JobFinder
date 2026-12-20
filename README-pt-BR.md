# JobFinder

> [English version](README.md)

Site pessoal pra buscar vagas em várias fontes (Vagas.com, Gupy, InfoJobs, Indeed Brasil, Trampos.co, LinkedIn público, We Work Remotely, Remotive, Arbeitnow) com filtros totalmente personalizáveis (tipo de vaga, presencial / remoto BR / remoto mundo, palavras-chave, salário, senioridade, **bairro/região específica**...) e envio das vagas escolhidas por e-mail.

> **Status atual**: Etapas 1–17 concluídas (roadmap fechado). Painel "Hoje" com resumo diário por e-mail e exportação CSV. **10 fontes registradas** (9 ativas + Google Jobs desligado), painel de saúde das fontes e testes dos scrapers, filtros salvos, alertas automáticos por e-mail (Gmail SMTP), banco SQLite, deduplicação entre fontes, perfil do candidato importado do LinkedIn ou de um currículo em PDF, vagas ranqueadas contra esse perfil por IA local, analisador do perfil do LinkedIn e gerador de currículo no formato que os filtros de RH leem (PDF + Word), com banca de sete avaliadores por vaga, e acompanhamento de candidaturas.

## Roadmap por etapas

- [x] **Etapa 1** — Backend base + storage + 1 scraper (Arbeitnow)
- [x] **Etapa 2** — Frontend React + Vite com formulário de filtros completo
- [x] **Etapa 3** — Scrapers BR: **InfoJobs Brasil** (regional) + **Remotive** (remoto worldwide)
- [x] **Etapa 4** — Envio por e-mail (Gmail SMTP) + template HTML
- [x] **Etapa 5** — Filtros salvos + agendamento (APScheduler) + alertas automáticos
- [x] **Etapa 6** — Mais fontes: **Vagas.com**, **Trampos.co**, **WeWorkRemotely**, **LinkedIn público**, Google Jobs (experimental, off por padrão)
- [x] **Etapa 7** — Scrapling (Chromium undetected) como motor anti-bot: fallback do LinkedIn + **Indeed Brasil** novo, com busca por bairro/proximidade
- [x] **Etapa 8** — **LearnFinder**: aba nova pra achar certificação/curso/pós/faculdade por tema e preço (ver seção própria abaixo)
- [x] **Etapa 9** — Base: código em camelCase, **SQLite** no lugar dos JSON (migração automática), **deduplicação entre fontes**, correção dos geoIds do LinkedIn
- [x] **Etapa 10** — Perfil do candidato + importação de CV/LinkedIn (PDF ou ZIP de exportação) + Delfino UI
- [x] **Etapa 11** — Pontuação das vagas com IA local (Ollama)
- [x] **Etapa 12** — Analisador do perfil do LinkedIn (perfil x vagas do banco, texto sugerido, consistência com o CV)
- [x] **Etapa 13** — Banca do currículo (sete avaliadores por vaga) + gerador de currículo para ATS (PDF + Word)
- [x] **Etapa 14** — Tracker de candidaturas
- [x] **Etapa 15** — Envio por e-mail com fila de aprovação
- [x] **Etapa 16** — Scraping confiável: painel de saúde, testes com página salva, Gupy, descrição do Indeed
- [x] **Etapa 17** — UX: painel "Hoje", exportação CSV, resumo diário por e-mail

## Banco de dados e deduplicação (etapa 9)

Tudo fica em `backend/data/jobfinder.db` (SQLite da biblioteca padrão, sem
ORM: um arquivo, zero dependência extra, e o volume é pequeno o bastante
pra colunas JSON com alguns campos indexados darem conta). O schema evolui por migrações numeradas em `app/services/db.py`,
controladas pelo `PRAGMA user_version`. Na primeira subida, os antigos
`jobs.json`, `filters.json`, `sent.json` e `courses.json` são importados
automaticamente e renomeados para `*.json.migrated` (o original fica como
backup).

A mesma vaga costuma aparecer em mais de um portal. Cada vaga ganha uma chave
de deduplicação (`app/services/dedup.py`): título + empresa + cidade (ou
"remoto"), sem acento, caixa ou pontuação. Quando chega de uma segunda fonte
uma vaga com a mesma chave, ela não é inserida de novo: o link novo vai para
`alsoOn` da vaga original, e o ID dela vira um alias. Vagas sem empresa
identificável ("Confidencial", "Empresa não informada") nunca são fundidas,
porque título + cidade sozinhos geram falso positivo.

## Perfil do candidato (etapa 10)

A aba **Meu perfil** (`/profile`) guarda quem você é e que vaga procura:
contatos, resumo, competências, experiência, formação, certificações,
idiomas e preferências (cargos desejados, senioridade, tipo de contrato,
modalidade, região, salário mínimo, o que você não aceita). É a entrada das
próximas etapas com IA (pontuação, análise do LinkedIn, candidaturas).

Dois jeitos de preencher, e você revisa antes de qualquer coisa ser salva:

| Importação | Como funciona |
|---|---|
| **ZIP de exportação do LinkedIn** | LinkedIn › Configurações › Privacidade de dados › Obter uma cópia dos seus dados. Os CSVs (`Profile`, `Positions`, `Education`, `Skills`, `Languages`, `Certifications`, `Email Addresses`, `PhoneNumbers`) são lidos direto, sem IA: instantâneo e exato. |
| **PDF** (qualquer currículo com texto selecionável, ou o "Salvar como PDF" do LinkedIn) | O `pypdf` extrai o texto; e-mail, telefone e URL do LinkedIn saem por regex; o resto é estruturado pelo modelo **local** via Ollama (`qwen3:8b` por padrão). Nada sai da máquina. Leva cerca de um minuto numa GPU de 8 GB. |

Depois da importação você escolhe **preencher só o que está vazio** ou
**substituir pelo importado**. Dois detalhes que fazem diferença na qualidade
em hardware local (`app/services/ollama_client.py`): todo campo do schema
JSON enviado ao Ollama é marcado como obrigatório (com campos opcionais o
modelo devolvia listas vazias em vez de extrair), e o contexto fica em 8k
tokens pra o modelo caber inteiro na VRAM (com 16k ele transbordava pra CPU e
levava mais de 2 minutos).

## Pontuação das vagas (etapa 11)

A aba **Para você** (`/matches`) ranqueia as vagas do banco contra o perfil em duas camadas:

1. **Estimativa rápida** em toda vaga, sem IA, recalculada sempre que o perfil
   muda (`app/services/quick_score.py`): cargo desejado x título (até 40),
   competências encontradas na vaga (até 30), modalidade/região (20),
   senioridade (10). Qualquer item de "não aceito" limita a nota a 15.
2. **Avaliação da IA** nas N melhores pela estimativa, em segundo plano
   (`app/services/scoring_service.py`): nota 0–100, veredito, motivo em uma
   frase, o que você tem (+) e o que falta (−). Cerca de 5–10 s por vaga no qwen3:8b.

Lições que moldaram o desenho:

- **A maioria das vagas vem sem descrição.** LinkedIn, InfoJobs e Indeed só
  listam título, empresa e cidade (umas 180 das 282 vagas guardadas). Avaliando
  só pelo título, o modelo inventava requisitos. Antes da avaliação, cada vaga
  só com título ganha o texto completo da página dela
  (`app/services/job_details.py`): o `jobs-guest/.../jobPosting/{id}` do
  LinkedIn, ou o JSON-LD `JobPosting` da página. O Indeed bloqueia HTTP simples,
  então usa o navegador do Scrapling na versão mobile da vaga (etapa 16). Com a descrição real o ranking mudou muito: um "Desenvolvedor
  Backend" de um grande varejista pedia Java/Spring, e várias vagas "Node.js
  Developer (Remote)" eram trabalho de treinar IA.
- **O "não aceito" é checado no código, não pelo modelo**, que apontava termos
  que não estavam na vaga.
- O prompt proíbe listar como lacuna uma competência que o perfil já tem, e
  marca as vagas cuja descrição não pôde ser buscada (a tela avisa e oferece
  "Reavaliar").
- **Filtro de idade**, 30 dias por padrão: não faz sentido ranquear vaga de 7 meses.

## Analisador do LinkedIn (etapa 12)

A aba **Análise LinkedIn** (`/linkedin`) responde três perguntas:

1. **O que o mercado pede?** Termos (linguagens, frameworks, nuvem, práticas e
   as suas próprias competências) contados nas vagas do banco mais parecidas com
   o que você procura (até 60 com nota ≥ 40, tirando as que a IA julgou sem
   relação), cada um marcado como presente ou não no seu LinkedIn e no seu
   currículo. Contagem simples, sem IA (`app/services/linkedin_analysis.py`).
2. **LinkedIn e currículo batem?** Cada importação guarda uma cópia do que veio
   daquela fonte (tabela `insights`, migração 4), então dá pra comparar as duas
   mesmo depois de juntar no perfil: experiência num e não no outro, cargo ou
   datas diferentes na mesma empresa, formação e competências que faltam no
   LinkedIn. Um PDF gerado pelo "Salvar como PDF" do LinkedIn é reconhecido e
   conta como LinkedIn, não como currículo.
3. **O que eu escrevo?** O modelo local rascunha título, "Sobre" e tópicos de
   cada experiência, a partir dos seus dados e dos termos do mercado.

Lições que moldaram o desenho:

- **O modelo enfeita.** O primeiro rascunho deu ao candidato "CI/CD", "times
  ágeis" e scripts em Python que não estavam nos dados. O prompt agora pede um
  tópico por fato, e o código descarta qualquer frase ou tópico que cite uma
  competência conhecida que não aparece nos dados do candidato (a tela mostra o
  que foi tirado). O modelo ainda solta uma ou outra frase vaga, por isso a
  tela avisa que é rascunho pra revisar.
- **O modelo erra conta de datas.** Duração de cada experiência e tempo total
  são calculados no código e entregues prontos.
- **Competências pra adicionar são calculadas, não geradas**: as que o
  candidato tem (currículo ou perfil do app) e faltam na lista do LinkedIn.

## Banca e gerador de currículo (etapa 13)

A aba **Currículo** (`/resume`) tem duas partes.

**Currículo base.** Montado a partir do perfil e baixado em **PDF** e **Word**,
no formato que os filtros de currículo (ATS) leem sem erro: uma coluna, títulos
padrão (Resumo, Experiência profissional, Formação acadêmica, Competências,
Idiomas), texto de verdade em Arial, contatos no corpo e não no cabeçalho da
página, sem tabela, ícone ou foto. O PDF é impresso pelo Chromium headless a
partir de um modelo HTML (`app/services/resume_builder.py`); o Word usa
`python-docx` com estilos de título de verdade. O **"Testar leitura do robô"**
lê os dois arquivos de volta como um leitor de currículo faria e confirma que o
nome vem primeiro e que o e-mail, todas as seções e todas as empresas estão lá,
na ordem.

**Banca de sete avaliadores por vaga.** Adaptação de um prompt que o autor já
usava em modelos grandes: sete avaliadores tentam *reprovar* o currículo para
uma vaga (pela aba "Para você", ou colando o anúncio). O modelo local de 8B se
perde com sete papéis num pedido só, então o trabalho foi dividido:

1. **O Avaliador 1, o filtro automático, é quase todo código.** As
   palavras-chave da vaga vêm do vocabulário mais a lista do modelo (descartando
   o que não está de fato no anúncio). Cada uma é conferida no currículo como
   *tem / não tem / tem com outro nome*; o modelo só sugere o "outro nome", e o
   trecho precisa existir no currículo. Os problemas de formato vêm da leitura
   do PDF original como um robô leria: páginas, imagens, ícones de fonte, títulos
   fora do padrão, layout em colunas. Nota = 85 × cobertura de palavras-chave +
   15 × formato.
2. **Os Avaliadores 2 a 7** (gestora, futuro chefe, colega, recrutadora,
   candidato rival, dono) são pedidos separados, um sem ver o outro.
3. Os problemas são juntados (repetições cortadas no código por sobreposição de
   palavras), depois sai a **versão nova**, que passa de novo pelos avaliadores 1
   e 2 (antes → depois), e as 5 perguntas de entrevista. De 2 a 5 minutos por
   vaga, em segundo plano.
4. **"Copiar prompt pronto"** copia o prompt original, já com o currículo e a
   vaga, pra colar num modelo grande.

Proteções, cada uma colocada depois que um teste mostrou o problema:

- O modelo dizia que faltava o que o currículo tinha ("sem PostgreSQL").
  Reclamações em que todas as competências citadas existem no currículo são
  descartadas, e essas competências saem do "passou batido" da gestora.
- Pedindo pra "corrigir" para uma vaga de Java, o modelo escrevia Java no
  currículo. A reescrita agora recebe a lista explícita "o candidato NÃO tem", e
  toda linha gerada que cite competência ausente dos dados, ou cujas palavras
  não estejam em sua maioria no currículo, é descartada (e listada na tela).
- A reescrita só pode melhorar: fato original que sumiu volta, e palavras-chave
  que o original já tinha ficam, então a nota não cai por causa da reescrita.
- `[PREENCHER: …]` só vale para número e resultado; número que o candidato
  nunca escreveu vira campo para preencher.
- Quando a vaga continua barrando depois da reescrita, a tela diz com todas as
  letras que o que falta são competências, e reescrever não resolve.

## Acompanhamento de candidaturas (etapa 14)

A aba **Candidaturas** (`/applications`) é um quadro com cinco colunas: Salvas,
Candidatei, Em processo (entrevista, teste), Proposta e Encerradas (contratado,
não passou, desisti).

- Todo card de vaga do app tem os botões **Salvar** e **Candidatei**; depois de
  marcada, a vaga mostra a situação no lugar dos botões. Vagas de fora do app
  (indicação, Gupy, site da empresa) entram à mão.
- Cada candidatura guarda os dados da vaga naquele momento (então sobrevive se a
  vaga sair do banco), o histórico de situações com anotações, próximo passo e
  data, contato, salário e anotações.
- **"Candidatei com esta versão"**, na página da banca (etapa 13), liga a
  candidatura ao currículo enviado; o card ganha um atalho de volta pra ele.
- **Pede ação** quando chega a data do próximo passo, ou depois de 7 dias em
  "Candidatei" sem resposta e sem próximo passo marcado (hora do follow-up).
- Números: ativas, enviadas na semana, pedindo ação e taxa de resposta (a parte
  das enviadas que chegou a entrevista, teste, proposta ou recusa; só aparece a
  partir de 5 enviadas, porque com menos não diz nada).

## Fila de envios: candidatura por e-mail com aprovação (etapa 15)

A aba **Envios** (`/outbox`) guarda os e-mails de candidatura escritos pela IA
local. **Nada sai sem você aprovar.**

- **"Preparar candidatura"**, em qualquer card de vaga, busca a descrição
  completa quando ela falta, procura um e-mail no anúncio e escreve o rascunho:
  assunto, dois parágrafos curtos e sua assinatura. A aba também lista as vagas
  dos últimos 60 dias que têm e-mail no anúncio.
- A IA escreve só o miolo (por que essa vaga e o que da sua experiência real
  combina com ela). Saudação, despedida e assinatura vêm do código e do seu
  perfil. Se o anúncio é em inglês, o e-mail sai em inglês.
- **Proteções contra invenção**, reaproveitando as regras da etapa 13: frase que
  cita tecnologia que não está no seu currículo é cortada (e aparece listada,
  pra você escrever do seu jeito se for verdade), frase em português precisa
  ter a maior parte das palavras no seu currículo, número que você nunca
  escreveu vira `[PREENCHER]`, e tempo de experiência ("3+ anos") também, a não
  ser que o currículo tenha esse número com essa unidade. Sobrou `[PREENCHER]`,
  o envio fica bloqueado.
- Se o anúncio pede um assunto (`assunto: "..."`), ele é usado.
- **Anexo:** o currículo reescrito pela banca dessa vaga (etapa 13), se houver;
  senão o PDF que você importou; senão o currículo gerado do perfil. "Ver PDF"
  abre exatamente o que vai anexado.
- **Aprovar e enviar** manda pelo Gmail SMTP (a conta do `.env`), em texto
  simples, com seu nome como remetente e `Reply-To` apontando pro e-mail do seu
  perfil quando ele é outro. O Gmail guarda uma cópia em Enviados.
- Depois do envio, a vaga vai pra **Candidatei** no quadro, com o destinatário
  como contato e o currículo ligado. Vaga por site (LinkedIn, Gupy, InfoJobs)
  usa **Copiar texto** + **"Candidatei pelo site"**; nada ali é automático,
  porque isso arrisca a conta.
- **Segurança:** limite diário (`DAILY_SEND_LIMIT`, padrão 10); cada vaga só
  recebe uma candidatura; o envio reserva o rascunho dentro de uma transação,
  então clique duplo não manda duas vezes; envio interrompido por reinício
  volta como rascunho com aviso pra conferir a pasta Enviados antes.

## Scraping confiável (etapa 16)

Site de vaga muda sem avisar, e quase sempre o scraper não dá erro: só para de
trazer vaga. A etapa 16 serve pra perceber isso logo.

- **Aba "Saúde das fontes"** (`/sources`): toda busca, manual ou de alerta, grava
  por fonte quando rodou, quanto tempo levou, quantas vagas trouxe e o erro, se
  teve (tabela `sourceRuns`, guarda as 200 últimas por fonte). A fonte fica
  **vermelha** quando a última busca deu erro e **amarela** quando terminou sem
  erro mas sem nenhuma vaga, que é como um site que mudou costuma aparecer. O
  botão "Testar agora" roda a fonte com um termo amplo na hora.
- Cada fonte tem **150 segundos** pra responder. Se passar, conta como falha e não
  trava a busca das outras.
- **Testes** (`backend/tests`, `pytest` do `requirements-dev.txt`): cada parser lê uma página real salva
  em `tests/fixtures` e precisa tirar pelo menos 5 vagas com título, empresa e
  link. `pytest --live` roda as fontes de verdade. Quando um site mudar de
  propósito, `python -m tests.capture_fixtures <fonte>` salva a página nova.
- **Gupy** entrou como fonte. A página de busca do portal traz as vagas em JSON
  (`__NEXT_DATA__`) com a descrição completa, então a vaga já chega pronta pra
  IA. Filtra por estado e remoto.
- **Trampos.co** estava quebrado em silêncio: as páginas por categoria passaram a
  dar 404 e o scraper ignorava. Agora usa a API JSON do próprio site, com busca
  por termo e salário.
- **Indeed** ganhou descrição: a página da vaga no desktop pede login, mas a
  versão mobile (`/m/viewjob`) ainda traz o JSON-LD. O Indeed às vezes responde
  com a tela de login, por isso são até 3 tentativas na mesma sessão. Leva de 5
  a 15 segundos por vaga e só roda quando a vaga vai ser avaliada.

## Painel do dia, CSV e resumo por e-mail (etapa 17)

- **Hoje** virou a tela inicial (`/`); a busca ao vivo foi pra `/search`. O
  painel junta três coisas:
  - **Vagas novas** (primeira vez que apareceram nas últimas 24 h, 3 ou 7 dias),
    ordenadas pela nota do seu perfil, sem as que já estão no quadro.
  - **Pede ação:** follow-up vencido, próximo passo nos próximos 3 dias,
    e-mails esperando aprovação, vagas salvas há 3+ dias sem candidatura e fontes
    com problema.
  - **Falta configurar:** currículo, preferências, busca com alerta, Gmail,
    resumo diário e busca parada há mais de 3 dias. Cada item some quando é feito.
- **Exportar CSV** em "Vagas coletadas" e "Candidaturas". O arquivo usa `;` e BOM,
  que é o que o Excel em português abre direto em colunas. Célula que começa com
  `=`, `+`, `-` ou `@` ganha um `'` na frente, pra planilha não executar como
  fórmula (CSV injection).
- **Resumo diário** (Configurações → Resumo diário): o mesmo painel no e-mail, no
  horário escolhido (horário de Brasília). Pode rodar antes uma busca com os
  cargos, região e modalidade das suas preferências (vagas dos últimos 7 dias). Se
  não tiver vaga nova nem ação, o e-mail do dia não sai. "Enviar agora" manda
  sempre. As configurações ficam na tabela `appSettings`.

## Visual

A interface segue a base **Delfino UI**, comum aos projetos do autor:
`frontend/src/styles/tokens.css` e as fontes (Space Grotesk + IBM Plex Mono)
vêm copiados sem alteração, e `styles/jobfinder.css` acrescenta os tokens
próprios `--jf-*`. A paleta do Tailwind aponta pra esses tokens em
`index.css` (`bg-surface`, `text-ink`, `text-accent`...), então o tema escuro
(padrão) e o claro trocam com um único atributo `data-theme`. Os campos de
formulário usam raio explícito de 10px porque o `--radius-lg` do Delfino
(18px, feito pra card) tem o mesmo nome do `rounded-lg` do Tailwind.

## LearnFinder (certificações, cursos, pós, faculdade)

Aba separada (`/learn`) pra achar formação por tema livre (ex.: "red team",
"pentest") com filtro de tipo e teto de preço. Domínio isolado do de vagas —
próprios modelos (`Course`/`CourseFilter`), tabela própria no banco e
matcher (`app/services/course_matcher.py`), sem alertas por e-mail (faz
sentido pra vaga que muda todo dia, não pra pós que muda a cada meses).

| Fonte | Mecânica | Cobre |
|---|---|---|
| **Udemy** | Scrapling (browser undetected) | Cursos com preço real, filtro nativo de gratuito. Certificado de conclusão sempre. Só é consultada quando o filtro de tipo inclui "curso" (ou está vazio) — Udemy não tem certificação/pós/faculdade de verdade. |
| **Busca no Google** | Scrapling — busca orgânica (não o widget de jobs, esse é outro) | Cobre instituições de pós/faculdade/certificação que não estão em nenhum catálogo fechado (Senac, Estácio, PUC, Cruzeiro do Sul, IESB, etc.). Sem preço/certificado estruturado — aparece como "verificar no site". Mais lenta (resolve cada link) e sujeita a rate-limit do Google sob uso pesado (nesse caso volta vazia, sem erro). Pulada quando o filtro é só "curso" (Udemy já cobre melhor e mais rápido). |
| **Curado** | Dataset estático em `backend/data/curated_*.json` | ~18 certificações (CompTIA, ISC2, EC-Council, OffSec, TCM, INE, GIAC, ISACA) + ~8 pós/faculdade BR, mantidos à mão. Preços aproximados quando marcado. Carregado no storage a cada boot, não é "fonte ao vivo". |

DIO foi investigado e descartado: catálogo inteiro atrás de login (Keycloak),
sem navegação anônima.

## Fontes ativas

| Fonte | Mecânica | Cobre |
|---|---|---|
| **Vagas.com** | HTML SSR (`vagas-em-{cidade}` / `vagas-de-{kw}-em-{cidade}`) | BR generalista, melhor por cidade do que por UF |
| **InfoJobs BR** | HTML SSR (`/empregos-em-{slug-uf}.aspx`) | BR generalista, regional + home-office |
| **Gupy** | JSON `__NEXT_DATA__` da página de busca do portal | BR generalista, grandes empresas, descrição completa |
| **Indeed Brasil** | Scrapling (browser undetected) | BR generalista, **forte em não-tech** (varejo, alimentação, atendimento) e busca por **bairro/proximidade** (ex.: "Asa Norte, Brasília - DF") |
| **Trampos.co** | API JSON `/api/v2/opportunities` | BR tech / comunicação / design |
| **LinkedIn (público)** | Endpoint `jobs-guest` + fallback Scrapling (browser undetected) | BR + mundo, guest rápido + fallback quando dá 429. A região vai como texto livre; só o geoId do Brasil é usado (os de estado/cidade apontavam pra Manchester e Florença) |
| **We Work Remotely** | RSS oficial por categoria | Remoto worldwide, foco tech |
| **Remotive** | API JSON pública | Remoto worldwide |
| **Arbeitnow** | API JSON pública | EU / DACH + remoto worldwide |
| Google Jobs | Playwright (off) | Descontinuado pra anônimos desde 2023 (reverificado 2026-08-30) |

## Busca por bairro/região específica

Nenhum portal brasileiro filtra por bairro nativamente (todos operam por
cidade/UF) — **exceto o Indeed**, cujo campo de localização aceita texto
livre e faz busca por proximidade geocodificada. Pra aproveitar isso, digite
o bairro direto no campo "Região" com modo presencial/híbrido (ex.:
`Asa Norte, Brasília - DF`). O card da vaga pode continuar mostrando só
"Brasília, DF" (o Indeed não expõe o bairro na listagem), mas o resultado já
vem filtrado por proximidade real — o `matcher.py` reconhece isso via uma
tag interna e não descarta essas vagas.

Nas outras fontes (InfoJobs, Vagas.com), digitar um bairro no campo Região
não funciona — elas só reconhecem UF/capital e, se não reconhecerem o texto,
caem silenciosamente numa busca nacional. Prefira UF/capital nelas
("Distrito Federal", "Brasília-DF") e use o Indeed pra granularidade de bairro.

## Stack

- **Backend**: Python 3.13 + FastAPI + Pydantic v2 + httpx + selectolax + APScheduler
- **Browser automation** (opcional, etapa 6): Playwright + Chromium headless
- **Scrapling** (etapa 7): Chromium "undetected" (patchright) via `StealthyFetcher`/`AsyncStealthySession` — fallback do LinkedIn quando dá 429, e motor único do **Indeed Brasil** (que bloqueia scraping direto agressivamente)
- **Storage**: SQLite (`sqlite3` da stdlib) em `backend/data/jobfinder.db`, modo WAL, migrações por `user_version`
- **Frontend**: React 19 + Vite 6 + TypeScript + Tailwind 4 + react-router, tokens do Delfino UI
- **IA local** (etapa 10): Ollama + `qwen3:8b`; `pypdf` pro texto do PDF
- **Arquivos do currículo** (etapa 13): HTML → PDF pelo Chromium do Playwright; `python-docx` pro Word
- **E-mail** (etapa 4): Gmail SMTP

## Como rodar (Windows)

### Modo fácil — 1 clique

1. Duplo-clique em `start.bat` na raiz do projeto.
   - Sobe backend (porta 8765) e frontend (porta 5173) em janelas separadas
   - Abre `http://localhost:5173` no navegador automaticamente
2. Para parar tudo: duplo-clique em `stop.bat` (ou feche as duas janelas).

### Modo manual — 2 terminais

**Setup inicial (só uma vez):**

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m patchright install chromium

cd ..\frontend
npm install
```

> O `patchright install chromium` baixa o Chromium usado pelo Scrapling
> (fallback do LinkedIn, Indeed, Udemy, busca no Google) e pelo `GoogleJobsScraper`
> (off por padrão), ~150 MB. Os outros scrapers funcionam sem browser nenhum.

**Rodar (toda vez):**

Terminal 1 (backend):
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8765
```

Terminal 2 (frontend):
```powershell
cd frontend
npm run dev
```

API em `http://127.0.0.1:8765` (docs em `/docs`). App em `http://localhost:5173`.

## Endpoints

| Método | Rota | Descrição |
|---|---|---|
| GET  | `/health` | Status da API, fontes, scheduler e config de e-mail |
| GET  | `/settings` | Status mascarado SMTP + jobs agendados |
| GET  | `/sources` | Lista das fontes (scrapers) disponíveis |
| GET  | `/sources/health` | Saúde de cada fonte: status, último sucesso, erro, médias |
| POST | `/sources/{fonte}/check` | Roda uma fonte agora com um termo de teste |
| GET  | `/dashboard/today?windowHours=` | Painel do dia: vagas novas, ações, o que falta configurar |
| GET/PUT | `/dashboard/digest` | Configuração do resumo diário |
| POST | `/dashboard/digest/send-now` | Manda o resumo agora |
| GET  | `/export/jobs.csv?maxAgeDays=` | Vagas em CSV (0 = todas) |
| GET  | `/export/applications.csv` | Candidaturas em CSV |
| POST | `/scrape` | Faz scraping ao vivo com um `JobFilter` e persiste |
| POST | `/jobs/search` | Aplica filtro só sobre vagas já armazenadas |
| GET  | `/jobs?limit=&offset=` | Lista vagas persistidas |
| GET  | `/filters` | Lista filtros salvos |
| POST | `/filters` | Cria filtro salvo |
| GET  | `/filters/{id}` | Lê filtro |
| PATCH | `/filters/{id}` | Atualiza filtro (parcial) |
| DELETE | `/filters/{id}` | Remove filtro e seu histórico de envios |
| POST | `/filters/{id}/run-now` | Executa agora (faz scrape + e-mail se houver vaga nova) |
| POST | `/filters/{id}/reset-sent` | Limpa histórico — próximo run trata todas como novas |
| POST | `/filters/test-email` | Manda e-mail de teste pra validar credenciais |
| GET  | `/course-sources` | Fontes do LearnFinder |
| POST | `/courses/scrape` | Scraping ao vivo de cursos com um `CourseFilter` e persiste |
| POST | `/courses/search` | Aplica filtro só sobre cursos já armazenados |
| GET  | `/courses?limit=&offset=` | Lista cursos persistidos |
| GET  | `/profile` | Lê o perfil do candidato |
| PUT  | `/profile` | Salva o perfil do candidato |
| GET  | `/profile/ai-status` | Se o Ollama e o modelo configurado estão disponíveis |
| POST | `/profile/import/linkedin` | Lê um ZIP de exportação do LinkedIn (multipart `file`) e devolve um rascunho |
| POST | `/profile/import/pdf` | Lê um currículo PDF com o modelo local (multipart `file`) e devolve um rascunho |
| GET  | `/scores/ranked?limit=&offset=&minScore=&maxAgeDays=` | Vagas ranqueadas contra o perfil |
| POST | `/scores/run` | Inicia a avaliação com IA das N melhores em segundo plano (`{limit, maxAgeDays}`) |
| GET  | `/scores/status` | Progresso da avaliação em segundo plano |
| POST | `/scores/{jobId}/rescore` | Busca a descrição de novo e reavalia uma vaga |
| GET  | `/linkedin/analysis` | Termos do mercado x LinkedIn/currículo e diferenças LinkedIn x currículo |
| GET  | `/linkedin/suggestions` | Últimos textos gerados (ou `null`) |
| POST | `/linkedin/suggestions` | Gera título, "Sobre" e textos das experiências com o modelo local |
| GET  | `/resume/base` | Currículo montado a partir do perfil |
| POST | `/resume/render?format=pdf\|docx` | Arquivo do currículo a partir de um documento |
| POST | `/resume/check` | Lê o PDF e o Word gerados de volta como um robô |
| GET  | `/reviews` | Bancas já feitas |
| POST | `/reviews` | Chama a banca para `{jobId}` ou uma vaga colada `{jobTitle, company, jobText}` |
| GET  | `/reviews/{id}` | Resultado da banca (consultado enquanto roda) |
| PUT  | `/reviews/{id}/resume` | Salva a edição da versão nova |
| GET  | `/reviews/{id}/prompt` | O prompt original com currículo e vaga |
| DELETE | `/reviews/{id}` | Apaga uma banca |
| GET  | `/applications` | Candidaturas acompanhadas, com aviso de follow-up |
| GET  | `/applications/stats` | Contagem por situação, enviadas na semana, follow-ups pendentes, taxa de resposta |
| POST | `/applications` | Acompanha uma vaga (`{jobId, status}`) ou uma entrada manual (`{jobTitle, company, url}`); devolve a existente se a vaga já estiver acompanhada |
| PATCH | `/applications/{id}` | Muda situação (com anotação), próximo passo, contato, anotações, currículo ligado |
| DELETE | `/applications/{id}` | Para de acompanhar |
| GET  | `/outbox/status` | Remetente, enviados hoje x limite diário, rascunhos esperando |
| GET  | `/outbox/drafts` | Rascunhos esperando e histórico de envios |
| GET  | `/outbox/jobs-with-email` | Vagas salvas (últimos 60 dias) com e-mail no anúncio |
| POST | `/outbox/drafts` | Escreve a candidatura pra `{jobId}` (devolve o rascunho aberto, se houver) |
| PATCH | `/outbox/drafts/{id}` | Edita destinatário, assunto, corpo ou anexo |
| GET  | `/outbox/drafts/{id}/attachment` | O PDF que vai anexado |
| POST | `/outbox/drafts/{id}/send` | Aprova e envia; move a vaga pra Candidatei |
| POST | `/outbox/drafts/{id}/applied-elsewhere` | Marca como candidatura feita pelo site |
| DELETE | `/outbox/drafts/{id}` | Descarta um rascunho que não saiu |

## Configurando e-mail (Gmail SMTP)

1. Ative **verificação em 2 etapas** na sua conta Google.
2. Gere uma **App Password** em [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. Copie `backend/.env.example` para `backend/.env` e preencha:
   ```
   GMAIL_USER=seu-email@gmail.com
   GMAIL_APP_PASSWORD=abcdefghijklmnop
   DEFAULT_RECIPIENT=destino-padrao@gmail.com
   ```
4. Reinicie o backend e teste em **Configurações → Enviar e-mail de teste**.

Opcional, pra IA local: `OLLAMA_URL` (padrão `http://127.0.0.1:11434`) e `OLLAMA_MODEL` (padrão `qwen3:8b`).
Opcional, pra fila de envios: `DAILY_SEND_LIMIT` (padrão `10`) limita as candidaturas enviadas por dia.

### Exemplo de filtro (`POST /scrape`)

```json
{
  "keywords": ["python", "django"],
  "excludeKeywords": ["senior", "php"],
  "jobTypes": ["full_time", "freelance"],
  "locationMode": "remote_worldwide",
  "region": null,
  "seniorities": ["junior", "mid"],
  "minSalary": null,
  "postedWithinDays": 7,
  "sources": [],
  "sortBy": "recent",
  "limit": 50
}
```

Os nomes de campo são camelCase; os valores de enum continuam em snake_case.

#### `locationMode` — os modos pedidos:
- `"on_site_region"` + `region: "Brasília-DF"` → presencial em região específica
- `"hybrid_region"` + `region: "Brasília-DF"` → híbrido
- `"remote_brazil"` → remoto, mas restrito ao Brasil
- `"remote_worldwide"` → remoto de qualquer lugar
- `"any"` → não filtra por localização

#### `jobTypes`:
`full_time`, `part_time`, `freelance`, `contract`, `internship`, `temporary`

## Estrutura

```
JobFinder/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint + lifespan do scheduler
│   │   ├── bootstrap.py             # Registra scrapers e abre o banco
│   │   ├── config.py                # Settings via .env
│   │   ├── api/
│   │   │   ├── jobs.py              # /scrape, /jobs, /sources, /sources/health
│   │   │   ├── filters.py           # CRUD + run-now + test-email
│   │   │   ├── courses.py           # LearnFinder
│   │   │   ├── profile.py           # perfil do candidato + importações
│   │   │   ├── scores.py            # ranking + pontuação com IA
│   │   │   ├── linkedin.py          # analisador do LinkedIn
│   │   │   ├── resume.py            # arquivos do currículo + banca
│   │   │   ├── applications.py      # acompanhamento de candidaturas
│   │   │   ├── outbox.py            # e-mails de candidatura com aprovação
│   │   │   ├── dashboard.py         # painel do dia + resumo diário
│   │   │   ├── exports.py           # CSV de vagas e candidaturas
│   │   │   └── settings.py          # /settings (status SMTP + scheduler)
│   │   ├── models/                  # job.py (Job, JobFilter, SavedFilter, enums) + course.py + profile.py
│   │   ├── scrapers/                # arbeitnow, infojobs, remotive,
│   │   │                            # vagas_com, trampos, weworkremotely,
│   │   │                            # linkedin, indeed, gupy, google_jobs (+ _playwright)
│   │   └── services/
│   │       ├── db.py                # conexão SQLite + migrações
│   │       ├── legacy_import.py     # importa os JSON antigos uma única vez
│   │       ├── dedup.py             # chave de deduplicação entre fontes
│   │       ├── storage.py           # vagas, filtros, enviados, cursos e perfil
│   │       ├── linkedin_import.py   # ZIP do LinkedIn → rascunho do perfil
│   │       ├── pdf_import.py        # texto do PDF + IA local → rascunho do perfil
│   │       ├── ollama_client.py     # JSON estruturado do modelo local
│   │       ├── quick_score.py       # estimativa sem IA por vaga
│   │       ├── scoring_service.py   # fila de avaliação da IA + ranking
│   │       ├── linkedin_analysis.py # termos do mercado, LinkedIn x CV, textos sugeridos
│   │       ├── resume_builder.py    # currículo → HTML/PDF/Word + teste de leitura
│   │       ├── resume_review.py     # banca de sete avaliadores
│   │       ├── application_service.py # candidaturas, follow-ups, números
│   │       ├── outbox_service.py    # rascunhos, proteções anti-invenção, envio, limite diário
│   │       ├── job_details.py       # descrição completa da página da vaga
│   │       ├── matcher.py           # word-boundary, aliases, accent-insensitive
│   │       ├── scrape_service.py    # orquestra scrapers
│   │       ├── source_health.py     # registra cada busca por fonte + timeout + painel
│   │       ├── dashboard_service.py # monta o painel do dia
│   │       ├── digest_service.py    # resumo diário por e-mail
│   │       ├── export_service.py    # CSV pro Excel em português
│   │       ├── settings_store.py    # configurações do app (appSettings)
│   │       ├── email_service.py     # SMTP Gmail + templates HTML
│   │       ├── alert_service.py     # combina scrape + dedup + e-mail
│   │       └── scheduler.py         # APScheduler async
│   ├── data/                        # jobfinder.db (gitignored) + curated_*.json
│   ├── .env / .env.example
│   ├── tests/                       # pytest: parsers com página salva, saúde, --live
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx + main.tsx
│   │   ├── styles/                  # tokens.css + fontes do Delfino UI + jobfinder.css
│   │   ├── api/                     # client.ts + types.ts (espelha backend)
│   │   ├── components/
│   │   │   ├── ui/                  # Button, Input, Modal, Card, Badge, etc.
│   │   │   ├── FilterForm.tsx
│   │   │   ├── SaveFilterModal.tsx
│   │   │   ├── JobCard.tsx + JobList.tsx
│   │   │   └── Layout.tsx
│   │   └── pages/
│   │       ├── TodayPage.tsx        # painel do dia (tela inicial)
│   │       ├── SearchPage.tsx       # busca ao vivo + salvar como alerta
│   │       ├── JobsPage.tsx         # vagas persistidas
│   │       ├── MatchesPage.tsx      # vagas ranqueadas pra você
│   │       ├── LinkedInPage.tsx     # analisador do LinkedIn
│   │       ├── ResumePage.tsx       # currículo base + lista de bancas
│   │       ├── ReviewPage.tsx       # uma banca
│   │       ├── ApplicationsPage.tsx # quadro de candidaturas
│   │       ├── OutboxPage.tsx       # fila de aprovação e histórico de envios
│   │       ├── ProfilePage.tsx      # perfil do candidato + importações
│   │       ├── FiltersPage.tsx      # filtros salvos + ações
│   │       ├── SourcesPage.tsx      # saúde das fontes
│   │       └── SettingsPage.tsx     # SMTP + scheduler
│   ├── index.html
│   ├── vite.config.ts               # proxy /api -> backend
│   └── package.json
├── README.md                        # inglês
└── README-pt-BR.md
```

## Como adicionar uma nova fonte

1. Crie `backend/app/scrapers/minha_fonte.py` herdando de `BaseScraper`.
2. Defina `sourceId`, `name`, `description` (e opcionalmente `enabled = False` se ainda não tá pronto pra ligar por padrão).
3. Implemente `async def fetch(self, jobFilter: JobFilter) -> list[Job]`.
4. Registre em `app/bootstrap.py` e adicione o ID em `JobSource` em `app/models/job.py`.
5. Adicione o ID e o label em `frontend/src/api/types.ts` (`JobSource` + `SOURCE_LABELS`).
6. Deixe o parsing numa função pura, salve uma página real em `backend/tests/fixtures` e inclua a fonte em `PARSERS` no `tests/test_scrapers.py`.

Se a fonte exigir JavaScript, importe `browserPage` de `app/scrapers/_playwright.py` — ele já cuida do lifecycle do Chromium, user-agent, viewport e bloqueio de imagens/fontes.

A interface do `BaseScraper` é simples: receba um `JobFilter`, faça best-effort para filtrar do lado da fonte, retorne `Job`s normalizados. O `matcher.applyFilter()` roda depois pra garantir consistência (palavras-chave, exclusões, localização estrita vs híbrida, etc.).
