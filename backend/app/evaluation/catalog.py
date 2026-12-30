"""Synthetic evaluation catalog. Every person and listing here is fictional."""

from __future__ import annotations

from typing import Any

from app.evaluation import DATASET_VERSION, SYNTHETIC_JOB_LABEL
from app.evaluation.ids import eval_uuid


def _skill(name: str, proficiency: str = "intermediate") -> dict[str, str]:
    return {"name": name, "proficiency": proficiency, "experience_level": proficiency}


PROFILES: list[dict[str, Any]] = [
    {
        "profile_key": "P1",
        "role_family": "junior_data_engineer",
        "full_name": "Lea Martin",
        "email": "lea.martin.eval@example.test",
        "phone": "+33 6 00 00 00 01",
        "location": "Montpellier, France",
        "professional_summary": (
            "Junior data engineer after a six-month internship. Builds SQL "
            "transforms and small Python jobs. Has not used Spark in production."
        ),
        "years_of_experience": "1",
        "seniority": "junior",
        "cv_language": "en",
        "cv_layout": "one_page",
        "gaps": ["Spark", "cloud warehouses"],
        "preferences": {
            "target_roles": ["Junior Data Engineer", "Data Engineer"],
            "target_countries": ["France"],
            "contract_types": ["CDI", "internship", "alternance", "CDD"],
            "work_arrangements": ["hybrid", "on-site"],
            "seniority_levels": ["junior", "graduate"],
            "salary_min": 28000,
            "salary_max": 36000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Python", "intermediate"),
            _skill("SQL", "intermediate"),
            _skill("PostgreSQL", "beginner"),
            _skill("Git", "intermediate"),
            _skill("Airflow", "beginner"),
        ],
        "experience": [
            {
                "company": "Atelier Data Montpellier",
                "job_title": "Data engineering intern",
                "location": "Montpellier, France",
                "start_date": "2025-03-01",
                "end_date": "2025-09-01",
                "description": "Wrote Python scripts and SQL models for a reporting warehouse.",
            }
        ],
        "education": [
            {
                "institution": "IUT Montpellier-Sete",
                "degree": "BUT",
                "field_of_study": "Informatique",
                "start_date": "2022-09-01",
                "end_date": "2025-07-01",
                "description": "Coursework in databases and Python.",
            }
        ],
        "projects": [
            {
                "name": "Open weather ETL",
                "description": "Daily Python ingest of public weather files into PostgreSQL.",
                "technologies": ["Python", "SQL", "PostgreSQL"],
                "outcomes": "Loaded sample files for a student dashboard.",
            }
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "employment",
                "title": "Internship SQL pipelines",
                "description": "Used SQL and Python during the Atelier Data internship.",
                "skill_name": "SQL",
            }
        ],
    },
    {
        "profile_key": "P2",
        "role_family": "junior_ai_rag_engineer",
        "full_name": "Yanis Moreau",
        "email": "yanis.moreau.eval@example.test",
        "phone": "+33 6 00 00 00 02",
        "location": "Lyon, France",
        "professional_summary": (
            "Ingenieur IA junior. A construit un prototype RAG avec Python, "
            "LangChain et FastAPI. Pas encore d'experience MLOps en production."
        ),
        "years_of_experience": "1",
        "seniority": "junior",
        "cv_language": "fr",
        "cv_layout": "two_column",
        "gaps": ["MLOps", "Kubernetes"],
        "preferences": {
            "target_roles": ["Junior AI Engineer", "RAG Engineer"],
            "target_countries": ["France"],
            "contract_types": ["CDI", "CDD", "internship"],
            "work_arrangements": ["hybrid", "remote"],
            "seniority_levels": ["junior", "graduate"],
            "salary_min": 32000,
            "salary_max": 40000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Python", "intermediate"),
            _skill("RAG", "intermediate"),
            _skill("LangChain", "beginner"),
            _skill("FastAPI", "intermediate"),
            _skill("Embeddings", "beginner"),
        ],
        "experience": [
            {
                "company": "Lab Prototype Lyon",
                "job_title": "Stagiaire IA",
                "location": "Lyon, France",
                "start_date": "2025-02-01",
                "end_date": "2025-08-01",
                "description": "Prototype RAG interne: ingestion de notes, embeddings, API FastAPI.",
            }
        ],
        "education": [
            {
                "institution": "Universite Lyon 1",
                "degree": "Licence",
                "field_of_study": "Informatique",
                "start_date": "2021-09-01",
                "end_date": "2024-07-01",
                "description": "Projet de fin d'etudes sur la recherche documentaire.",
            }
        ],
        "projects": [
            {
                "name": "Assistant documents internes",
                "description": "Pipeline RAG en francais avec LangChain.",
                "technologies": ["Python", "RAG", "LangChain", "FastAPI"],
                "outcomes": "Demo locale, pas de deploiement production.",
            }
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "project",
                "title": "Prototype RAG",
                "description": "Implemented a retrieval pipeline with Python and LangChain.",
                "skill_name": "RAG",
            }
        ],
    },
    {
        "profile_key": "P3",
        "role_family": "junior_data_scientist",
        "full_name": "Amina Benali",
        "email": "amina.benali.eval@example.test",
        "phone": "+33 6 00 00 00 03",
        "location": "Toulouse, France",
        "professional_summary": (
            "Junior data scientist. Strong pandas and scikit-learn coursework. "
            "SQL is limited. Master's degree is still in progress."
        ),
        "years_of_experience": "0",
        "seniority": "graduate",
        "cv_language": "en",
        "cv_layout": "two_page",
        "gaps": ["SQL", "production ML"],
        "preferences": {
            "target_roles": ["Junior Data Scientist", "Data Scientist"],
            "target_countries": ["France"],
            "contract_types": ["internship", "CDD", "CDI"],
            "work_arrangements": ["hybrid", "on-site", "remote"],
            "seniority_levels": ["junior", "graduate", "entry-level"],
            "salary_min": 30000,
            "salary_max": 38000,
            "salary_currency": "EUR",
            "languages": ["French", "English", "Arabic"],
        },
        "skills": [
            _skill("Python", "intermediate"),
            _skill("pandas", "intermediate"),
            _skill("scikit-learn", "intermediate"),
            _skill("Statistics", "intermediate"),
            _skill("SQL", "beginner"),
        ],
        "experience": [],
        "education": [
            {
                "institution": "Universite Toulouse III",
                "degree": "Master",
                "field_of_study": "Data Science",
                "start_date": "2024-09-01",
                "end_date": None,
                "description": "Incomplete education: second year in progress, no diploma yet.",
            }
        ],
        "projects": [
            {
                "name": "Bike demand forecast",
                "description": "Used pandas and scikit-learn on a public CSV extract.",
                "technologies": ["Python", "pandas", "scikit-learn"],
                "outcomes": "Course project only.",
            },
            {
                "name": "Survey cleaning notebook",
                "description": "Long notebook covering missing values, plots, and a baseline model.",
                "technologies": ["Python", "pandas"],
                "outcomes": None,
            },
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "education",
                "title": "Master in progress",
                "description": "Coursework in statistics and machine learning. Degree not awarded.",
                "skill_name": "Statistics",
            }
        ],
    },
    {
        "profile_key": "P4",
        "role_family": "junior_python_backend",
        "full_name": "Hugo Petit",
        "email": "hugo.petit.eval@example.test",
        "phone": "+33 6 00 00 00 04",
        "location": "Nantes, France",
        "professional_summary": (
            "Junior Python backend developer. Ships FastAPI services and Docker "
            "images. Related Flask work. No Kubernetes experience."
        ),
        "years_of_experience": "2",
        "seniority": "junior",
        "cv_language": "en",
        "cv_layout": "line_break",
        "gaps": ["Kubernetes"],
        "preferences": {
            "target_roles": ["Junior Python Backend", "Backend Engineer"],
            "target_countries": ["France"],
            "contract_types": ["CDI", "CDD"],
            "work_arrangements": ["hybrid", "remote"],
            "seniority_levels": ["junior"],
            "salary_min": 32000,
            "salary_max": 40000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Python", "advanced"),
            _skill("FastAPI", "intermediate"),
            _skill("Flask", "beginner"),
            _skill("PostgreSQL", "intermediate"),
            _skill("Docker", "beginner"),
            _skill("Git", "intermediate"),
        ],
        "experience": [
            {
                "company": "Ouest API",
                "job_title": "Junior backend developer",
                "location": "Nantes, France",
                "start_date": "2024-10-01",
                "end_date": None,
                "description": "Maintains FastAPI endpoints and PostgreSQL schemas.",
            }
        ],
        "education": [
            {
                "institution": "Universite de Nantes",
                "degree": "Licence",
                "field_of_study": "Informatique",
                "start_date": "2020-09-01",
                "end_date": "2023-07-01",
                "description": None,
            }
        ],
        "projects": [
            {
                "name": "Inventory API",
                "description": "REST API with FastAPI and Docker Compose.",
                "technologies": ["Python", "FastAPI", "Docker", "PostgreSQL"],
                "outcomes": "Used by a small internal team.",
            }
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "employment",
                "title": "FastAPI services",
                "description": "Writes Python FastAPI handlers at Ouest API.",
                "skill_name": "FastAPI",
            }
        ],
    },
    {
        "profile_key": "P5",
        "role_family": "mid_data_engineer",
        "full_name": "Camille Rousseau",
        "email": "camille.rousseau.eval@example.test",
        "phone": "+33 6 00 00 00 05",
        "location": "Lille, France",
        "professional_summary": (
            "Data engineer confirme. Cinq ans sur Spark, Airflow et AWS. "
            "Pas d'experience dbt ni GCP."
        ),
        "years_of_experience": "5",
        "seniority": "mid",
        "cv_language": "fr",
        "cv_layout": "two_page",
        "gaps": ["dbt", "GCP"],
        "preferences": {
            "target_roles": ["Data Engineer"],
            "target_countries": ["France"],
            "contract_types": ["CDI"],
            "work_arrangements": ["hybrid", "remote"],
            "seniority_levels": ["mid", "junior"],
            "salary_min": 45000,
            "salary_max": 55000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Python", "advanced"),
            _skill("SQL", "advanced"),
            _skill("Spark", "advanced"),
            _skill("PySpark", "intermediate"),
            _skill("Airflow", "intermediate"),
            _skill("AWS", "intermediate"),
        ],
        "experience": [
            {
                "company": "Nord Flux",
                "job_title": "Data engineer",
                "location": "Lille, France",
                "start_date": "2021-01-01",
                "end_date": None,
                "description": "Pipelines Spark et Airflow sur AWS pour des jeux de ventes.",
            },
            {
                "company": "Hexa Retail",
                "job_title": "Junior data engineer",
                "location": "Lille, France",
                "start_date": "2019-09-01",
                "end_date": "2020-12-31",
                "description": "Jobs SQL et premiers scripts Python.",
            },
        ],
        "education": [
            {
                "institution": "Universite de Lille",
                "degree": "Master",
                "field_of_study": "Informatique",
                "start_date": "2017-09-01",
                "end_date": "2019-07-01",
                "description": None,
            }
        ],
        "projects": [
            {
                "name": "Lake ingestion",
                "description": "Spark jobs landing daily files into S3.",
                "technologies": ["Spark", "Python", "AWS"],
                "outcomes": "Reduced manual reloads.",
            }
        ],
        "certifications": [
            {
                "title": "AWS Cloud Practitioner",
                "description": "Foundational AWS certification, 2022.",
            }
        ],
        "evidence": [
            {
                "evidence_type": "certification",
                "title": "AWS Cloud Practitioner",
                "description": "Certified in 2022.",
                "skill_name": "AWS",
            }
        ],
    },
    {
        "profile_key": "P6",
        "role_family": "senior_ml_engineer",
        "full_name": "Noah Berger",
        "email": "noah.berger.eval@example.test",
        "phone": "+33 6 00 00 00 06",
        "location": "Paris, France",
        "professional_summary": (
            "Senior machine learning engineer. Eight years shipping PyTorch "
            "models and MLOps pipelines. Limited RAG product work."
        ),
        "years_of_experience": "8",
        "seniority": "senior",
        "cv_language": "en",
        "cv_layout": "one_page",
        "gaps": ["RAG", "Java"],
        "preferences": {
            "target_roles": ["Senior ML Engineer", "Machine Learning Engineer"],
            "target_countries": ["France"],
            "contract_types": ["CDI"],
            "work_arrangements": ["hybrid", "remote"],
            "seniority_levels": ["senior", "staff"],
            "salary_min": 70000,
            "salary_max": 90000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Python", "expert"),
            _skill("PyTorch", "advanced"),
            _skill("Machine learning", "expert"),
            _skill("MLOps", "advanced"),
            _skill("Docker", "intermediate"),
            _skill("SQL", "intermediate"),
        ],
        "experience": [
            {
                "company": "Seine Models",
                "job_title": "Senior ML engineer",
                "location": "Paris, France",
                "start_date": "2020-04-01",
                "end_date": None,
                "description": "Trains PyTorch models and runs MLOps deployment checks.",
            },
            {
                "company": "Atelier Vision",
                "job_title": "ML engineer",
                "location": "Paris, France",
                "start_date": "2016-09-01",
                "end_date": "2020-03-31",
                "description": "Computer vision prototypes and model evaluation.",
            },
        ],
        "education": [
            {
                "institution": "Sorbonne Universite",
                "degree": "Master",
                "field_of_study": "Machine Learning",
                "start_date": "2014-09-01",
                "end_date": "2016-07-01",
                "description": None,
            }
        ],
        "projects": [
            {
                "name": "Demand ranking model",
                "description": "PyTorch ranking model with offline evaluation.",
                "technologies": ["Python", "PyTorch", "MLOps"],
                "outcomes": "Deployed behind an internal batch job.",
            }
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "employment",
                "title": "PyTorch production training",
                "description": "Owns PyTorch training jobs at Seine Models.",
                "skill_name": "PyTorch",
            }
        ],
    },
    {
        "profile_key": "P7",
        "role_family": "junior_java_backend",
        "full_name": "Ines Caron",
        "email": "ines.caron.eval@example.test",
        "phone": "+33 6 00 00 00 07",
        "location": "Montpellier, France",
        "professional_summary": (
            "Junior Java backend developer. Spring Boot services and SQL. "
            "Does not list Python. Different stack from the data profiles."
        ),
        "years_of_experience": "1",
        "seniority": "junior",
        "cv_language": "en",
        "cv_layout": "one_page",
        "gaps": ["Python", "cloud"],
        "preferences": {
            "target_roles": ["Junior Java Backend", "Java Developer"],
            "target_countries": ["France"],
            "contract_types": ["CDI", "alternance"],
            "work_arrangements": ["on-site", "hybrid"],
            "seniority_levels": ["junior", "graduate"],
            "salary_min": 30000,
            "salary_max": 38000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Java", "intermediate"),
            _skill("Spring Boot", "intermediate"),
            _skill("SQL", "intermediate"),
            _skill("Git", "beginner"),
            _skill("Maven", "beginner"),
        ],
        "experience": [
            {
                "company": "Sud Logiciel",
                "job_title": "Java apprentice",
                "location": "Montpellier, France",
                "start_date": "2024-09-01",
                "end_date": "2025-08-31",
                "description": "Built Spring Boot endpoints for an internal catalog.",
            }
        ],
        "education": [
            {
                "institution": "Universite de Montpellier",
                "degree": "Licence",
                "field_of_study": "Informatique",
                "start_date": "2021-09-01",
                "end_date": "2024-07-01",
                "description": "Java and databases.",
            }
        ],
        "projects": [
            {
                "name": "Library catalog API",
                "description": "Spring Boot CRUD service.",
                "technologies": ["Java", "Spring Boot", "SQL"],
                "outcomes": "Student project.",
            }
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "employment",
                "title": "Spring Boot catalog",
                "description": "Implemented Java REST endpoints.",
                "skill_name": "Java",
            }
        ],
    },
    {
        "profile_key": "P8",
        "role_family": "junior_cloud_devops",
        "full_name": "Sami Haddad",
        "email": "sami.haddad.eval@example.test",
        "phone": "+33 6 00 00 00 08",
        "location": "Bordeaux, France",
        "professional_summary": (
            "Administrateur systeme en reconversion vers le cloud et le DevOps. "
            "Docker, Kubernetes, Terraform et AWS. Peu de code applicatif."
        ),
        "years_of_experience": "4",
        "seniority": "junior",
        "cv_language": "fr",
        "cv_layout": "two_column",
        "gaps": ["application development", "Python packaging"],
        "career_transition": "sysadmin to cloud/DevOps",
        "preferences": {
            "target_roles": ["Junior DevOps", "Cloud Engineer"],
            "target_countries": ["France"],
            "contract_types": ["CDI", "CDD"],
            "work_arrangements": ["hybrid", "remote"],
            "seniority_levels": ["junior", "mid"],
            "salary_min": 34000,
            "salary_max": 42000,
            "salary_currency": "EUR",
            "languages": ["French", "English"],
        },
        "skills": [
            _skill("Linux", "advanced"),
            _skill("Docker", "intermediate"),
            _skill("Kubernetes", "beginner"),
            _skill("Terraform", "beginner"),
            _skill("AWS", "beginner"),
            _skill("Bash", "intermediate"),
        ],
        "experience": [
            {
                "company": "Garonne Hosting",
                "job_title": "System administrator",
                "location": "Bordeaux, France",
                "start_date": "2021-06-01",
                "end_date": None,
                "description": "Maintains Linux servers. Started Docker and Terraform in 2025.",
            }
        ],
        "education": [
            {
                "institution": "AFPA Bordeaux",
                "degree": "Titre professionnel",
                "field_of_study": "Technicien systemes",
                "start_date": "2019-01-01",
                "end_date": "2020-12-01",
                "description": "Vocational training, not a university degree.",
            }
        ],
        "projects": [
            {
                "name": "Homelab cluster",
                "description": "Three-node Kubernetes lab with Terraform for cloud VMs.",
                "technologies": ["Kubernetes", "Terraform", "Docker", "AWS"],
                "outcomes": "Personal lab, not a production estate.",
            }
        ],
        "certifications": [],
        "evidence": [
            {
                "evidence_type": "project",
                "title": "Homelab Kubernetes",
                "description": "Runs a personal Kubernetes cluster.",
                "skill_name": "Kubernetes",
            }
        ],
    },
]


