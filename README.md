# JobFinder

> [Versão em português](README-pt-BR.md)

Personal job search site that pulls listings from several sources (Vagas.com, Gupy, InfoJobs, Indeed Brasil, Trampos.co, public LinkedIn, We Work Remotely, Remotive, Arbeitnow) with fully customizable filters (job type, on-site / remote Brazil / remote worldwide, keywords, salary, seniority, **specific neighborhood/region**...) and emails the chosen listings.

> **Current status**: stages 1–17 done (roadmap complete). A "Today" dashboard with a daily e-mail digest and CSV export. **10 registered sources** (9 active + Google Jobs off), a source health panel and scraper tests, saved filters, automatic email alerts (Gmail SMTP), SQLite database, cross-source deduplication, a candidate profile imported from LinkedIn or a PDF CV, jobs ranked against that profile by a local AI, a LinkedIn profile analyzer, and an ATS-friendly resume generator (PDF + Word) with a seven-reviewer panel per job, and an application tracker.

## Roadmap

- [x] **Stage 1** — Backend foundation + storage + first scraper (Arbeitnow)
- [x] **Stage 2** — React + Vite frontend with the full filter form
- [x] **Stage 3** — Brazilian scrapers: **InfoJobs Brasil** (regional) + **Remotive** (remote worldwide)
- [x] **Stage 4** — Email delivery (Gmail SMTP) + HTML template
- [x] **Stage 5** — Saved filters + scheduling (APScheduler) + automatic alerts
- [x] **Stage 6** — More sources: **Vagas.com**, **Trampos.co**, **WeWorkRemotely**, **public LinkedIn**, Google Jobs (experimental, off by default)
- [x] **Stage 7** — Scrapling (undetected Chromium) as the anti-bot engine: LinkedIn fallback + new **Indeed Brasil** with neighborhood/proximity search
- [x] **Stage 8** — **LearnFinder**: new tab to find certifications/courses/postgrad/college by topic and price (see its section below)
- [x] **Stage 9** — Foundation: camelCase codebase, **SQLite** instead of JSON files (automatic migration), **cross-source deduplication**, LinkedIn geoId fix
- [x] **Stage 10** — Candidate profile + CV/LinkedIn import (PDF or export ZIP) + Delfino UI
- [x] **Stage 11** — Job scoring with local AI (Ollama)
- [x] **Stage 12** — LinkedIn profile analyzer (profile vs stored jobs, suggested copy, consistency with the CV)
- [x] **Stage 13** — Resume panel (seven reviewers per job) + ATS-friendly resume generator (PDF + Word)
- [x] **Stage 14** — Application tracker
- [x] **Stage 15** — Email applications through an approval queue
- [x] **Stage 16** — Reliable scraping: health panel, saved-page tests, Gupy, Indeed descriptions
- [x] **Stage 17** — UX: "Today" dashboard, CSV export, daily e-mail digest

## Database and deduplication (stage 9)

Everything lives in `backend/data/jobfinder.db` (standard-library SQLite, no
ORM: one file, zero extra dependencies, and the data is small enough that
JSON columns plus a few indexed fields are all it needs). The schema evolves
through numbered migrations in `app/services/db.py`, tracked by
`PRAGMA user_version`. On first start, the old `jobs.json`, `filters.json`,
`sent.json` and `courses.json` are imported automatically and renamed to
`*.json.migrated` (the original stays as a backup).

The same job often shows up on more than one portal. Each job gets a
deduplication key (`app/services/dedup.py`): title + company + city (or
"remote"), ignoring accents, case and punctuation. When a second source
delivers a job with the same key, it is not inserted again: the new link is
added to the original job's `alsoOn`, and its ID becomes an alias. Jobs with
no identifiable company ("Confidencial", "Empresa não informada") are never
merged, because title + city alone produce false positives.

## Candidate profile (stage 10)

The **My profile** tab (`/profile`) holds who you are and what job you want:
contact details, summary, skills, experience, education, certifications,
languages, and job preferences (desired roles, seniority, contract type,
work mode, region, minimum salary, deal-breakers). It is the input for the
AI stages that follow (scoring, LinkedIn analysis, applications).

Two ways to fill it in, both reviewed by you before anything is saved:

