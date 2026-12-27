"""Deterministic matching, independent of the database and optional model."""
import re

from backend.services.eligibility import contains, indian_location, location_terms

FAMILIES = {
    "software": ("software", "developer", "sde", "swe", "backend", "frontend",
                 "fullstack", "programmer", "application engineer", "sw engineer",
                 "ui engineer", "dotnet engineer", ".net engineer", "spring boot development"),
    "data": ("data", "analytics", "business intelligence", "power bi"),
    "security": ("security", "soc", "cybersecurity", "infosec"),
    "ai": ("ai", "ml", "machine learning", "artificial intelligence", "genai", "llm"),
}
NON_DEV = re.compile(
    r"\b(sales|recruiter|recruitment|account executive|business development|"
    r"technical writer|marketing|talent acquisition|customer support|trainer)\b"
)
NORMALIZE = (
    (r"\b(front|back)[ -]+end\b", r"\1end"),
    (r"\bfull[ -]+stack\b", "fullstack"),
    (r"\bcyber[ -]+security\b", "cybersecurity"),
    (r"\bmachine learning\b", "ml"),
    (r"\bartificial intelligence\b", "ai"),
    (r"\bengineering\b", "engineer"),
    (r"\bnode\.?js\b", "nodejs"),
    (r"\breact\.?js\b", "react"),
)


def normalize(value):
    value = re.sub(r"[-–—_/]+", " ", value.casefold())
    for pattern, replacement in NORMALIZE:
        value = re.sub(pattern, replacement, value)
    return " ".join(value.split())


def role_matches(title, requested):
    title = normalize(title)
    for role in requested:
        role = normalize(role)
        if not role:
            continue
        terms = [t for t in role.split() if t not in
                 {"junior", "associate", "graduate", "fresher", "entry", "level"}]
        if NON_DEV.search(title) and not NON_DEV.search(role):
            continue
        if terms in (["software"], ["software", "engineer"], ["software", "developer"], ["sde"], ["swe"]):
            if re.search(r"\b(?:qa|testers?|testing|quality assurance|test engineer|in test|engineer test|support|help desk)\b", title):
                continue
        if contains(title, role):
            return True
        if terms in (["software", "engineer"], ["software", "developer"], ["sde"], ["swe"]):
            terms = ["software"]
        if terms and all(
            any(contains(title, alias) for alias in FAMILIES.get(term, (term,)))
            for term in terms
        ):
            return True
    return False


def location_fit(location, places, is_remote, allow_remote):
    """Return both eligibility and local preference for ranking."""
    if not places:
        return True, False
    local = any(any(contains(location, term) for term in location_terms(p)) for p in places)
    india = indian_location(location)
    if any(p.casefold() == "india" for p in places):
        local |= india
    excluded = re.search(r"\b(?:except|excluding|outside|not available in|not open to)\s+(?:of\s+)?india\b", location, re.I)
    if excluded and any(indian_location(p) for p in places):
        return False, False
    remote = is_remote and allow_remote and (india or contains(location, "worldwide"))
    return local or remote, local


def skill_fit(shared_count, mentioned_count):
    # Smooth small samples so one generic skill doesn't beat a strong multi-skill match.
    return shared_count / (mentioned_count + 2)