def _job(
    key: str,
    title: str,
    company: str,
    location: str,
    country: str | None,
    work: str | None,
    contract: str | None,
    seniority: str | None,
    description_body: str,
    requirements: list[dict[str, Any]],
    *,
    salary_min: int | None = None,
    salary_max: int | None = None,
    salary_currency: str | None = None,
    languages: list[str] | None = None,
    coverage_tags: list[str] | None = None,
) -> dict[str, Any]:
    description = f"{SYNTHETIC_JOB_LABEL}\nTitle: {title}\nCompany: {company}\nLocation: {location}\n{description_body}"
    return {
        "job_key": key,
        "title": title,
        "company_name": company,
        "location_text": location,
        "country": country,
        "work_arrangement": work,
        "contract_type": contract,
        "seniority": seniority,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": salary_currency,
        "salary_period": "year" if salary_min else None,
        "language_requirements": languages or [],
        "original_description": description,
        "canonical_url": f"https://eval.jobpilot.test/jobs/{key.lower()}",
        "external_id": key,
        "requirements_ground_truth": requirements,
        "coverage_tags": coverage_tags or [],
        "synthetic": True,
        "not_a_real_opportunity": True,
        "fixture_label": SYNTHETIC_JOB_LABEL,
    }


def _req(name: str, category: str = "technical", requirement_type: str = "required") -> dict[str, Any]:
    return {
        "name": name,
        "normalized_name": name.lower(),
        "requirement_type": requirement_type,
        "category": category,
    }


