"""Small deterministic regression set, not a production accuracy estimate."""
import unittest
from backend.services.eligibility import (
    EARLY, EXPERIENCED, INTERN, UNKNOWN, experience_band, graduation_years, skills_in,
)
from backend.services.matching import location_fit, role_matches, skill_fit


class MatchingRules(unittest.TestCase):
    def test_level(self):
        for title, body, expected in [
            ("Associate Developer", "Freshers not eligible", EXPERIENCED),
            ("SWE III", "Freshers welcome", EXPERIENCED),
            ("Associate Developer", "4+ YOE", EXPERIENCED),
            ("Junior Analyst", "3+ years in Python", EXPERIENCED),
            ("Engineer", "15 years of education required", UNKNOWN),
            ("Graduate Developer", "3 years of experience preferred", EARLY),
            ("Developer", "No prior work experience is required", EARLY),
            ("Engineer 2 years", "", EARLY),
            ("Data Intern", "Our business is 20 years old", INTERN),
            ("Graduate Analyst", "Minimum 4 years of experience", EXPERIENCED),
            ("Developer", "Experience: 0 to 2 yrs", EARLY),
        ]:
            with self.subTest(title=title, body=body):
                self.assertEqual(experience_band(title, body), expected)
        self.assertEqual(experience_band("Developer", "Freshers welcome", "Senior"), EXPERIENCED)

    def test_roles(self):
        for role, title, expected in [
            ("Software Engineer", "Software QA Engineer", False),
            ("Software Engineer", "Software Engineer - Test", False),
            ("Software Engineer", "Software Tester", False),
            ("Software Engineer", "UI Engineer", True),
            ("Software Engineer", "Junior Dotnet Engineer", True),
            ("Software Engineer", "Consultant - Java & Spring Boot Development", True),
            ("Software Engineer", "Software Sales Executive", False),
            ("Software Engineer", "Software Engineer Recruiter", False),
            ("Software Engineer", "Graduate Developer", True),
            ("Software Engineer", "SWE I", True),
            ("Software Engineer", "Back-End Engineer", True),
            ("Backend", "Front End Engineer", False),
            ("Full Stack", "Full-stack Developer", True),
            ("Data Engineer", "Data Analyst", False),
            ("AI Engineer", "Machine Learning Engineer", True),
            ("Cyber Security", "Cybersecurity Analyst", True),
            ("Python", "Java Developer", False),
            ("Software Sales", "Software Sales Executive", True),
        ]:
            with self.subTest(title=title):
                self.assertEqual(role_matches(title, [role]), expected)

    def test_location(self):
        for place, loc, remote, expected in [
            ("India", "Vizag", False, True),
            ("Andhra Pradesh", "Guntur", False, True),
            ("Hyderabad", "Secunderabad", False, True),
            ("Hyderabad", "Worldwide excluding India", True, False),
            ("Hyderabad", "Remote, US", True, False),
            ("Bangalore", "Bengaluru", False, True),
            ("Hyderabad", "Worldwide", True, True),
        ]:
            with self.subTest(loc=loc):
                self.assertEqual(location_fit(loc, [place], remote, True)[0], expected)

    def test_explicit_batches(self):
        for text, expected in [
            ("2026 graduates are not eligible", []),
            ("Posted 26 December 2026", []),
            ("Exceller 2026-27", []),
            ("Batch of 2025, 2026 and 2027", [2025, 2026, 2027]),
            ("2027 passouts only", [2027]),
            ("Year of passing: 2026", [2026]),
            ("Excluding 2026 graduates", []),
        ]:
            self.assertEqual(graduation_years(text), expected)

    def test_skills(self):
        self.assertEqual(skills_in("Go to the page and go live"), [])
        self.assertEqual(set(skills_in("Golang ReactJS REST APIs LLMs")), {"Go", "React", "REST API", "LLM"})
        self.assertGreater(skill_fit(3, 4), skill_fit(1, 1))
        self.assertGreater(skill_fit(2, 3), skill_fit(3, 18))
        self.assertEqual(skill_fit(0, 0), 0)