| Import | How it works |
|---|---|
| **LinkedIn export ZIP** | LinkedIn › Settings › Data privacy › Get a copy of your data. The CSVs (`Profile`, `Positions`, `Education`, `Skills`, `Languages`, `Certifications`, `Email Addresses`, `PhoneNumbers`) are parsed directly; no AI, instant and exact. |
| **PDF** (any CV with selectable text, or LinkedIn's "Save to PDF") | `pypdf` extracts the text; email, phone and LinkedIn URL come from regexes; the rest is structured by the **local** model through Ollama (`qwen3:8b` by default). Nothing leaves the machine. Takes about a minute on an 8 GB GPU. |

After an import you choose **fill only empty fields** or **replace with the
imported data**. Two details that matter for quality on local hardware
(`app/services/ollama_client.py`): every field of the JSON schema sent to
Ollama is marked required (with optional fields the model returned empty
lists instead of extracting them), and the context is capped at 8k tokens so
the model fits entirely in VRAM (16k spilled to the CPU and took 2+ minutes).

## Job scoring (stage 11)

The **For you** tab (`/matches`) ranks stored jobs against the profile in two layers:

1. **Quick estimate** for every job, no AI, recomputed whenever the profile
   changes (`app/services/quick_score.py`): desired role vs title (up to 40),
   skills found in the job (up to 30), work mode / region (20), seniority (10).
   Any deal-breaker caps it at 15.
2. **AI assessment** for the best N by quick estimate, in the background
   (`app/services/scoring_service.py`): score 0–100, verdict, one-line reason,
   what you have (+) and what is missing (−). About 5–10 s per job on qwen3:8b.

Lessons that shaped it:

- **Most listings carry no description.** LinkedIn, InfoJobs and Indeed list
  only title, company and city (about 180 of 282 stored jobs). Scored on the
  title alone, the model invented requirements. Before assessing, each
  title-only job gets its full text from the job page
  (`app/services/job_details.py`): LinkedIn's `jobs-guest/.../jobPosting/{id}`,
  otherwise the page's JSON-LD `JobPosting`. Indeed blocks plain HTTP, so it
  uses the Scrapling browser on the mobile job page (stage 16). With real descriptions the ranking changed a lot: a "Backend
  Developer" at a large retailer turned out to require Java/Spring, and several
  "Node.js Developer (Remote)" posts were AI-training gigs.
- **Deal-breakers are matched in code, not by the model**, which flagged terms
  that were not in the job.
- The prompt forbids listing as a gap a skill the profile already has, and
  marks jobs whose description could not be fetched (the UI says so and offers
  "Re-assess").
- **Age filter**, 30 days by default: there is no point ranking a 7-month-old
  posting.

## LinkedIn analyzer (stage 12)

The **LinkedIn analysis** tab (`/linkedin`) answers three questions:

1. **What does the market ask for?** Terms (languages, frameworks, cloud,
   practices, plus your own skills) counted across the stored jobs most similar
   to what you look for (up to 60 with score ≥ 40, minus those the AI judged
   unrelated), each marked as present or not on your LinkedIn and on your CV.
   Plain counting, no AI (`app/services/linkedin_analysis.py`).
2. **Do LinkedIn and the CV agree?** Each import keeps a copy of what came from
   that source (`insights` table, migration 4), so the two can be compared
   after the profile is merged: jobs in one and not the other, different titles
   or dates for the same company, schools and skills missing on LinkedIn. A PDF
   made with LinkedIn's "Save to PDF" is recognized and counted as LinkedIn,
   not as the CV.
3. **What should I write?** The local model drafts a headline, an About section
   and bullets for each experience, from your data and the market terms.

Lessons that shaped it:

- **The model embellishes.** The first draft gave the candidate "CI/CD",
  "agile teams" and Python scripts that were nowhere in the data. The prompt
  now asks for one bullet per fact, and the code drops any sentence or bullet
  that names a known skill the candidate's data never mentions (the UI lists
  what was removed). The model still adds the odd vague phrase, so the page
  says it is a draft to review.
- **The model can't do date arithmetic.** Durations and total experience are
  computed in code and handed to the model as given.
- **Skills to add are computed, not generated**: skills the candidate has (CV or
  app profile) that are missing from the LinkedIn skill list.

## Resume panel and generator (stage 13)

The **Resume** tab (`/resume`) has two parts.