JOBS: list[dict[str, Any]] = [
    _job(
        "J01",
        "Junior Data Engineer",
        "Mtp Analytics Fixture",
        "Montpellier, France",
        "FR",
        "hybrid",
        "CDI",
        "junior",
        "Contract: CDI. Hybrid role in Montpellier. Python and SQL are required. Airflow is preferred. Salary 32000-36000 EUR.",
        [_req("Python"), _req("SQL"), _req("Airflow", requirement_type="preferred")],
        salary_min=32000,
        salary_max=36000,
        salary_currency="EUR",
        languages=["French"],
        coverage_tags=["junior", "data_engineer", "montpellier", "france", "cdi"],
    ),
    _job(
        "J02",
        "Data Scientist internship",
        "Lille Lab Fixture",
        "Lille, France",
        "FR",
        "on-site",
        "internship",
        "junior",
        "Internship. Python, pandas and statistics are required. French and English are required. Salary is not listed.",
        [_req("Python"), _req("pandas"), _req("Statistics"), _req("French", "language"), _req("English", "language")],
        languages=["French", "English"],
        coverage_tags=["internship", "data_scientist", "france", "missing_salary"],
    ),
    _job(
        "J03",
        "Junior AI Engineer RAG",
        "France Remote Fixture",
        "France, remote",
        "FR",
        "remote",
        "CDI",
        "junior",
        "Remote in France. Python, RAG and LLM experience are required. FastAPI is preferred.",
        [_req("Python"), _req("RAG"), _req("LLM"), _req("FastAPI", requirement_type="preferred")],
        salary_min=34000,
        salary_max=42000,
        salary_currency="EUR",
        coverage_tags=["junior", "ai_rag", "france", "remote"],
    ),
    _job(
        "J04",
        "Junior Python Backend",
        "Loire Soft Fixture",
        "Lyon, France",
        "FR",
        "hybrid",
        "CDD",
        "junior",
        "CDD in Lyon. Python and FastAPI are required. Docker is preferred. PostgreSQL is required.",
        [_req("Python"), _req("FastAPI"), _req("PostgreSQL"), _req("Docker", requirement_type="preferred")],
        salary_min=30000,
        salary_max=38000,
        salary_currency="EUR",
        coverage_tags=["junior", "python_backend", "france", "cdd"],
    ),
    _job(
        "J05",
        "Junior Java Backend",
        "Sud Catalog Fixture",
        "Montpellier, France",
        "FR",
        "on-site",
        "CDI",
        "junior",
        "On-site Montpellier. Java and Spring Boot are required. SQL is required.",
        [_req("Java"), _req("Spring Boot"), _req("SQL")],
        salary_min=31000,
        salary_max=37000,
        salary_currency="EUR",
        coverage_tags=["junior", "java_backend", "montpellier"],
    ),
    _job(
        "J06",
        "Junior DevOps Engineer",
        "EU Cloud Fixture",
        "Europe, remote",
        None,
        "remote",
        "CDI",
        "junior",
        "EU remote. Docker, Kubernetes and AWS are required. Terraform is preferred.",
        [_req("Docker"), _req("Kubernetes"), _req("AWS"), _req("Terraform", requirement_type="preferred")],
        coverage_tags=["junior", "devops", "eu_remote"],
    ),
    _job(
        "J07",
        "Data Engineer",
        "Hexa Pipeline Fixture",
        "France, hybrid",
        "FR",
        "hybrid",
        "CDI",
        "mid",
        "Mid-level. Python, SQL, Spark and Airflow are required. AWS is preferred.",
        [_req("Python"), _req("SQL"), _req("Spark"), _req("Airflow"), _req("AWS", requirement_type="preferred")],
        salary_min=45000,
        salary_max=55000,
        salary_currency="EUR",
        coverage_tags=["mid", "data_engineer", "france"],
    ),
    _job(
        "J08",
        "Senior Machine Learning Engineer",
        "Paris Models Fixture",
        "Paris, France",
        "FR",
        "hybrid",
        "CDI",
        "senior",
        "Senior staff-track role. Python, PyTorch and MLOps are required. 6+ years of experience as a software engineer.",
        [_req("Python"), _req("PyTorch"), _req("MLOps"), _req("6+ years of experience", "experience")],
        salary_min=70000,
        salary_max=90000,
        salary_currency="EUR",
        coverage_tags=["senior", "staff", "ml_engineer", "france"],
    ),
    _job(
        "J09",
        "AI Research Engineer - 100% Remote Worldwide",
        "Worldwide Lab Fixture",
        "Remote job",
        None,
        "remote",
        "CDI",
        "mid",
        "This role is 100% remote worldwide. Python and machine learning are required. Location text is stored as Remote job.",
        [_req("Python"), _req("Machine learning")],
        coverage_tags=["worldwide_remote", "unspecified_remote_location_text"],
    ),
    _job(
        "J10",
        "Machine Learning Engineer",
        "EMEA Only Fixture",
        "EMEA",
        None,
        "remote",
        "CDI",
        "senior",
        "Remote within EMEA. Python and PyTorch are required. France is not named.",
        [_req("Python"), _req("PyTorch")],
        coverage_tags=["emea", "europe_remote", "senior"],
    ),
    _job(
        "J11",
        "Graduate Data Engineer programme",
        "Campus Data Fixture",
        "France",
        "FR",
        "hybrid",
        "CDI",
        "graduate",
        "Graduate programme. Python and SQL are required. Salary is not listed.",
        [_req("Python"), _req("SQL")],
        coverage_tags=["graduate", "missing_salary", "france"],
    ),
    _job(
        "J12",
        "Backend engineer",
        "Incomplete Spec Fixture",
        "France",
        "FR",
        None,
        None,
        None,
        "We are hiring a backend engineer. The stack is not fully listed. Nice team.",
        [],
        coverage_tags=["incomplete_requirements"],
    ),
    _job(
        "J13",
        "Ingenieur data junior",
        "Atelier FR Fixture",
        "Montpellier, France",
        "FR",
        "hybrid",
        "alternance",
        "junior",
        "Alternance a Montpellier. Maitrise de Python et SQL exigee. Airflow souhaite.",
        [_req("Python"), _req("SQL"), _req("Airflow", requirement_type="preferred")],
        coverage_tags=["alternance", "french_wording", "montpellier"],
    ),
    _job(
        "J14",
        "Junior Cloud Engineer",
        "Remote Unspecified Fixture",
        "Remote",
        None,
        "remote",
        "CDD",
        "junior",
        "Fully remote. Eligibility countries are not stated. Docker and Linux are required.",
        [_req("Docker"), _req("Linux")],
        coverage_tags=["unspecified_remote", "cdd", "devops"],
    ),
    _job(
        "J15",
        "Staff AI Engineer",
        "Lead Track Fixture",
        "Paris, France",
        "FR",
        "hybrid",
        "CDI",
        "staff",
        "Staff role. Python, RAG and Kubernetes are required.",
        [_req("Python"), _req("RAG"), _req("Kubernetes")],
        salary_min=80000,
        salary_max=100000,
        salary_currency="EUR",
        coverage_tags=["staff", "senior", "ai_rag"],
    ),
    _job(
        "J16",
        "Data Engineer",
        "Bordeaux Onsite Fixture",
        "Bordeaux, France",
        "FR",
        "on-site",
        "CDI",
        "mid",
        "On-site Bordeaux. Python, SQL and Spark are required.",
        [_req("Python"), _req("SQL"), _req("Spark")],
        salary_min=42000,
        salary_max=50000,
        salary_currency="EUR",
        coverage_tags=["mid", "france", "on-site"],
    ),
]


