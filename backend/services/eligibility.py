"""Convert source evidence into searchable fields, including older listings."""

import re
from html import unescape

VERSION = 5

EARLY = "Fresher / 0–2 years"
EXPERIENCED = "Experienced"
UNKNOWN = "Experience unspecified"
INTERN = "Internship"
LEVELS = (EARLY, INTERN, EXPERIENCED, UNKNOWN)

CITY_ALIASES = {
    "Visakhapatnam": ("visakhapatnam", "vizag"),
    "Vijayawada": ("vijayawada",),
    "Guntur": ("guntur",),
    "Tirupati": ("tirupati",),
    "Andhra Pradesh": ("andhra pradesh", "vizag", "visakhapatnam", "vijayawada", "guntur", "tirupati"),
    "Hyderabad": ("hyderabad", "secunderabad"),
    "Bengaluru": ("bengaluru", "bangalore"),
    "Mumbai": ("mumbai", "bombay"),
    "Pune": ("pune",),
    "Chennai": ("chennai", "madras"),
    "Delhi NCR": ("delhi", "gurgaon", "gurugram", "noida"),
    "Kolkata": ("kolkata",),
    "Kochi": ("kochi", "cochin"),
    "Ahmedabad": ("ahmedabad",),
    "Indore": ("indore",),
}
SKILLS = (
    "Python",
    "JavaScript",
    "TypeScript",
    "C++",
    "C#",
    ".NET",
    "Java",
    "React",
    "SQL",
    "Power BI",
    "Excel",
    "FastAPI",
    "Django",
    "AWS",
    "Azure",
    "GCP",
    "Git",
    "Linux",
    "Go",
    "Docker",
    "Kubernetes",
    "Node.js",
    "Machine Learning",
    "Data Analysis",
    "MongoDB",
    "PostgreSQL",
    "Rust",
    "Cybersecurity",
    "Networking",
    "SIEM",
    "Spring Boot", "TensorFlow", "PyTorch", "Spark", "Airflow", "Tableau", "Kotlin", "Angular", "Vue", "Django REST Framework", "Selenium", "MySQL", "Redis", "Pandas", "NumPy", "Azure DevOps",
    "LangChain", "LangGraph", "LLM", "RAG", "pgvector", "Snowflake",
    "Microsoft Fabric", "Terraform", "Flask", "Next.js", "REST API",
    "HTML",
    "CSS",
)
YEARS = re.compile(
    r"\b(\d{1,2})(?:\s*(?:[-–—]|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?|yoe)\b", re.I
)
SENIOR = r"\b(senior|expert|distinguished|sr\.?|staff|principal|director|head|lead|manager|supervisor|architect|(?:analyst|developer|specialist|engineer|consultant)[- ]+(?:ii|iii|iv|v|vi|[2-9])|(?:sde|swe)[- ]*(?:ii|iii|iv|[2-9]))\b"
ENTRY = r"\b(freshers?|graduates?|junior|jr|trainee|entry[- ]level|associate|apprentice|sde[- ]?(?:i|1)|engineer[- ]+i)\b"


def contains(text, term):
    return bool(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I))


def skills_in(text):
    aliases = {"REST API": ("REST APIs", "RESTful APIs", "RESTful API"),
               "Next.js": ("NextJS",), "LLM": ("LLMs", "large language models"),
               "Go": ("Golang",), "React": ("ReactJS", "React.js"), "Node.js": ("NodeJS", "Node JS"),
               "Machine Learning": ("ML",), "PostgreSQL": ("Postgres",), "Power BI": ("PowerBI",)}
    found = []
    for skill in SKILLS:
        labels = (skill, *aliases.get(skill, ()))
        if skill == "Go":
            if re.search(r"\bGo\b(?![- ](?:to|live|ahead)\b)", text) or contains(text, "Golang"):
                found.append(skill)
        elif any(contains(text, label) for label in labels):
            found.append(skill)
    return found


def profile_skills(resume):
    """Respect the candidate’s saved list, including manual corrections."""
    if not resume:
        return {}
    labels = resume.skills
    return {s.strip().casefold(): s.strip() for s in labels if s.strip()}


def plain_text(value):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(value or ""))).strip()