**Base resume.** Built from the profile and downloadable as **PDF** and
**Word**, in the format resume filters (ATS) read without mistakes: one column,
standard section titles (Resumo, Experiência profissional, Formação acadêmica,
Competências, Idiomas), real text in Arial, contacts in the body instead of the
page header, no tables, icons or photo. The PDF is printed by headless Chromium
from an HTML template (`app/services/resume_builder.py`); the Word file uses
`python-docx` with real heading styles. **"Test robot reading"** reads both
files back the way a parser does and confirms the name comes first and that the
email, every section and every company are there, in order.

**Seven-reviewer panel per job.** A port of a prompt the author already used in
big models: seven reviewers try to *reject* the resume for one job (from the
"For you" tab, or a pasted posting). The local 8B model loses track of seven
roles in one request, so the work is split:

1. **Reviewer 1, the automatic filter, is mostly code.** The job's keywords come
   from the vocabulary plus the model's list (dropping anything not actually in
   the posting). Each is checked against the CV as *has / missing / has under
   another name*; the model only proposes the "other name", and the snippet must
   exist in the CV. Format problems come from reading the original PDF like a
   parser: pages, images, icon glyphs, missing standard headings, column layout.
   Score = 85 × keyword coverage + 15 × format.
2. **Reviewers 2 to 7** (hiring manager, future boss, teammate, recruiter, rival
   candidate, owner) are separate requests, each blind to the others.
3. Problems are merged (deduplicated in code by word overlap), then a **new
   version** is written, re-scored by reviewers 1 and 2 (before → after), and 5
   interview questions are generated. 2 to 5 minutes per job, in the background.
4. **"Copy ready prompt"** puts the original prompt, filled with the CV and the
   job, on the clipboard for a big model.

Guardrails, each added after a test run showed the problem:

- The model claimed missing skills the CV had ("no PostgreSQL"). Complaints
  whose named skills all exist in the CV are dropped, and such skills are
  removed from the manager's "missed" list.
- Asked to "fix" a job that wants Java, the model wrote Java into the resume.
  The rewrite now gets an explicit "the candidate does NOT have" list, and any
  generated line naming a skill missing from the candidate's data, or whose
  content words mostly aren't in the CV, is dropped (and listed in the UI).
- The rewrite may only improve: any original fact that disappeared comes back,
  and keywords the original matched are kept, so the score can't drop because
  of the rewrite itself.
- `[PREENCHER: …]` placeholders are allowed for numbers and results only;
  numbers the candidate never wrote become placeholders.
- When the job still blocks the resume after the rewrite, the page says plainly
  that the missing items are skills, and rewording doesn't fix that.

## Application tracker (stage 14)

The **Applications** tab (`/applications`) is a board with five columns: Saved,
Applied, In process (interview, test), Offer, Closed (hired, rejected,
withdrew).

- Every job card in the app has **Save** and **Applied** buttons; once tracked,
  the card shows the current status instead. Jobs from outside the app (a
  referral, Gupy, a company site) are added by hand.
- Each application keeps the job's data at the time (so it survives the job
  leaving the database), a status history with notes, next step and date,
  contact, salary and notes.
- **"Applied with this version"** on a panel page (stage 13) links the
  application to the resume that was sent; the card gets a shortcut back to it.
- **Asks for action** when the next step's date arrives, or after 7 days in
  "Applied" with no answer and no next step set (time to follow up).
- Stats: active, sent this week, asking for action, and response rate (the share
  of sent applications that reached interview, test, offer or rejection; shown
  from 5 sent on, since fewer than that means nothing).

## Outbox: email applications with approval (stage 15)

The **Outbox** tab (`/outbox`) holds application e-mails written by the local
AI. **Nothing is sent until you approve it.**

- **"Prepare application"** on any job card fetches the full description when
  it is missing, looks for an e-mail address in the posting, and drafts the
  message: subject, two short paragraphs and your signature. The tab also lists
  the last 60 days of stored jobs whose posting has an e-mail address.
- The AI writes only the middle of the message (why this job, and what in your
  real experience matches it). Greeting, closing and signature come from code
  and your profile. The draft is in English when the posting is.
- **Guards against invention**, reusing the stage 13 rules: a sentence naming a
  technology your CV does not have is cut (and listed, so you can write it
  yourself if it is true), Portuguese sentences must share most of their words
  with your CV, numbers you never wrote become `[PREENCHER]`, and so does a
  duration ("3+ years") unless your CV has that number with that unit. Any
  `[PREENCHER]` left blocks sending.
- If the posting asks for a specific subject (`assunto: "..."`), it is used.
- **Attachment:** the resume rewritten by a panel for this job (stage 13) when
  there is one, otherwise the PDF you imported, otherwise the resume built from
  the profile; "View PDF" opens exactly what will be attached.
