# JobFinder: o que já fizemos e o que falta

Atualizado em 20/12/2026. Documento interno de planejamento (só pt-BR).
O que cada etapa faz em detalhe está nos READMEs (`README.md` / `README-pt-BR.md`).

## Feito

| Etapa | O quê | Commit |
|---|---|---|
| 1–8 | 9 fontes de vagas, filtros salvos, alertas por e-mail, LearnFinder | antes da reformulação |
| 9 | Base: camelCase, SQLite, deduplicação entre fontes | `61b48ea` |
| 10 | Perfil do candidato, importação de CV (PDF) e LinkedIn (ZIP/PDF), visual Delfino | `1d27e3e` |
| 11 | Aba "Para você": vagas ranqueadas pela IA local, descrição completa buscada na página da vaga, filtro de 30 dias | `581721a` |
| 12 | Aba "Análise LinkedIn": termos do mercado x LinkedIn/CV, LinkedIn x currículo, textos sugeridos | `b62fe28` |
| 13 | Aba "Currículo": PDF + Word no formato ATS, teste de leitura, banca de 7 avaliadores por vaga | `679a49f` |
| 14 | Aba "Candidaturas": quadro, Salvar/Candidatei em todo card, follow-up depois de 7 dias | `2ca86a4` |
| 15 | Aba "Envios": IA escreve o e-mail de candidatura, fila de aprovação, envio pelo Gmail com currículo anexo, limite diário | `04f0935` |
| 16 | Aba "Saúde das fontes", testes dos scrapers com página salva (+ `--live`), Gupy, Trampos consertado (API), descrição do Indeed | branch `feature/stage-16-scraping` |

Tudo em `main` e no GitHub (push em 09/12/2026).

## Falta você fazer (antes de tudo)

Conferido em 09/12/2026: o LinkedIn entrou (importado duas vezes, ambos `Profile.pdf`), mas **o currículo não**.

1. **Importar o currículo real** (PDF) em "Meu perfil". Sem ele, a comparação LinkedIn x currículo e a banca
   não funcionam, e a fila de envios anexa o currículo gerado do perfil em vez do seu PDF.
2. **Preencher as preferências** (cargos desejados, nível, modalidade, região, "não aceito"): estão vazias.
3. **Fazer uma busca nova**: das 283 vagas do banco só 5 são dos últimos 30 dias.
4. Rodar uma banca numa vaga real e ver se o resultado presta com o seu currículo.
5. **Primeiro envio de teste pra você mesmo**: prepare uma candidatura numa vaga que você **não** quer (depois
   do envio a fila não deixa mandar de novo pra mesma vaga), troque o "Para" pelo seu e-mail e envie. Confere
   anexo, assinatura e como chega. Depois apague essa candidatura do quadro (conta no limite do dia).
6. Conferir o e-mail da assinatura: o remetente é `helio.delfinola@gmail.com` (do `.env`) e o perfil tem
   `helhinho10@gmail.com`. As respostas vão pro e-mail do perfil (Reply-To). Se quiser outro, mude em "Meu perfil".

## Próximas etapas

### 17. UX
- Painel do dia: vagas novas que combinam, candidaturas pedindo ação, próximos passos.
- Exportar CSV (vagas e candidaturas).
- Resumo diário por e-mail.

## Decisões já tomadas

- IA **local** (Ollama `qwen3:8b`), rodando no PC.
- Envio em seu nome só com aprovação (etapa 15, feita). Nada de Easy Apply automático.
- E-mail de candidatura em texto simples, saindo da conta do `.env`, com Reply-To pro e-mail do perfil.
- Ler o perfil do LinkedIn **pelo link: não** (o LinkedIn bloqueia sem login, e logar arrisca a conta).
- Todo texto gerado pela IA é rascunho pra revisar.

## Limitações conhecidas

- A banca leva de 2 a 5 minutos por vaga, e às vezes ainda solta uma frase genérica.
- Testes só cobrem os scrapers e a saúde das fontes; o resto (IA, banca, envio) ainda é testado na mão.
- Google Jobs segue desligado (o Google não serve mais o widget pra anônimo) e não tem teste de parser.
- A descrição do Indeed leva de 5 a 15 s por vaga (abre navegador) e às vezes cai no login mesmo com 3 tentativas.
- O Vagas.com tem pouquíssima vaga hoje (4 pra "desenvolvedor" em 20/12); o problema é do site, não do scraper.
- Poucas vagas trazem e-mail no anúncio (2 das 283 do banco hoje). Na maioria, o caminho é "Copiar texto" +
  "Candidatei pelo site", ou colar o e-mail que você achar.
- O e-mail leva de 20 segundos a 2 minutos pra ser escrito (a primeira vez demora mais, o modelo carrega).
- A carta às vezes sai genérica ("Minha experiência inclui ...") quando a IA cita coisas que não estão no
  currículo e as frases são cortadas. Leia sempre antes de aprovar.
- A banca que estiver rodando quando o servidor reinicia fica marcada como "falhou"; é só chamar de novo.
- O Vite do `start.bat` às vezes não percebe mudança de arquivo; se a tela parecer velha, reinicie.
- Os branches `feature/stage-*` locais (inclusive `feature/stage-15-outbox`) já estão em `main` e podem ser apagados.
