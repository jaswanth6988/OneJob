import os
import re
from typing import Dict, List, Any
import fitz  # PyMuPDF
import docx
import json
from backend.schemas.resume import ResumeParsedData
from backend.core.config import settings
from backend.core.llm import generate_content

def parse_pdf(file_path: str) -> str:
    text = ""
    try:
        doc = fitz.open(file_path)
        for page in doc:
            text += page.get_text()
        doc.close()
    except Exception as e:
        print(f"Error parsing PDF: {e}")
    return text

def parse_docx(file_path: str) -> str:
    text = ""
    try:
        doc = docx.Document(file_path)
        for table in doc.tables:
            for row in table.rows:
                text += " ".join(cell.text for cell in row.cells) + "\n"
        for para in doc.paragraphs:
            text += para.text + "\n"
    except Exception as e:
        print(f"Error parsing DOCX: {e}")
    return text

def extract_skills(text: str) -> List[str]:
    from backend.services.eligibility import skills_in
    return skills_in(text)

async def extract_sections(text: str) -> Dict[str, Any]:
    if not settings.GEMINI_API_KEY:
        # Fallback if no API key
        return {
            "experience": [],
            "education": [],
            "skills": [],
            "certifications": []
        }
        
    prompt = f"""
    Extract the following from the resume text into a strictly valid JSON object.
    Do not include markdown blocks, just the raw JSON string.
    
    Format:
    {{
      "experience": [{{"company": "", "title": "", "duration": "", "bullets": [""]}}],
      "education": [{{"school": "", "degree": "", "field": "", "year": ""}}],
      "skills": [""],
      "certifications": [""]
    }}
    
    Resume Text:
    {text[:8000]}
    """
    
    try:
        result = await generate_content(prompt, json_response=True)
        if result:
            parsed = ResumeParsedData.model_validate({**result, "raw_text": text})
            return parsed.model_dump(exclude={"raw_text"})
    except Exception as e:
        print(f"Failed to extract sections with AI: {e}")
        
    return {
        "experience": [],
        "education": [],
        "skills": [],
        "certifications": []
    }

async def parse_resume(file_path: str, file_type: str) -> ResumeParsedData:
    """Dispatcher for parsing different resume file types."""
    import asyncio
    
    # Run CPU bound PDF/DOCX parsing in a separate thread
    loop = asyncio.get_event_loop()
    if file_type == "pdf":
        raw_text = await loop.run_in_executor(None, parse_pdf, file_path)
    elif file_type == "docx":
        raw_text = await loop.run_in_executor(None, parse_docx, file_path)
    else:
        raw_text = ""
        
    if not raw_text.strip():
        raise ValueError("No readable text found. Upload a text-based PDF or DOCX.")
    skills = extract_skills(raw_text)
    sections = await extract_sections(raw_text)
    
    # Merge skills
    all_skills = list(set(skills + sections.get("skills", [])))
    
    return ResumeParsedData(
        skills=all_skills,
        experience=sections.get("experience", []),
        education=sections.get("education", []),
        certifications=sections.get("certifications", []),
        raw_text=raw_text
    )