- **Approve and send** goes through Gmail SMTP (the account in `.env`), as plain
  text, with your name as sender and `Reply-To` set to the e-mail in your
  profile when it differs. Gmail keeps a copy in Sent.
- After sending, the job moves to **Applied** on the board with the recipient
  as contact and the resume linked. Jobs applied through a site (LinkedIn,
  Gupy, InfoJobs) use **Copy text** + **"Applied on the site"**; nothing there is
  automated, since that risks the account.
- **Safety:** a daily limit (`DAILY_SEND_LIMIT`, default 10); a job can only be
  applied to once; a send claims the draft inside a transaction, so a double
  click cannot send twice; a send interrupted by a restart comes back as a
  draft with a warning to check Gmail's Sent folder first.

## Reliable scraping (stage 16)

Job sites change without notice, and the scraper rarely raises an error: it just
stops returning jobs. Stage 16 makes that visible right away.

- **"Source health" tab** (`/sources`): every search, manual or alert, records
  per source when it ran, how long it took, how many jobs it returned and the
  error, if any (`sourceRuns` table, last 200 per source). A source turns
  **red** when its last search failed and **yellow** when it finished without
  error but with no jobs, which is how a changed site usually shows up. "Test
  now" runs the source right away with a broad term.
- Each source gets **150 seconds**. Past that it counts as a failure and does not
  hold up the other sources.
- **Tests** (`backend/tests`, `pytest` from `requirements-dev.txt`): each parser reads a real page saved in
  `tests/fixtures` and must extract at least 5 jobs with title, company and
  link. `pytest --live` hits the real sites. When a site changes on purpose,
  `python -m tests.capture_fixtures <source>` saves the new page.
- **Gupy** is a new source. The portal's search page carries the jobs as JSON
  (`__NEXT_DATA__`) with the full description, so they arrive ready for the AI.
  Filters by state and remote.
- **Trampos.co** was silently broken: its category pages started returning 404
  and the scraper ignored it. It now uses the site's own JSON API, with keyword
  search and salary.
- **Indeed** now has descriptions: the desktop job page asks for login, but the
  mobile one (`/m/viewjob`) still serves the JSON-LD. Indeed sometimes answers
  with the login screen, so it tries up to 3 times in the same session. It takes
  5 to 15 seconds per job and only runs when a job is about to be assessed.

## Daily dashboard, CSV and e-mail digest (stage 17)

- **Today** is now the home screen (`/`); live search moved to `/search`. The
  dashboard brings together:
  - **New jobs** (first seen in the last 24 h, 3 or 7 days), ordered by your
    profile score, leaving out jobs already on the board.
  - **Needs action:** overdue follow-ups, next steps in the coming 3 days,
    e-mails waiting for approval, jobs saved 3+ days ago without applying, and
    sources with problems.
  - **Still to set up:** resume, preferences, a saved search with alerts, Gmail,
    the daily digest, and searches older than 3 days. Each item disappears once done.
- **Export CSV** on "Stored jobs" and "Applications". The file uses `;` and a
  BOM, which is what Excel in Portuguese opens straight into columns. Cells
  starting with `=`, `+`, `-` or `@` get a leading `'` so the spreadsheet does
  not run them as formulas (CSV injection).
- **Daily digest** (Settings → Daily digest): the same dashboard by e-mail at the
  chosen hour (Brasília time). It can first run a search with the roles, region
  and work mode from your preferences (jobs from the last 7 days). With no new
  job and no pending action, that day's e-mail is skipped. "Send now" always
  sends. Settings live in the `appSettings` table.

## Look and feel

The UI follows the **Delfino UI** base shared by the author's projects:
`frontend/src/styles/tokens.css` and the fonts (Space Grotesk + IBM Plex Mono)
are copied unchanged from it, and `styles/jobfinder.css` adds the project's
own `--jf-*` tokens. Tailwind's palette is mapped to those tokens in
`index.css` (`bg-surface`, `text-ink`, `text-accent`, ...), so the dark
(default) and light themes switch with a single `data-theme` attribute.
Form controls use an explicit 10px radius because Delfino's `--radius-lg`
(18px, meant for cards) shares its name with Tailwind's `rounded-lg`.

## LearnFinder (certifications, courses, postgrad, college)

