"""
utils/constants.py

Centralized constants used across the Resume Analyzer application.
Keeping these in one place avoids magic numbers/strings scattered through
the codebase and makes tuning the ATS engine auditable and deterministic.
"""

from enum import Enum


                                                                               
              
                                                                               
APP_NAME = "Resume Analyzer"
APP_VERSION = "2.0.0"
APP_TAGLINE = "AI-Powered Resume Intelligence & ATS Optimization Platform"


                                                                               
                           
                                                                               
ALLOWED_EXTENSIONS = {".pdf"}
DEFAULT_MAX_UPLOAD_SIZE_MB = 10
MIN_RESUME_WORD_COUNT = 50                                                              
MAX_RESUME_PAGES = 10


                                                                               
                                  
                                                                               
class JobRole(str, Enum):
    SOFTWARE_ENGINEER = "Software Engineer"
    FRONTEND = "Frontend Developer"
    BACKEND = "Backend Developer"
    FULL_STACK = "Full Stack Developer"
    PYTHON_DEVELOPER = "Python Developer"
    JAVA_DEVELOPER = "Java Developer"
    AI_ENGINEER = "AI Engineer"
    ML_ENGINEER = "ML Engineer"
    DATA_SCIENTIST = "Data Scientist"
    DATA_ANALYST = "Data Analyst"
    CYBER_SECURITY = "Cyber Security Engineer"
    CLOUD = "Cloud Engineer"
    DEVOPS = "DevOps Engineer"
    UI_UX = "UI/UX Designer"
    BUSINESS_ANALYST = "Business Analyst"
    CUSTOM = "Custom Job Description"


JOB_ROLE_LIST = [role.value for role in JobRole]


                                                                               
                                                                             
                                                                           
                                                                      
                                                                               
ROLE_KEYWORDS = {
    JobRole.SOFTWARE_ENGINEER: [
        "data structures", "algorithms", "object oriented programming", "git",
        "unit testing", "debugging", "design patterns", "rest api", "sql",
        "system design", "agile", "ci/cd", "code review", "software development lifecycle",
    ],
    JobRole.FRONTEND: [
        "javascript", "typescript", "react", "vue", "angular", "html", "css",
        "responsive design", "webpack", "redux", "next.js", "accessibility",
        "tailwind", "web performance", "cross browser compatibility",
    ],
    JobRole.BACKEND: [
        "node.js", "django", "flask", "spring boot", "rest api", "microservices",
        "sql", "nosql", "redis", "docker", "kubernetes", "message queue",
        "authentication", "authorization", "caching", "api design",
    ],
    JobRole.FULL_STACK: [
        "react", "node.js", "javascript", "typescript", "sql", "nosql",
        "rest api", "docker", "git", "html", "css", "mongodb", "express",
        "system design", "microservices",
    ],
    JobRole.PYTHON_DEVELOPER: [
        "python", "django", "flask", "fastapi", "pandas", "numpy", "sql",
        "unit testing", "pytest", "rest api", "orm", "celery", "async programming",
        "object oriented programming",
    ],
    JobRole.JAVA_DEVELOPER: [
        "java", "spring", "spring boot", "hibernate", "microservices", "rest api",
        "multithreading", "jvm", "maven", "gradle", "junit", "design patterns",
        "sql", "kafka",
    ],
    JobRole.AI_ENGINEER: [
        "machine learning", "deep learning", "pytorch", "tensorflow", "nlp",
        "llm", "transformers", "generative ai", "prompt engineering", "mlops",
        "computer vision", "rag", "vector database", "hugging face",
    ],
    JobRole.ML_ENGINEER: [
        "machine learning", "scikit-learn", "feature engineering", "model deployment",
        "mlops", "pytorch", "tensorflow", "docker", "kubernetes", "data pipelines",
        "model monitoring", "hyperparameter tuning", "a/b testing",
    ],
    JobRole.DATA_SCIENTIST: [
        "python", "r", "statistics", "machine learning", "data visualization",
        "sql", "pandas", "numpy", "hypothesis testing", "regression", "classification",
        "a/b testing", "tableau", "power bi",
    ],
    JobRole.DATA_ANALYST: [
        "sql", "excel", "tableau", "power bi", "data visualization", "python",
        "statistics", "reporting", "dashboards", "etl", "data cleaning",
        "business intelligence",
    ],
    JobRole.CYBER_SECURITY: [
        "network security", "penetration testing", "vulnerability assessment",
        "siem", "firewall", "encryption", "incident response", "owasp",
        "ethical hacking", "risk assessment", "compliance", "iso 27001",
    ],
    JobRole.CLOUD: [
        "aws", "azure", "gcp", "terraform", "cloudformation", "kubernetes",
        "docker", "serverless", "cloud architecture", "iam", "networking",
        "cost optimization",
    ],
    JobRole.DEVOPS: [
        "ci/cd", "jenkins", "docker", "kubernetes", "terraform", "ansible",
        "aws", "monitoring", "prometheus", "grafana", "linux", "shell scripting",
        "infrastructure as code",
    ],
    JobRole.UI_UX: [
        "figma", "sketch", "adobe xd", "wireframing", "prototyping", "user research",
        "usability testing", "design systems", "interaction design", "accessibility",
        "user personas", "information architecture",
    ],
    JobRole.BUSINESS_ANALYST: [
        "requirements gathering", "stakeholder management", "sql", "excel",
        "process mapping", "business intelligence", "agile", "jira", "gap analysis",
        "data analysis", "documentation",
    ],
}


                                                                               
                                                                 
                                                                    
                                                                               