def required_years(title, description):
    title = title or ""
    description = plain_text(description)
    years = [int(m[1]) for m in YEARS.finditer(title)]
    # Only use experience requirements. Company age or years of education are unrelated.
    for clause in re.split(r"[.;!?\n]", description):
        for m in YEARS.finditer(clause):
            before = clause[max(0, m.start() - 50):m.start()]
            after = clause[m.end():m.end() + 55]
            if re.match(r"\s*(?:of\s+)?(?:age|education|schooling|study|college|degree|old|ago|in business)\b", after, re.I):
                continue
            if re.search(r"\b(?:up to|at most|maximum|max)\s*:?\s*$", before, re.I):
                continue
            if re.search(r"\b(?:preferred|optional|nice to have|a plus)\b", after.split(",")[0], re.I):
                continue
            if (re.search(r"experience|minimum|required|at least|\bexp\b", before + after, re.I)
                    or "yoe" in m[0].lower() or "+" in m[0]):
                years.append(int(m[1]))
    return max(years) if years else None


FRESH = re.compile(
    r"\bfreshers?\s+(?:can apply|welcome|eligible|are welcome)|"
    r"\bno (?:prior |previous |work )*experience (?:is )?(?:required|necessary|needed)\b",
    re.I,
)


NO_FRESHERS = re.compile(
    r"\b(?:no freshers?|freshers? (?:are )?not (?:eligible|allowed|accepted)|experienced candidates only)\b",
    re.I,
)


def experience_band(title, description, supplied=""):
    minimum = required_years(title, description)
    if NO_FRESHERS.search((title or "") + " " + plain_text(description)):
        return EXPERIENCED
    if (minimum is not None and minimum > 2) or re.search(SENIOR, YEARS.sub("", title), re.I) or (
        supplied == EXPERIENCED or re.search(SENIOR, supplied or "", re.I)
    ):
        return EXPERIENCED
    if re.search(r"\bintern(?:ship)?\b", title, re.I):
        return INTERN
    if (
        minimum is not None
        or re.search(ENTRY, title, re.I)
        or FRESH.search(plain_text(description))
    ):
        return EARLY
    if supplied in LEVELS:
        return supplied
    if re.search(ENTRY, supplied or "", re.I):
        return EARLY
    return UNKNOWN


def location_terms(location):
    name = location.strip().casefold()
    for city, aliases in CITY_ALIASES.items():
        if name == city.casefold() or name in aliases:
            return aliases
    return (name,)


def indian_location(location):
    return contains(location, "India") or any(
        contains(location, alias)
        for aliases in CITY_ALIASES.values()
        for alias in aliases
    )


YEAR_LIST = r"20\d{2}(?:\s*(?:,|/|&|\band\b|\bor\b)\s*(?:and\s+)?20\d{2})*"
BATCH = re.compile(
    rf"\b(?:batch(?:es)?|graduation year|year of (?:passing|graduation)|yop|graduated in)"
    rf"\s*(?:of|:|-)?\s*({YEAR_LIST})\b|"
    rf"\b({YEAR_LIST})\s+(?:batch(?:es)?|graduates?|pass[ -]?outs?)\b", re.I,
)


def graduation_years(text):
    """Only extract explicit cohorts. Dates and programme names are not evidence."""
    years = set()
    text = plain_text(text)
    for match in BATCH.finditer(text):
        context = text[max(0, match.start() - 20):match.start()]
        if re.search(r"\b(?:except|excluding|exclude|not)\s*$", context, re.I):
            continue
        if re.match(r"\s+(?:are\s+)?(?:not eligible|excluded|cannot apply)\b", text[match.end():], re.I):
            continue
        years.update(int(y) for y in re.findall(r"20\d{2}", match[1] or match[2]))
    return sorted(years)


def enrich(job):
    # A source link is not a skill or a job requirement.
    description = job.description
    if description.startswith("View full description on LinkedIn"):
        description = ""
    job.seniority_level = experience_band(
        job.title, description, job.seniority_level
    )
    job.skills_required = list(
        dict.fromkeys(
            [
                *job.skills_required,
                *skills_in(job.title + " " + plain_text(description)),
            ]
        )
    )
    job.normalized_fields["minimum_years"] = required_years(job.title, description)
    job.normalized_fields["freshers"] = bool(re.search(
        r"\b(?:freshers?|graduate|intern(?:ship)?|trainee)\b", job.title, re.I)
        or FRESH.search(plain_text(description)))
    job.normalized_fields["batches"] = graduation_years(job.title + " " + description)
    job.eligibility_version = VERSION
    return job