A separate tab (`/learn`) to find training by free-text topic (e.g. "red team",
"pentest") with a type filter and a price ceiling. Isolated from the jobs
domain: its own models (`Course`/`CourseFilter`), its own table and matcher
(`app/services/course_matcher.py`), and no email alerts (they make sense for
jobs that change daily, not for postgrad programs that change every few months).

| Source | Mechanism | Covers |
|---|---|---|
| **Udemy** | Scrapling (undetected browser) | Courses with real prices, native free filter. Always a completion certificate. Only queried when the type filter includes "course" (or is empty): Udemy has no real certifications/postgrad/college. |
| **Google search** | Scrapling, organic search (not the jobs widget, which is a different thing) | Covers postgrad/college/certification institutions that are in no closed catalog (Senac, Estácio, PUC, Cruzeiro do Sul, IESB, etc.). No structured price/certificate, so it shows as "check the site". Slower (resolves each link) and subject to Google rate limits under heavy use (then it returns empty, without an error). Skipped when the filter is "course" only (Udemy covers that better and faster). |
| **Curated** | Static dataset in `backend/data/curated_*.json` | ~18 certifications (CompTIA, ISC2, EC-Council, OffSec, TCM, INE, GIAC, ISACA) + ~8 Brazilian postgrad/college programs, maintained by hand. Prices are approximate when flagged. Loaded into storage on every boot; not a "live source". |

DIO was investigated and dropped: the whole catalog is behind a login (Keycloak),
with no anonymous browsing.

## Active sources

| Source | Mechanism | Covers |
|---|---|---|
| **Vagas.com** | SSR HTML (`vagas-em-{city}` / `vagas-de-{kw}-em-{city}`) | Brazil, all fields; better by city than by state |
| **InfoJobs BR** | SSR HTML (`/empregos-em-{state-slug}.aspx`) | Brazil, all fields; regional + home office |
| **Indeed Brasil** | Scrapling (undetected browser) | Brazil, all fields, **strong outside tech** (retail, food service, customer service) and **neighborhood/proximity** search (e.g. "Asa Norte, Brasília - DF") |
| **Trampos.co** | JSON API `/api/v2/opportunities` | Brazilian tech / communication / design |
| **LinkedIn (public)** | `jobs-guest` endpoint + Scrapling fallback (undetected browser) | Brazil + worldwide; fast guest endpoint + fallback on 429. The region is sent as free text; only Brazil's geoId is used (the state/city ones pointed to Manchester and Florence) |
| **We Work Remotely** | Official RSS per category | Remote worldwide, tech focus |
| **Remotive** | Public JSON API | Remote worldwide |
| **Gupy** | `__NEXT_DATA__` JSON from the portal search page | Brazilian generalist, large companies, full description |
| **Arbeitnow** | Public JSON API | EU / DACH + remote worldwide |
| Google Jobs | Playwright (off) | Closed to anonymous users since 2023 (rechecked 2026-08-30) |

## Neighborhood / specific-region search

No Brazilian portal filters by neighborhood natively (they all work by
city/state), **except Indeed**, whose location field takes free text and runs
a geocoded proximity search. To use it, type the neighborhood straight into
the "Region" field with on-site/hybrid mode (e.g. `Asa Norte, Brasília - DF`).
The job card may still show only "Brasília, DF" (Indeed doesn't expose the
neighborhood in the listing), but the results are already filtered by real
proximity; `matcher.py` recognizes this through an internal tag and doesn't
discard those jobs.

On the other sources (InfoJobs, Vagas.com), typing a neighborhood into Region
doesn't work: they only recognize state/capital and, when they don't recognize
the text, silently fall back to a nationwide search. Prefer state/capital there
("Distrito Federal", "Brasília-DF") and use Indeed for neighborhood granularity.

## Stack

- **Backend**: Python 3.13 + FastAPI + Pydantic v2 + httpx + selectolax + APScheduler
- **Browser automation** (optional, stage 6): Playwright + headless Chromium
- **Scrapling** (stage 7): "undetected" Chromium (patchright) via `StealthyFetcher`/`AsyncStealthySession`, used as the LinkedIn fallback on 429 and as the only engine for **Indeed Brasil** (which blocks direct scraping aggressively)
- **Storage**: SQLite (stdlib `sqlite3`) at `backend/data/jobfinder.db`, WAL mode, migrations via `user_version`
- **Frontend**: React 19 + Vite 6 + TypeScript + Tailwind 4 + react-router, Delfino UI tokens
- **Local AI** (stage 10): Ollama + `qwen3:8b`; `pypdf` for PDF text
- **Resume files** (stage 13): HTML → PDF via Playwright Chromium; `python-docx` for Word
- **Email** (stage 4): Gmail SMTP