IDEAL_SECTION_ORDER = [
    "contact", "summary", "skills", "experience", "projects",
    "education", "certifications", "achievements", "publications",
]

SECTION_HEADER_PATTERNS = {
    "summary": [r"summary", r"objective", r"profile", r"about me"],
    "experience": [r"experience", r"work history", r"employment", r"professional experience", r"internship"],
    "projects": [r"projects", r"personal projects", r"academic projects"],
    "education": [r"education", r"academic background", r"qualifications"],
    "skills": [r"skills", r"technical skills", r"core competenc", r"technologies"],
    "certifications": [r"certification", r"licenses"],
    "achievements": [r"achievements", r"awards", r"honors", r"accomplishments"],
    "publications": [r"publications", r"research papers"],
    "languages": [r"languages"],
    "contact": [r"contact"],
}


                                                                               
                                                   
                                                                               
STRONG_ACTION_VERBS = {
    "achieved", "accelerated", "architected", "automated", "built", "championed",
    "collaborated", "conceptualized", "created", "delivered", "deployed", "designed",
    "developed", "directed", "engineered", "enhanced", "established", "executed",
    "expanded", "generated", "implemented", "improved", "increased", "initiated",
    "innovated", "integrated", "launched", "led", "managed", "mentored",
    "migrated", "optimized", "orchestrated", "overhauled", "pioneered", "reduced",
    "refactored", "resolved", "scaled", "spearheaded", "streamlined", "strengthened",
    "transformed", "unified", "upgraded",
}

WEAK_WORDS = {
    "responsible for", "worked on", "helped with", "involved in", "assisted",
    "duties included", "tasked with", "handled", "in charge of", "participated in",
}

FILLER_WORDS = {
    "very", "really", "basically", "actually", "just", "quite", "simply",
    "literally", "extremely", "highly", "somewhat",
}


                                                                               
                                                                          
                                                    
                                                                               
ATS_WEIGHTS = {
    "contact_info": 5,
    "section_structure": 10,
    "keyword_match": 20,
    "experience_quality": 15,
    "projects_quality": 12,
    "skills_relevance": 10,
    "achievements_impact": 8,
    "grammar_quality": 8,
    "formatting": 7,
    "length_appropriateness": 5,
}
assert sum(ATS_WEIGHTS.values()) == 100, "ATS_WEIGHTS must sum to 100"


                                                                               
                                                                            
                                                
                                                                               
SCORE_BANDS = [
    (0, 40, "Poor", "#e74c3c"),
    (40, 60, "Weak", "#e67e22"),
    (60, 75, "Average", "#f1c40f"),
    (75, 85, "Good", "#2ecc71"),
    (85, 95, "Excellent", "#27ae60"),
    (95, 101, "Exceptional", "#16a085"),
]

VERDICT_BANDS = [
    (0, 40, "Reject"),
    (40, 55, "Needs Improvement"),
    (55, 68, "Average"),
    (68, 80, "Good Candidate"),
    (80, 90, "Strong Candidate"),
    (90, 97, "Highly Recommended"),
    (97, 101, "Exceptional Candidate"),
]


                                                                               
                        
                                                                               
LOG_DIR = "logs"
REPORTS_DIR = "reports"
TEMP_DIR = "temp"
CSS_DIR = "css"

CUSTOM_CSS_FILE = "css/style.css"


                                                                               
                                                                         
                                                                               
GEMINI_SYSTEM_PERSONA = (
    "You are an elite technical recruiter and ATS specialist with 15+ years of "
    "experience reviewing resumes for FAANG, top product companies, and startups. "
    "You give brutally honest, specific, evidence-based feedback grounded ONLY in "
    "the resume content and job description provided. You never invent facts about "
    "the candidate. You never inflate scores. Your tone is professional, direct, "
    "and constructive."
)


REGEX_PATTERNS = {
    "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
    "phone": r"(\+?\d{1,3}[-.\s]?)?\(?\d{3,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}",
    "linkedin": r"(https?://)?(www\.)?linkedin\.com/in/[A-Za-z0-9\-_/]+",
    "github": r"(https?://)?(www\.)?github\.com/[A-Za-z0-9\-_/]+",
    "portfolio": r"(https?://)?(www\.)?[A-Za-z0-9\-]+\.(dev|me|io|com|in|tech|xyz)(/[A-Za-z0-9\-_/]*)?",
    "cgpa": r"(cgpa|gpa)\s*[:\-]?\s*(\d\.\d{1,2})\s*(/\s*(\d\.\d{1,2}|10|4))?",
    "date_range": r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\d{4}",
}