LABELLED_STATUS_PROBES: list[dict[str, Any]] = [
    {
        "profile_key": "P1",
        "job_key": "J01",
        "requirement": "Python",
        "expected_skill_status": "verified_match",
    },
    {
        "profile_key": "P1",
        "job_key": "J01",
        "requirement": "SQL",
        "expected_skill_status": "verified_match",
    },
    {
        "profile_key": "P1",
        "job_key": "J07",
        "requirement": "Spark",
        "expected_skill_status": "confirmed_missing",
    },
    {
        "profile_key": "P7",
        "job_key": "J05",
        "requirement": "Java",
        "expected_skill_status": "verified_match",
    },
    {
        "profile_key": "P7",
        "job_key": "J01",
        "requirement": "Python",
        "expected_skill_status": "confirmed_missing",
    },
    {
        "profile_key": "P4",
        "job_key": "J04",
        "requirement": "FastAPI",
        "expected_skill_status": "verified_match",
    },
    {
        "profile_key": "P8",
        "job_key": "J06",
        "requirement": "Kubernetes",
        "expected_skill_status": "verified_match",
    },
    {
        "profile_key": "P3",
        "job_key": "J02",
        "requirement": "pandas",
        "expected_skill_status": "verified_match",
    },
]


P0_CONTROLLED_RUN = {
    "profile_id": "P0",
    "kind": "owner_controlled_run",
    "included_in_synthetic_dataset": False,
    "writes_allowed": False,
    "instructions": (
        "P0 is the owner's real profile. Execute later against the owner's "
        "database in read-only mode. Do not copy, invent, or overwrite owner "
        "facts. This laboratory never loads P0."
    ),
}


def profile_uuid(profile_key: str):
    return eval_uuid("profile", profile_key)


def job_uuid(job_key: str):
    return eval_uuid("job", job_key)


def catalog_manifest() -> dict[str, Any]:
    return {
        "dataset_version": DATASET_VERSION,
        "synthetic_only": True,
        "profile_count": len(PROFILES),
        "job_count": len(JOBS),
        "p0": P0_CONTROLLED_RUN,
        "profiles": [item["profile_key"] for item in PROFILES],
        "jobs": [item["job_key"] for item in JOBS],
    }