## Running it (Windows)

### Easy mode: one click

1. Double-click `start.bat` in the project root.
   - Starts the backend (port 8765) and the frontend (port 5173) in separate windows
   - Opens `http://localhost:5173` in the browser automatically
2. To stop everything: double-click `stop.bat` (or close both windows).

### Manual mode: two terminals

**First-time setup:**

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m patchright install chromium

cd ..\frontend
npm install
```

> `patchright install chromium` downloads the Chromium used by Scrapling
> (LinkedIn fallback, Indeed, Udemy, Google search) and by `GoogleJobsScraper`
> (off by default), ~150 MB. The other scrapers need no browser at all.

**Run (every time):**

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

API at `http://127.0.0.1:8765` (docs at `/docs`). App at `http://localhost:5173`.

## Endpoints

| Method | Route | Description |
|---|---|---|
| GET  | `/health` | API status, sources, scheduler and email config |
| GET  | `/settings` | Masked SMTP status + scheduled jobs |
| GET  | `/sources` | Available job sources (scrapers) |
| GET  | `/sources/health` | Health of each source: status, last success, error, averages |
| POST | `/sources/{source}/check` | Runs one source now with a test term |
| GET  | `/dashboard/today?windowHours=` | Today dashboard: new jobs, actions, setup steps |
| GET/PUT | `/dashboard/digest` | Daily digest settings |
| POST | `/dashboard/digest/send-now` | Sends the digest now |
| GET  | `/export/jobs.csv?maxAgeDays=` | Jobs as CSV (0 = all) |
| GET  | `/export/applications.csv` | Applications as CSV |
| POST | `/scrape` | Live scrape with a `JobFilter`, then persist |
| POST | `/jobs/search` | Apply a filter to stored jobs only |
| GET  | `/jobs?limit=&offset=` | List stored jobs |
| GET  | `/filters` | List saved filters |
| POST | `/filters` | Create a saved filter |
| GET  | `/filters/{id}` | Read a filter |
| PATCH | `/filters/{id}` | Partially update a filter |
| DELETE | `/filters/{id}` | Delete a filter and its send history |
| POST | `/filters/{id}/run-now` | Run now (scrape + email if there are new jobs) |
| POST | `/filters/{id}/reset-sent` | Clear history so the next run treats every job as new |
| POST | `/filters/test-email` | Send a test email to validate credentials |
| GET  | `/course-sources` | Available LearnFinder sources |
| POST | `/courses/scrape` | Live course scrape with a `CourseFilter`, then persist |
| POST | `/courses/search` | Apply a filter to stored courses only |
| GET  | `/courses?limit=&offset=` | List stored courses |
| GET  | `/profile` | Read the candidate profile |
| PUT  | `/profile` | Save the candidate profile |
| GET  | `/profile/ai-status` | Whether Ollama and the configured model are available |
| POST | `/profile/import/linkedin` | Parse a LinkedIn export ZIP (multipart `file`), returns a draft |
| POST | `/profile/import/pdf` | Parse a PDF CV with the local model (multipart `file`), returns a draft |
| GET  | `/scores/ranked?limit=&offset=&minScore=&maxAgeDays=` | Jobs ranked against the profile |
| POST | `/scores/run` | Start background AI scoring of the best N (`{limit, maxAgeDays}`) |
| GET  | `/scores/status` | Progress of the background scoring |
| POST | `/scores/{jobId}/rescore` | Re-fetch the description and re-assess one job |
| GET  | `/linkedin/analysis` | Market terms vs LinkedIn/CV and LinkedIn x CV differences |
| GET  | `/linkedin/suggestions` | Last generated texts (or `null`) |
| POST | `/linkedin/suggestions` | Generate headline, About and experience texts with the local model |
| GET  | `/resume/base` | Resume built from the profile |
| POST | `/resume/render?format=pdf\|docx` | Resume file from a resume document |
| POST | `/resume/check` | Read the generated PDF and Word back like a parser |
| GET  | `/reviews` | Panel runs |
| POST | `/reviews` | Start a panel for `{jobId}` or a pasted `{jobTitle, company, jobText}` |
| GET  | `/reviews/{id}` | Panel result (polled while running) |
| PUT  | `/reviews/{id}/resume` | Save edits to the new version |
| GET  | `/reviews/{id}/prompt` | The original prompt filled with CV and job |
| DELETE | `/reviews/{id}` | Delete a panel run |
| GET  | `/applications` | Tracked applications, with follow-up flags |
| GET  | `/applications/stats` | Counts per status, sent this week, follow-ups due, response rate |
| POST | `/applications` | Track a job (`{jobId, status}`) or a manual entry (`{jobTitle, company, url}`); returns the existing one for a tracked job |
| PATCH | `/applications/{id}` | Change status (with note), next step, contact, notes, linked resume |
| DELETE | `/applications/{id}` | Stop tracking |
| GET  | `/outbox/status` | Sender, sent today vs daily limit, drafts waiting |
| GET  | `/outbox/drafts` | Drafts waiting and the send history |
| GET  | `/outbox/jobs-with-email` | Stored jobs (last 60 days) with an e-mail in the posting |
| POST | `/outbox/drafts` | Draft an application for `{jobId}` (returns the open draft if there is one) |
| PATCH | `/outbox/drafts/{id}` | Edit recipient, subject, body or attachment |
| GET  | `/outbox/drafts/{id}/attachment` | The PDF that will be attached |
| POST | `/outbox/drafts/{id}/send` | Approve and send; moves the job to Applied |
| POST | `/outbox/drafts/{id}/applied-elsewhere` | Mark as applied through the job site |
| DELETE | `/outbox/drafts/{id}` | Discard a draft that was not sent |

