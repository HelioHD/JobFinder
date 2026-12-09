from __future__ import annotations

from app.models.course import Course, CourseFilter
from app.services.dedup import stripAccents
from app.services.matcher import SHORT_DESCRIPTION_CHARS, matchesKeyword

# The job matcher's TECH_ALIASES cover languages/frameworks; courses need security-themed aliases.
SECURITY_ALIASES: dict[str, list[str]] = {
    "pentest": ["pentest", "penetration testing", "teste de invasao", "teste de intrusao"],
    "red team": ["red team", "redteam", "red-team"],
    "blue team": ["blue team", "blueteam", "blue-team"],
    "ceh": ["ceh", "ethical hacking", "hacker etico", "hacking etico"],
    "oscp": ["oscp"],
    "seguranca": ["seguranca da informacao", "cibersegurança", "ciberseguranca", "seguranca"],
    "soc": ["soc", "security operations center"],
}


def expandSecurityKeyword(keyword: str) -> list[str]:
    term = stripAccents(keyword.strip().lower())
    for canonical, variants in SECURITY_ALIASES.items():
        plainVariants = [stripAccents(variant) for variant in variants]
        if term == stripAccents(canonical) or term in plainVariants:
            return plainVariants
    return [term]


def keywordHaystack(course: Course, scope: str) -> str:
    tags = " ".join(course.themeTags)
    if scope == "title_only":
        return f"{course.title} {tags}"
    if scope == "everywhere":
        return " ".join([course.title, course.provider, course.description, tags])
    return f"{course.title} {tags} {(course.description or '')[:SHORT_DESCRIPTION_CHARS]}"


def matchesAnyVariant(haystack: str, keyword: str) -> bool:
    return any(matchesKeyword(haystack, term) for term in expandSecurityKeyword(keyword))


def matches(course: Course, courseFilter: CourseFilter) -> bool:
    if courseFilter.keywords:
        haystack = keywordHaystack(course, courseFilter.keywordScope)
        combine = all if courseFilter.keywordMatch == "all" else any
        if not combine(matchesAnyVariant(haystack, keyword) for keyword in courseFilter.keywords):
            return False

    if courseFilter.courseTypes and course.courseType not in courseFilter.courseTypes:
        return False
    # Unknown price/certificate (None, e.g. web search) is kept: the filter can neither confirm nor deny it.
    if courseFilter.maxPrice is not None and course.price is not None and course.price > courseFilter.maxPrice:
        return False
    if courseFilter.requireCertificate and course.hasCertificate is False:
        return False
    if courseFilter.sources and course.source not in courseFilter.sources:
        return False
    return True


def applyFilter(courses: list[Course], courseFilter: CourseFilter) -> list[Course]:
    filtered = [course for course in courses if matches(course, courseFilter)]
    if courseFilter.sortBy == "price_asc":
        filtered.sort(key=lambda course: course.price if course.price is not None else float("inf"))
    elif courseFilter.sortBy == "price_desc":
        filtered.sort(key=lambda course: course.price if course.price is not None else -1.0, reverse=True)
    elif courseFilter.sortBy == "rating_desc":
        filtered.sort(key=lambda course: (course.rating is not None, course.rating or 0), reverse=True)
    return filtered[: courseFilter.limit]
