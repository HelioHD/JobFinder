# JobFinder: o que já fizemos e o que falta

Atualizado em 09/12/2026. Documento interno de planejamento (só pt-BR).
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

Tudo em `main`, **sem push** pro GitHub ainda.

## Falta você fazer (antes de tudo)

1. **Importar o currículo real** (PDF) em "Meu perfil".
2. **Importar o LinkedIn real** (ZIP de dados ou "Salvar como PDF" do perfil), separado do currículo,
   pra comparação LinkedIn x currículo funcionar.
3. Conferir e completar o perfil (cargos desejados, modalidade, região, "não aceito").
4. **Fazer uma busca nova**: o banco tem muita vaga com 100–300 dias, e "Para você" só mostra os
   últimos 30 dias.
5. Rodar uma banca numa vaga real e ver se o resultado presta com o seu currículo.

Sem isso, "Para você", "Análise LinkedIn" e "Currículo" não mostram nada.

## Próximas etapas

### 15. Envio de candidatura por e-mail com fila de aprovação
- Vagas que pedem candidatura por e-mail: achar o e-mail na descrição.
- A IA rascunha o e-mail (assunto + corpo curto), anexando o currículo da banca daquela vaga
  ou o currículo base.
- **Fila de aprovação:** nada sai sem você aprovar. Dá pra editar, aprovar com 1 clique ou descartar.
- Envio pelo Gmail SMTP que já está configurado. Ao enviar, a candidatura vai sozinha pra
  "Candidatei" no quadro.
- Limite diário de envios, e registro de tudo o que foi enviado.
- Portais (LinkedIn, Gupy, InfoJobs): nada automático (risco de banir a conta), só o texto pronto pra colar.

### 16. Scraping confiável
- Painel de saúde por fonte: último sucesso, vagas trazidas, erros.
- Testes dos scrapers com HTML salvo, pra saber quando um site mudou.
- Fonte nova: **Gupy**.
- Tentar trazer a descrição do Indeed (hoje bloqueia HTTP simples).

### 17. UX
- Painel do dia: vagas novas que combinam, candidaturas pedindo ação, próximos passos.
- Exportar CSV (vagas e candidaturas).
- Resumo diário por e-mail.

## Decisões já tomadas

- IA **local** (Ollama `qwen3:8b`), rodando no PC.
- Envio em seu nome só com aprovação (etapa 15). Nada de Easy Apply automático.
- Ler o perfil do LinkedIn **pelo link: não** (o LinkedIn bloqueia sem login, e logar arrisca a conta).
- Todo texto gerado pela IA é rascunho pra revisar.

## Limitações conhecidas

- A banca leva de 2 a 5 minutos por vaga, e às vezes ainda solta uma frase genérica.
- O Indeed vem sem descrição, então a nota dessas vagas é menos confiável.
- Não há testes automatizados ainda (entram na etapa 16).
- A banca que estiver rodando quando o servidor reinicia fica marcada como "falhou"; é só chamar de novo.
- O Vite do `start.bat` às vezes não percebe mudança de arquivo; se a tela parecer velha, reinicie.
- Os branches `feature/stage-*` locais já estão em `main` e podem ser apagados.
