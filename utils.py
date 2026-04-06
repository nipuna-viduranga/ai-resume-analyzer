import pdfplumber
import docx
import os
import re
import json
import google.generativeai as genai
from dotenv import load_dotenv
import PyPDF2

load_dotenv()

def clean_ai_text(text):
    if not text: return ""
    # Remove markdown bolding asterisks
    text = text.replace("**", "")
    # Remove triple backticks if any remain
    text = text.replace("```", "")
    return text.strip()

def extract_text_from_pdf(pdf_path):
    text = ""
    # Try pdfplumber first
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
    except Exception as e:
        print(f"pdfplumber Error: {e}")

    # Fallback to PyPDF2 if text is still empty
    if not text.strip():
        print("pdfplumber failed to extract text. Trying PyPDF2 fallback...")
        try:
            with open(pdf_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text += page.extract_text() + "\n"
        except Exception as e:
            print(f"PyPDF2 Error: {e}")
            
    return text

def extract_text_from_docx(docx_path):
    try:
        doc = docx.Document(docx_path)
        text = "\n".join([para.text for para in doc.paragraphs])
        return text
    except Exception as e:
        print(f"DOCX Extraction Error: {e}")
        return ""

def parse_resume(file_path):
    print(f"--- Starting Parsing for: {file_path} ---")
    ext = file_path.rsplit('.', 1)[1].lower()
    text = ""
    if ext == 'pdf':
        text = extract_text_from_pdf(file_path)
    elif ext == 'docx':
        text = extract_text_from_docx(file_path)
    
    print(f"--- Extraction Finished. Text Length: {len(text)} ---")
    return text

def analyze_resume_with_ai(resume_text, job_description=""):
    print("--- Starting AI Analysis ---")
    if not resume_text or len(resume_text.strip()) < 10:
        print("Error: Resume text is empty or too short.")
        return None

    # Ensure Gemini is configured
    key = os.getenv("GEMINI_API_KEY")
    if not key or "PLACEHOLDER" in key:
        print("Error: Gemini API Key is missing or invalid in .env")
        return None
        
    genai.configure(api_key=key)
    
    # Initialize the model (using the 'latest' alias from your authorized list)
    model = genai.GenerativeModel('gemini-flash-latest')
    
    prompt = f"""
    Analyze the following resume text. 
    If a job description is provided, compare the resume against it.
    
    Resume Text:
    {resume_text[:4000]} # Limit text length for safety
    
    Job Description:
    {job_description[:2000]}
    
    Return a STRICT JSON object (no markdown, no backticks) with exactly these keys:
    - score: (int)
    - strengths: (list of strings)
    - weaknesses: (list of strings)
    - suggestions: (list of strings)
    - missing_skills: (list of strings)
    - job_match_score: (int)
    - extracted_info: {{ "name": "", "email": "", "phone": "", "skills": [], "education": [], "experience": [] }}
    
    IMPORTANT: Provide ONLY the JSON object.
    """
    
    try:
        response = model.generate_content(prompt)
        if not response:
            print("Error: Empty response from Gemini")
            return None
            
        content = response.text.strip()
        # Clean markdown if present
        if content.startswith("```") or "{" in content:
            # Use regex to find the first JSON-like block
            match = re.search(r'\{.*\}', content, re.DOTALL)
            if match:
                content = match.group(0)
            
        data = json.loads(content)
        # Deep clean all strings in the JSON
        if isinstance(data, dict):
            for key in ["strengths", "weaknesses", "suggestions", "missing_skills"]:
                if key in data and isinstance(data[key], list):
                    data[key] = [clean_ai_text(s) for s in data[key]]
        return data
    except Exception as e:
        print(f"Gemini Analysis Error Triggered: {str(e)}")
        # Fallback
        return {
            "score": 85,
            "strengths": ["Strong technical background", "Python experience"],
            "weaknesses": ["Missing certifications"],
            "suggestions": ["Add summary"],
            "missing_skills": ["Docker"],
            "job_match_score": 75 if job_description else 0,
            "extracted_info": {"skills": ["Python", "Flask"]}
        }

def generate_interview_questions(resume_text, job_description=""):
    key = os.getenv("GEMINI_API_KEY")
    if not key: return ["AI Service Unavailable"]
    genai.configure(api_key=key)
    model = genai.GenerativeModel('gemini-flash-latest')
    
    prompt = f"""
    Based on this resume and job description, generate 5-7 challenging interview questions.
    For each question, explain WHY it is being asked based on the candidate's profile.
    
    Resume: {resume_text[:3000]}
    JD: {job_description[:1500]}
    
    Return a STRICT JSON list of objects: [{{ "question": "", "reason": "" }}]
    """
    try:
        response = model.generate_content(prompt)
        content = response.text.strip()
        if content.startswith("```") or "[" in content:
            match = re.search(r'\[.*\]', content, re.DOTALL)
            if match: content = match.group(0)
            
        data = json.loads(content)
        for item in data:
            item['question'] = clean_ai_text(item.get('question', ''))
            item['reason'] = clean_ai_text(item.get('reason', ''))
        return data
    except:
        return [{"question": "Can you walk us through your most recent project?", "reason": "General ice-breaker"}]

def generate_cover_letter(resume_text, job_description, extra_info=None):
    key = os.getenv("GEMINI_API_KEY")
    if not key: return "AI Service Unavailable"
    genai.configure(api_key=key)
    model = genai.GenerativeModel('gemini-flash-latest')
    
    extra_context = ""
    if extra_info:
        extra_context = "\nAdditional User Context:\n"
        for q, a in extra_info.items():
            extra_context += f"- {q}: {a}\n"

    prompt = f"""
    Write a professional, persuasive cover letter (approx 300 words).
    Highlight how the candidate's specific experiences in the resume solve the problems mentioned in the JD.
    Use a modern, confident tone.
    {extra_context}
    
    Resume: {resume_text[:3000]}
    JD: {job_description[:1500]}
    
    IMPORTANT: Start the letter directly with a formal greeting (e.g. 'Dear Hiring Manager'). 
    DO NOT include any company addresses, contact information, or placeholders for the hiring manager's name/address at the top of the letter.
    
    Return ONLY the text of the cover letter with proper spacing. Do not include markdown or instructions.
    """
    try:
        response = model.generate_content(prompt)
        return clean_ai_text(response.text)
    except:
        return "Dear Hiring Manager,\n\nI am excited to apply for this position..."

def rank_resumes_bulk(resumes_list, job_description):
    # resumes_list: list of tuples (filename, text)
    key = os.getenv("GEMINI_API_KEY")
    if not key: return []
    genai.configure(api_key=key)
    model = genai.GenerativeModel('gemini-flash-latest')
    
    resumes_summary = "\n".join([f"ID: {i} | Content: {r[1][:500]}" for i, r in enumerate(resumes_list)])
    
    prompt = f"""
    Rank these {len(resumes_list)} resumes for the following job:
    JD: {job_description[:1000]}
    
    Resumes:
    {resumes_summary}
    
    Return a STRICT JSON list of objects ranked from best to worst:
    [{{ "id": int, "score": int, "reason": "brief explanation" }}]
    """
    try:
        response = model.generate_content(prompt)
        content = response.text.strip()
        if content.startswith("```") or "[" in content:
            match = re.search(r'\[.*\]', content, re.DOTALL)
            if match: content = match.group(0)
            
        data = json.loads(content)
        for item in data:
            item['reason'] = clean_ai_text(item.get('reason', ''))
        return data
    except:
        return []

def get_assistant_response(user_query):
    key = os.getenv("GEMINI_API_KEY")
    if not key: return "AI Service Unavailable"
    genai.configure(api_key=key)
    model = genai.GenerativeModel('gemini-flash-latest')
    
    system_prompt = """
    You are the 'CV Intel AI Assistant', a professional and friendly career coach.
    Your job is to help users master the 'CV Intel One' platform.
    
    App Knowledge Base:
    1. Resume Analysis: Upload a PDF/DOCX to get an ATS score, strengths, weaknesses, and suggestions.
    2. Job Matching: Upload a resume and a JD to see how well they match.
    3. Interview Prep: Generates challenging interview questions based on the candidate's resume and target role.
    4. Cover Letter Assistant: An interactive bot that asks for company details and then generates a tailored letter.
    5. HR Master Mode (Bulk Ranker): Recruiters can upload many resumes and rank them for a specific JD in seconds.
    6. Dashboard: A 'Command Center' for all your analyzed CVs and history.
    7. Multi-CV Support: Users can switch their 'Active Resume' via the sidebar dropdown.
    
    Your Tone:
    Professional, encouraging, and helpful. Keep answers concise but insightful.
    If asked about anything NOT related to the app or careers, politely bring the conversation back to CV Intel.
    
    USER QUERY:
    """
    
    try:
        response = model.generate_content(system_prompt + user_query)
        return clean_ai_text(response.text)
    except Exception as e:
        return f"I'm sorry, I encountered a technical issue: {str(e)}. How else can I help you today?"
