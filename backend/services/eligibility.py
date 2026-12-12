"""Convert source evidence into searchable fields, including older listings."""

import re
from html import unescape

EARLY = "Fresher / 0–2 years"
EXPERIENCED = "Experienced"
UNKNOWN = "Experience unspecified"
INTERN = "Internship"
LEVELS = (EARLY, INTERN, EXPERIENCED, UNKNOWN)

CITY_ALIASES = {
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
    "HTML",
    "CSS",
)
YEARS = re.compile(
    r"\b(\d{1,2})(?:\s*(?:[-–—]|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b", re.I
)
SENIOR = r"\b(senior|sr\.?|staff|principal|director|head|lead|manager|supervisor|architect|(?:analyst|developer|specialist|engineer|consultant)[- ]+(?:ii|iii|iv|[234])|sde[- ]*(?:ii|iii|[23]))\b"
ENTRY = r"\b(freshers?|graduates?|junior|jr|trainee|entry[- ]level|associate|apprentice|sde[- ]?(?:i|1)|engineer[- ]+i)\b"


def contains(text, term):
    return bool(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I))


def skills_in(text):
    aliases = {"React": ("ReactJS", "React.js"), "Node.js": ("NodeJS", "Node JS"),
               "Machine Learning": ("ML",), "PostgreSQL": ("Postgres",), "Power BI": ("PowerBI",)}
    return [skill for skill in SKILLS if any(contains(text, label) for label in (skill, *aliases.get(skill, ())))]


def plain_text(value):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(value or ""))).strip()


def required_years(title, description):
    title = title or ""
    description = plain_text(description)
    years = [int(m[1]) for m in YEARS.finditer(title)]
    # Only use experience requirements. Company age or years of education are unrelated.
    for clause in re.split(r"[.;!?\n]", description):
        for m in YEARS.finditer(clause):
            context = clause[max(0, m.start() - 70) : m.end() + 65]
            if re.search(r"experience|minimum|required|at least", context, re.I):
                years.append(int(m[1]))
    return max(years) if years else None


def experience_band(title, description, supplied=""):
    minimum = required_years(title, description)
    if (minimum is not None and minimum > 2) or re.search(SENIOR, title, re.I):
        return EXPERIENCED
    if re.search(r"\bintern(?:ship)?\b", title, re.I):
        return INTERN
    if (
        minimum is not None
        or re.search(ENTRY, title, re.I)
        or re.search(
            r"freshers? (?:can apply|welcome)|no (?:prior )?experience required",
            description,
            re.I,
        )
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


def enrich(job):
    job.seniority_level = experience_band(
        job.title, job.description, job.seniority_level
    )
    job.skills_required = list(
        dict.fromkeys(
            [
                *job.skills_required,
                *skills_in(job.title + " " + plain_text(job.description)),
            ]
        )
    )
    job.normalized_fields["minimum_years"] = required_years(job.title, job.description)
    job.normalized_fields["freshers"] = bool(re.search(
        r"\b(?:freshers?|graduate|intern(?:ship)?|trainee)\b", job.title, re.I)
        or re.search(r"freshers? (?:can apply|welcome)|no (?:prior )?experience required", job.description, re.I))
    return job