## Email setup (Gmail SMTP)

1. Turn on **2-Step Verification** on your Google account.
2. Create an **App Password** at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. Copy `backend/.env.example` to `backend/.env` and fill in:
   ```
   GMAIL_USER=your-email@gmail.com
   GMAIL_APP_PASSWORD=abcdefghijklmnop
   DEFAULT_RECIPIENT=default-recipient@gmail.com
   ```
4. Restart the backend and test it under **Settings → Send test email**.

Optional, for the local AI: `OLLAMA_URL` (default `http://127.0.0.1:11434`) and `OLLAMA_MODEL` (default `qwen3:8b`).
Optional, for the outbox: `DAILY_SEND_LIMIT` (default `10`) caps applications sent per day.

### Filter example (`POST /scrape`)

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

Field names are camelCase; enum values stay snake_case.

#### `locationMode` values:
- `"on_site_region"` + `region: "Brasília-DF"` → on-site in a specific region
- `"hybrid_region"` + `region: "Brasília-DF"` → hybrid
- `"remote_brazil"` → remote, restricted to Brazil
- `"remote_worldwide"` → remote from anywhere
- `"any"` → no location filter

#### `jobTypes`:
`full_time`, `part_time`, `freelance`, `contract`, `internship`, `temporary`

## Structure

