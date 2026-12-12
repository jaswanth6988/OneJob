from pydantic import BaseModel, Field
from backend.core.llm import generate_content
import logging
from typing import List
from datetime import datetime, timezone

from backend.core.config import settings
from backend.models.job import JobPosting, JobStatus
from backend.models.resume import Resume

logger = logging.getLogger(__name__)



class MatchEvidence(BaseModel):
    score: float = Field(ge=0, le=100, allow_inf_nan=False)
    matched_skills: list[str]
    missing_skills: list[str]
    confidence_reasoning: str = Field(min_length=1)


async def invalidate_matches(user_id):
    key = f"user_matches.{user_id}"
    await JobPosting.get_motor_collection().update_many({key: {"$exists": True}}, {"$unset": {key: ""}})


class AIMatcherService:
    """
    Scores job postings against candidate resumes using Gemini REST API.
    Uses pure async HTTP — no gRPC SDK, fully Windows Defender compliant.
    """

    async def score_job(self, job: JobPosting, resumes: List[Resume], user=None) -> JobPosting:
        if not resumes:
            logger.warning(f"No resumes provided to score job {job.id}")
            raise ValueError("Active résumé and configured AI are required")

        if not settings.GEMINI_API_KEY:
            logger.warning("GEMINI_API_KEY missing. Skipping AI scoring.")
            raise ValueError("Active résumé and configured AI are required")

        # Build resume context
        resume_context = ""
        for r in resumes:
            resume_context += f"--- Resume: {r.title} ---\n"
            resume_context += f"Skills: {', '.join(r.skills)}\n"
            if r.experience:
                resume_context += "Experience:\n"
                for exp in r.experience[:3]:
                    resume_context += f"  - {exp.get('title', '')} at {exp.get('company', '')} ({exp.get('duration', '')})\n"
            resume_context += "\n"

        prompt = f"""You are an expert ATS (Applicant Tracking System) AI assistant.
Evaluate how well the candidate's resume matches the job description.

JOB:
Title: {job.title}
Company: {job.company}
Location: {job.location}
Experience: {job.seniority_level}
Description: {job.description[:6500]}
Target roles: {user.preferred_roles if user else []}
Target locations: {user.preferred_locations if user else []}
Experience target: {user.experience_target if user else "unknown"}

CANDIDATE RESUME:
{resume_context}

Return ONLY a strict JSON object:
{{
  "score": integer (0 to 100),
  "matched_skills": [list of strings — skills candidate has that match the job],
  "missing_skills": [list of strings — critical skills required but missing from resume],
  "confidence_reasoning": string (1-2 sentence explanation of the score)
}}"""

        try:
            result_data = await generate_content(prompt, json_response=True, max_retries=3)
            
            if not result_data:
                logger.warning(f"Failed to score job {job.id} (likely rate limited). Will retry next cycle.")
                raise ValueError("Provider did not return a score")

            result = MatchEvidence.model_validate(result_data)
            score = result.score
            job.score = score
            job.match_result = {
                "matched_skills": result.matched_skills,
                "missing_skills": result.missing_skills,
                "reason": result.confidence_reasoning,
                "resume_id": str(resumes[0].id),
            }

            # Update status based on score thresholds
            if score >= settings.SCORE_MATCHED:
                job.status = JobStatus.MATCHED
            elif score >= settings.SCORE_PARTIAL:
                job.status = JobStatus.PARTIAL_MATCHED
            else:
                job.status = JobStatus.SKIPPED

            logger.info(f"Scored '{job.title}' → {score}/100 ({job.status})")
            return job

        except Exception as e:
            logger.error(f"Unexpected error scoring job {job.id}: {e}")
            raise ValueError("No usable match score") from e


ai_matcher = AIMatcherService()
