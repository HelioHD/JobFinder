from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from app.models.job import Job, JobFilter, LocationMode, Seniority
from app.services.dedup import stripAccents

# 'js' and 'ts' are left out on purpose: they would match Vue.js, Next.js, ts.json...
TECH_ALIASES: dict[str, list[str]] = {
    "node": ["node", "nodejs", "node.js", "node js"],
    "javascript": ["javascript", "ecmascript"],
    "typescript": ["typescript"],
    "react": ["react", "reactjs", "react.js", "react native"],
    "vue": ["vue", "vuejs", "vue.js"],
    "angular": ["angular", "angularjs", "angular.js"],
    "next": ["nextjs", "next.js"],
    "nuxt": ["nuxtjs", "nuxt.js"],
    "svelte": ["svelte", "sveltekit"],
    "python": ["python"],
    "django": ["django"],
    "flask": ["flask"],
    "fastapi": ["fastapi", "fast api"],
    "ruby": ["ruby"],
    "rails": ["rails", "ruby on rails"],
    "go": ["go", "golang"],
    "rust": ["rust"],
    "java": ["java"],
    "kotlin": ["kotlin"],
    "swift": ["swift"],
    "csharp": ["c#", "csharp", "c-sharp", ".net", "dotnet"],
    "cpp": ["c++", "cpp", "c plus plus"],
    "php": ["php"],
    "laravel": ["laravel"],
    "symfony": ["symfony"],
    "scala": ["scala"],
    "elixir": ["elixir"],
    "erlang": ["erlang"],
    "haskell": ["haskell"],
    "perl": ["perl"],
    "r": ["r language", "r lang"],
    "sql": ["sql"],
    "postgres": ["postgres", "postgresql", "psql"],
    "mysql": ["mysql"],
    "mongodb": ["mongodb", "mongo"],
    "redis": ["redis"],
    "kafka": ["kafka"],
    "kubernetes": ["kubernetes", "k8s"],
    "docker": ["docker"],
    "aws": ["aws", "amazon web services"],
    "azure": ["azure"],
    "gcp": ["gcp", "google cloud"],
    "terraform": ["terraform"],
    "frontend": ["frontend", "front-end", "front end"],
    "backend": ["backend", "back-end", "back end"],
    "fullstack": ["fullstack", "full-stack", "full stack"],
    "devops": ["devops", "dev ops"],
    "qa": ["qa", "quality assurance", "qualidade"],
    "data": ["data", "data engineer", "data scientist", "dados"],
    "ml": ["machine learning", "ml", "ai", "artificial intelligence"],
    "mobile": ["mobile", "android", "ios"],
}

PLACE_STOPWORDS = {"de", "do", "da", "dos", "das", "e"}
NATIONAL_HINTS = ("todo brasil", "brasil todo", "brasil", "nacional", "anywhere", "worldwide")
SHORT_DESCRIPTION_CHARS = 250


def buildVariantIndex() -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for canonical, variants in TECH_ALIASES.items():
        forms = list(dict.fromkeys(form.lower() for form in [*variants, canonical]))
        for form in forms:
            index.setdefault(form, [])
            index[form] = list(dict.fromkeys([*index[form], *forms]))
    return index


VARIANT_INDEX = buildVariantIndex()


def expandKeyword(keyword: str) -> list[str]:
    term = keyword.strip().lower()
    if not term:
        return []
    return VARIANT_INDEX.get(term, [term])


def containsTerm(haystack: str, term: str) -> bool:
    # A custom boundary instead of \b, which fails around symbols like c#, c++ and node.js.
    if not term:
        return False
    plainHaystack = stripAccents(haystack)
    plainTerm = stripAccents(term)
    if plainTerm in {"c#", "c++"}:
        pattern = r"(?:^|[^\w])" + re.escape(plainTerm) + r"(?:$|[^\w])"
    else:
        pattern = r"(?<!\w)" + re.escape(plainTerm) + r"(?!\w)"
    return re.search(pattern, plainHaystack, re.IGNORECASE) is not None


def matchesKeyword(haystack: str, keyword: str) -> bool:
    return any(containsTerm(haystack, term) for term in expandKeyword(keyword))


def keywordHaystack(job: Job, scope: str) -> str:
    tags = " ".join(job.tags)
    if scope == "title_only":
        return f"{job.title} {tags}"
    if scope == "everywhere":
        return f"{job.title} {job.company} {job.description} {tags}"
    # Only the start of the description: techs listed as "nice to have" further down are noise.
    return f"{job.title} {tags} {job.description[:SHORT_DESCRIPTION_CHARS]}"


def regionTokens(region: str) -> list[str]:
    tokens: list[str] = []
    for part in re.split(r"[-/, ]+", region.strip().lower()):
        if part and part not in PLACE_STOPWORDS:
            tokens.append(part)
            plain = stripAccents(part)
            if plain != part:
                tokens.append(plain)
    # Job locations show "Brasília - DF" or the administrative region, never "Distrito Federal".
    if "distrito" in tokens and "federal" in tokens:
        tokens.extend(["brasilia", "df"])
    return tokens


def matchesLocation(job: Job, jobFilter: JobFilter) -> bool:
    mode = jobFilter.locationMode
    if mode == LocationMode.ANY:
        return True
    if mode == LocationMode.REMOTE_WORLDWIDE:
        return job.isRemote
    if mode == LocationMode.REMOTE_BRAZIL:
        if not job.isRemote:
            return False
        location = job.location.lower()
        return location == "" or any(
            hint in location for hint in ("brasil", "brazil", " br", "anywhere", "worldwide", "latam", "todo")
        )
    if not jobFilter.region:
        return True
    # Tags are included because proximity-searching sources (Indeed) stamp the searched region there.
    location = stripAccents(f"{job.location} {' '.join(job.tags)}".lower())
    if any(len(token) >= 2 and stripAccents(token) in location for token in regionTokens(jobFilter.region)):
        return True
    return (
        mode == LocationMode.HYBRID_REGION
        and job.isRemote
        and any(hint in location or location == "" for hint in NATIONAL_HINTS)
    )


def matchesRecency(job: Job, days: int | None) -> bool:
    if not days:
        return True
    reference = job.sortDate
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    return reference >= datetime.now(timezone.utc) - timedelta(days=days)


def matches(job: Job, jobFilter: JobFilter) -> bool:
    if jobFilter.keywords:
        haystack = keywordHaystack(job, jobFilter.keywordScope)
        combine = all if jobFilter.keywordMatch == "all" else any
        if not combine(matchesKeyword(haystack, keyword) for keyword in jobFilter.keywords):
            return False

    if jobFilter.excludeKeywords:
        everything = keywordHaystack(job, "everywhere")
        if any(matchesKeyword(everything, keyword) for keyword in jobFilter.excludeKeywords):
            return False

    if jobFilter.jobTypes and job.jobTypes and not set(job.jobTypes) & set(jobFilter.jobTypes):
        return False
    if (
        jobFilter.seniorities
        and job.seniority != Seniority.UNKNOWN
        and job.seniority not in jobFilter.seniorities
    ):
        return False
    if jobFilter.sources and job.source not in jobFilter.sources:
        return False
    return matchesLocation(job, jobFilter) and matchesRecency(job, jobFilter.postedWithinDays)


def applyFilter(jobs: list[Job], jobFilter: JobFilter) -> list[Job]:
    filtered = [job for job in jobs if matches(job, jobFilter)]
    if jobFilter.sortBy == "recent":
        filtered.sort(key=lambda job: job.sortDate, reverse=True)
    return filtered[: jobFilter.limit]