```
JobFinder/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint + scheduler lifespan
│   │   ├── bootstrap.py             # Registers scrapers and opens the database
│   │   ├── config.py                # Settings from .env
│   │   ├── api/
│   │   │   ├── jobs.py              # /scrape, /jobs, /sources, /sources/health
│   │   │   ├── filters.py           # CRUD + run-now + test-email
│   │   │   ├── courses.py           # LearnFinder
│   │   │   ├── profile.py           # candidate profile + imports
│   │   │   ├── scores.py            # ranking + AI scoring
│   │   │   ├── linkedin.py          # LinkedIn analyzer
│   │   │   ├── resume.py            # resume files + seven-reviewer panel
│   │   │   ├── applications.py      # application tracker
│   │   │   ├── outbox.py            # application e-mails with approval
│   │   │   ├── dashboard.py         # today dashboard + daily digest
│   │   │   ├── exports.py           # jobs and applications CSV
│   │   │   └── settings.py          # /settings (SMTP + scheduler status)
│   │   ├── models/                  # job.py (Job, JobFilter, SavedFilter, enums) + course.py + profile.py
│   │   ├── scrapers/                # arbeitnow, infojobs, remotive,
│   │   │                            # vagas_com, trampos, weworkremotely,
│   │   │                            # linkedin, indeed, gupy, google_jobs (+ _playwright)
│   │   └── services/
│   │       ├── db.py                # SQLite connection + migrations
│   │       ├── legacy_import.py     # one-time import of the old JSON files
│   │       ├── dedup.py             # cross-source deduplication key
│   │       ├── storage.py           # jobs, filters, sent history, courses and profile
│   │       ├── linkedin_import.py   # LinkedIn export ZIP → profile draft
│   │       ├── pdf_import.py        # PDF text + local AI → profile draft
│   │       ├── ollama_client.py     # structured JSON from the local model
│   │       ├── quick_score.py       # AI-free estimate per job
│   │       ├── scoring_service.py   # AI assessment queue + ranking
│   │       ├── linkedin_analysis.py # market terms, LinkedIn x CV, suggested texts
│   │       ├── resume_builder.py    # resume → HTML/PDF/Word + read-back check
│   │       ├── resume_review.py     # seven-reviewer panel
│   │       ├── application_service.py # tracker, follow-ups, stats
│   │       ├── outbox_service.py    # drafts, anti-invention guards, sending, daily limit
│   │       ├── job_details.py       # full description from the job page
│   │       ├── matcher.py           # word boundaries, aliases, accent-insensitive
│   │       ├── scrape_service.py    # orchestrates scrapers
│   │       ├── source_health.py     # records every run per source + timeout + panel
│   │       ├── dashboard_service.py # builds the today dashboard
│   │       ├── digest_service.py    # daily e-mail digest
│   │       ├── export_service.py    # CSV for Excel in Portuguese
│   │       ├── settings_store.py    # app settings (appSettings)
│   │       ├── email_service.py     # Gmail SMTP + HTML templates
│   │       ├── alert_service.py     # scrape + dedup + email
│   │       └── scheduler.py         # async APScheduler
│   ├── data/                        # jobfinder.db (gitignored) + curated_*.json
│   ├── .env / .env.example
│   ├── tests/                       # pytest: saved-page parsers, health, --live
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx + main.tsx
│   │   ├── styles/                  # Delfino UI tokens.css + fonts + jobfinder.css
│   │   ├── api/                     # client.ts + types.ts (mirrors the backend)
│   │   ├── components/
│   │   │   ├── ui/                  # Button, Input, Modal, Card, Badge, etc.
│   │   │   ├── FilterForm.tsx
│   │   │   ├── SaveFilterModal.tsx
│   │   │   ├── JobCard.tsx + JobList.tsx
│   │   │   └── Layout.tsx
│   │   └── pages/
│   │       ├── TodayPage.tsx        # today dashboard (home)
│   │       ├── SearchPage.tsx       # live search + save as alert
│   │       ├── JobsPage.tsx         # stored jobs
│   │       ├── MatchesPage.tsx      # jobs ranked for you
│   │       ├── LinkedInPage.tsx     # LinkedIn analyzer
│   │       ├── ResumePage.tsx       # base resume + panel list
│   │       ├── ReviewPage.tsx       # one panel run
│   │       ├── ApplicationsPage.tsx # application board
│   │       ├── OutboxPage.tsx       # approval queue and send history
│   │       ├── ProfilePage.tsx      # candidate profile + imports
│   │       ├── FiltersPage.tsx      # saved filters + actions
│   │       ├── SourcesPage.tsx      # source health
│   │       └── SettingsPage.tsx     # SMTP + scheduler
│   ├── index.html
│   ├── vite.config.ts               # proxies /api -> backend
│   └── package.json
├── README.md                        # English
└── README-pt-BR.md
```

## Adding a new source

1. Create `backend/app/scrapers/my_source.py` inheriting from `BaseScraper`.
2. Set `sourceId`, `name`, `description` (and optionally `enabled = False` if it isn't ready to be on by default).
3. Implement `async def fetch(self, jobFilter: JobFilter) -> list[Job]`.
4. Register it in `app/bootstrap.py` and add the ID to `JobSource` in `app/models/job.py`.
5. Add the ID and label to `frontend/src/api/types.ts` (`JobSource` + `SOURCE_LABELS`).
6. Keep parsing in a pure function, save a real page in `backend/tests/fixtures` and add it to `PARSERS` in `tests/test_scrapers.py`.

If the source needs JavaScript, import `browserPage` from `app/scrapers/_playwright.py`: it already handles the Chromium lifecycle, user agent, viewport and blocking of images/fonts.

The `BaseScraper` interface is simple: take a `JobFilter`, filter on the source side as best you can, return normalized `Job`s. `matcher.applyFilter()` runs afterwards to keep things consistent (keywords, exclusions, strict vs hybrid location, etc.).
