import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Gavel, RefreshCw, Sparkles } from "lucide-react";
import { ApiError, resumeApi, scoreApi } from "../api/client";
import type {
  RankedJob,
  RankedJobsResponse,
  ScoringStatus,
} from "../api/scoreTypes";
import { JobCard } from "../components/JobCard";
import { ScoreBadge, ScoreDetails } from "../components/ScorePanel";
import { Button } from "../components/ui/Button";
import { Card, CardBody } from "../components/ui/Card";
import { Select } from "../components/ui/Select";

const PAGE_SIZE = 20;
const BATCH_OPTIONS = [10, 30, 60, 120];
const SECONDS_PER_JOB = 9;

export function MatchesPage() {
  const [data, setData] = useState<RankedJobsResponse | null>(null);
  const [status, setStatus] = useState<ScoringStatus | null>(null);
  const [minScore, setMinScore] = useState(0);
  const [maxAgeDays, setMaxAgeDays] = useState(30);
  const [offset, setOffset] = useState(0);
  const [batch, setBatch] = useState(30);
  const [error, setError] = useState<string | null>(null);
  const [rescoring, setRescoring] = useState<string | null>(null);
  const poller = useRef<number | null>(null);
  const navigate = useNavigate();
  const [openingBanca, setOpeningBanca] = useState<string | null>(null);

  const load = useCallback(
    async (nextOffset: number, nextMin: number, nextAge: number) => {
      try {
        setData(await scoreApi.ranked(PAGE_SIZE, nextOffset, nextMin, nextAge));
        setOffset(nextOffset);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    },
    [],
  );

  const pollStatus = useCallback(async () => {
    const current = await scoreApi.status();
    setStatus(current);
    if (!current.running && poller.current) {
      window.clearInterval(poller.current);
      poller.current = null;
      load(0, minScore, maxAgeDays);
    }
  }, [load, minScore, maxAgeDays]);

  useEffect(() => {
    load(0, 0, 30);
    scoreApi.status().then((current) => {
      setStatus(current);
      if (current.running)
        poller.current = window.setInterval(pollStatus, 3000);
    });
    return () => {
      if (poller.current) window.clearInterval(poller.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startScoring = async () => {
    setError(null);
    try {
      setStatus(await scoreApi.run(batch, maxAgeDays));
      poller.current = window.setInterval(pollStatus, 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  };

  const openBanca = async (jobId: string) => {
    setOpeningBanca(jobId);
    setError(null);
    try {
      const review = await resumeApi.startReview({ jobId });
      navigate(`/resume/review/${review.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setOpeningBanca(null);
    }
  };

  const rescore = async (jobId: string) => {
    setRescoring(jobId);
    setError(null);
    try {
      const updated = await scoreApi.rescore(jobId);
      setData(
        (current) =>
          current && {
            ...current,
            items: current.items.map((item) =>
              item.job.id === jobId ? updated : item,
            ),
          },
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setRescoring(null);
    }
  };

  const changeMin = (value: number) => {
    setMinScore(value);
    load(0, value, maxAgeDays);
  };

  const changeAge = (value: number) => {
    setMaxAgeDays(value);
    load(0, minScore, value);
  };

  const running = status?.running ?? false;
  const hasPrev = offset > 0;
  const hasNext = data ? offset + PAGE_SIZE < data.total : false;

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">
          02 · Para você
        </p>
        <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">
          Vagas que combinam com você
        </h1>
        <p className="mt-1 max-w-[65ch] text-sm text-ink-soft">
          Toda vaga coletada recebe uma estimativa rápida pelo seu perfil. As
          melhores podem ser avaliadas pela IA local, que lê a descrição
          completa e diz o que você tem e o que falta.
        </p>
      </header>

      {data && !data.profileReady ? (
        <Card>
          <CardBody>
            <p className="text-sm text-ink">
              Preencha seu perfil primeiro (pelo menos os cargos desejados ou as
              competências).
            </p>
            <Link
              to="/profile"
              className="mt-2 inline-block text-sm text-accent underline-offset-2 hover:underline"
            >
              Ir para Meu perfil →
            </Link>
          </CardBody>
        </Card>
      ) : (
        <Card>
          <CardBody className="flex flex-col gap-4">
            <div className="flex flex-wrap items-end gap-4">
              <div className="flex gap-8">
                <div>
                  <p className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
                    Vagas
                  </p>
                  <p className="font-mono text-[26px] font-medium tabular-nums text-ink">
                    {data?.total ?? "–"}
                  </p>
                </div>
                <div>
                  <p className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
                    Avaliadas pela IA
                  </p>
                  <p className="font-mono text-[26px] font-medium tabular-nums text-ink">
                    {data?.scoredByAi ?? "–"}
                  </p>
                </div>
              </div>
              <div className="ml-auto flex flex-wrap items-end gap-3">
                <label className="flex flex-col gap-1.5">
                  <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
                    Publicadas
                  </span>
                  <Select
                    value={maxAgeDays}
                    onChange={(e) => changeAge(Number(e.target.value))}
                    className="w-40"
                  >
                    <option value={7}>Últimos 7 dias</option>
                    <option value={30}>Últimos 30 dias</option>
                    <option value={90}>Últimos 90 dias</option>
                    <option value={0}>Qualquer data</option>
                  </Select>
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
                    Nota mínima
                  </span>
                  <Select
                    value={minScore}
                    onChange={(e) => changeMin(Number(e.target.value))}
                    className="w-36"
                  >
                    <option value={0}>Todas</option>
                    <option value={40}>40+</option>
                    <option value={65}>65+ (vale tentar)</option>
                    <option value={85}>85+ (forte)</option>
                  </Select>
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
                    Avaliar com IA
                  </span>
                  <Select
                    value={batch}
                    onChange={(e) => setBatch(Number(e.target.value))}
                    className="w-56"
                    disabled={running}
                  >
                    {BATCH_OPTIONS.map((size) => (
                      <option key={size} value={size}>
                        {size} melhores · ~
                        {Math.ceil((size * SECONDS_PER_JOB) / 60)} min
                      </option>
                    ))}
                  </Select>
                </label>
                <Button
                  leftIcon={<Sparkles className="h-4 w-4" />}
                  onClick={startScoring}
                  loading={running}
                >
                  {running ? "Avaliando…" : "Avaliar"}
                </Button>
              </div>
            </div>

            {running && status && (
              <div className="flex flex-col gap-2">
                <div className="h-1.5 overflow-hidden rounded-full bg-raised">
                  <div
                    className="h-full rounded-full bg-brand transition-[width]"
                    style={{
                      width: `${status.total ? (status.done / status.total) * 100 : 0}%`,
                    }}
                  />
                </div>
                <p className="font-mono text-xs text-muted">
                  {status.total
                    ? `${status.done}/${status.total} · ${status.currentTitle}`
                    : "Preparando…"}
                </p>
              </div>
            )}
            {!running && status?.finishedAt && status.total > 0 && (
              <p className="font-mono text-xs text-muted">
                Última rodada: {status.done - status.failed} avaliadas,{" "}
                {status.enriched} com descrição buscada na página da vaga
                {status.failed ? `, ${status.failed} com erro` : ""}.
              </p>
            )}
            {status?.lastError && (
              <p className="text-sm text-danger">{status.lastError}</p>
            )}
          </CardBody>
        </Card>
      )}

      {error && (
        <p className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}

      {data?.profileReady && data.total === 0 && (
        <Card>
          <CardBody>
            <p className="text-sm text-ink">
              Nenhuma vaga nesse período. Faça uma busca nova em{" "}
              <Link
                to="/"
                className="text-accent underline-offset-2 hover:underline"
              >
                Buscar
              </Link>{" "}
              ou aumente o período.
            </p>
          </CardBody>
        </Card>
      )}

      <div className="flex flex-col gap-4">
        {data?.items.map((item: RankedJob) => (
          <JobCard
            key={item.job.id}
            job={item.job}
            aside={
              <ScoreBadge score={item.score} finalScore={item.finalScore} />
            }
            actions={
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                  loading={rescoring === item.job.id}
                  disabled={
                    running || (rescoring !== null && rescoring !== item.job.id)
                  }
                  onClick={() => rescore(item.job.id)}
                >
                  {item.score.ai ? "Reavaliar" : "Avaliar esta"}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={<Gavel className="h-3.5 w-3.5" />}
                  loading={openingBanca === item.job.id}
                  disabled={openingBanca !== null}
                  onClick={() => openBanca(item.job.id)}
                >
                  Banca do currículo
                </Button>
              </>
            }
          >
            <ScoreDetails score={item.score} />
          </JobCard>
        ))}
      </div>

      {data && data.total > PAGE_SIZE && (
        <div className="flex items-center justify-between">
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasPrev}
            onClick={() => load(offset - PAGE_SIZE, minScore, maxAgeDays)}
          >
            Anterior
          </Button>
          <span className="font-mono text-xs text-muted">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, data.total)} de{" "}
            {data.total}
          </span>
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasNext}
            onClick={() => load(offset + PAGE_SIZE, minScore, maxAgeDays)}
          >
            Próxima
          </Button>
        </div>
      )}
    </div>
  );
}
