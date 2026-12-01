"""Seed verified public reference data, configurable pricing plans, and optional demo accounts."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import ENABLE_DEMO_MODE
from app.database import db_session
from app.security import hash_password


def seed_initial_data(db_path: Path | None = None) -> None:
    """Idempotently seed pricing plans, official funding schemes, legal guides, articles, and demo users."""
    with db_session(db_path) as conn:
        _seed_pricing_plans(conn)
        _seed_funding_resources(conn)
        _seed_legal_resources(conn)
        _seed_learning_articles(conn)
        _seed_mentors(conn)
        _seed_accounts(conn)


def _seed_pricing_plans(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM pricing_plans").fetchone()[0] > 0:
        return
    plans = [
        (
            "free",
            "Free Plan",
            0,
            "Forever free",
            "Essential startup exploration, dataset research, and basic idea validation for students and first-time founders.",
            json.dumps([
                "Up to 2 Startup Projects",
                "Indian Startup Funding Explorer (5,006 historical rounds)",
                "Indicative AI Idea Validator (Starter)",
                "Financial Break-Even & Projection Calculator",
                "Government Schemes & Indian Legal Guidance Library",
                "10-Stage Startup Roadmap Tracker",
            ]),
            0,
        ),
        (
            "premium",
            "Premium Subscription",
            999,
            "per month",
            "Full AI-powered startup workspace with unlimited projects, deep market research, business plans, and PDF reports.",
            json.dumps([
                "Unlimited Startup Projects",
                "Full AI Idea Validation, Market Research & Competitor Matrix",
                "17-Section Editable Business Plan & Lean Canvas Versions",
                "Unlimited AI Startup & Dataset Research Assistant",
                "Branded PDF Report Exports & Version History",
                "Priority Mentor Consultation Requests",
            ]),
            1,
        ),
        (
            "per_project",
            "Per-Project Launch Pack",
            2999,
            "per project",
            "Complete end-to-end planning package for a single high-priority startup venture without recurring monthly billing.",
            json.dumps([
                "All Premium Tools for 1 Dedicated Startup Project",
                "Complete 17-Section Business Plan + 3-Year Financial Model",
                "Sector & City Benchmark Pack from Historical Funding Data",
                "Custom 10-Stage Execution Roadmap",
                "Lifetime Access to Project PDF Exports",
            ]),
            0,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO pricing_plans (slug, name, price_inr, billing_cycle, description, features_json, is_featured)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        plans,
    )


def _seed_funding_resources(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM funding_resources").fetchone()[0] > 0:
        return
    schemes = [
        (
            "Startup India Seed Fund Scheme (SISFS)",
            "Startup India",
            "Financial assistance provided through DPIIT-approved incubators for proof of concept, prototype development, product trials, market entry, and commercialization.",
            "DPIIT-recognized startup incorporated not more than 2 years ago at the time of application, with a business idea to develop a scalable product or service.",
            "Up to ₹20 Lakhs as grant for validation/PoC/prototype, and up to ₹50 Lakhs via convertible debentures or debt-linked instruments for market entry/scaling.",
            "Certificate of Incorporation, DPIIT Recognition Certificate, Pitch Deck, Bank Details, Incubator Selection Form.",
            "https://seedfund.startupindia.gov.in/",
            "All",
            "India",
            "Idea / MVP",
            "2026-01-15",
        ),
        (
            "Pradhan Mantri MUDRA Yojana (PMMY)",
            "MUDRA",
            "Collateral-free micro-enterprise loans offered through scheduled commercial banks, RRBs, NBFCs, and MFIs for non-corporate, non-farm small/micro enterprises.",
            "Indian citizens with a viable non-farm income-generating business plan in manufacturing, trading, or services.",
            "Loans across Shishu (up to ₹50,000), Kishor (₹50,001 to ₹5 Lakhs), Tarun (₹5 Lakhs to ₹10 Lakhs), and Tarun Plus (up to ₹20 Lakhs for eligible repeat borrowers).",
            "Identity & Address Proof (Aadhaar/PAN), Business Address Proof, Quotations for machinery/equipment, Project Report.",
            "https://www.mudra.org.in/",
            "Manufacturing, Retail, Services",
            "India",
            "Early / Small Business",
            "2026-01-15",
        ),
        (
            "Udyam MSME Registration & Support",
            "MSME support",
            "Official online registration under the Ministry of MSME enabling micro, small, and medium enterprises to access priority sector lending, subsidies, and protection against delayed payments.",
            "Micro, small, and medium enterprises meeting investment in plant/machinery and annual turnover thresholds under the MSMED Act.",
            "Collateral-free credit guarantee eligibility (CGTMSE), lower interest rates, government tender preference, patent/trademark fee concessions.",
            "Aadhaar Number, PAN Card, GSTIN (if applicable), Bank Account Details.",
            "https://udyamregistration.gov.in/",
            "All",
            "India",
            "All",
            "2026-01-15",
        ),
        (
            "CGTMSE Credit Guarantee Scheme",
            "Bank financing",
            "Credit Guarantee Fund Trust for Micro and Small Enterprises jointly set up by Ministry of MSME and SIDBI to facilitate collateral-free institutional credit.",
            "New and existing Micro and Small Enterprises (manufacturing & services) seeking loans from Member Lending Institutions.",
            "Guarantee coverage for credit facilities without third-party guarantee or collateral security (subject to bank appraisal).",
            "Udyam Registration, Detailed Project Report (DPR), KYC Documents, Financial Projections.",
            "https://www.cgtmse.in/",
            "Manufacturing, Services, Tech",
            "India",
            "MVP / Growth",
            "2026-01-15",
        ),
        (
            "Stand-Up India Scheme",
            "Government schemes",
            "Facilitates bank loans between ₹10 Lakhs and ₹1 Crore to at least one SC/ST borrower and one woman borrower per bank branch for greenfield enterprises.",
            "SC/ST and/or Women entrepreneurs above 18 years of age setting up a new (greenfield) enterprise in manufacturing, services, trading, or agri-allied sectors.",
            "Composite bank loan (term loan + working capital) between ₹10 Lakhs and ₹1 Crore with RuPay debit card and handholding support.",
            "Identity Proof, Caste/Category Proof (if applicable), Business Plan, Address & Incorporation Docs.",
            "https://www.standupmitra.in/",
            "Manufacturing, Services, Agri-allied",
            "India",
            "Early Stage",
            "2026-01-15",
        ),
        (
            "Atal Innovation Mission (AIM) — Atal Incubation Centres",
            "Incubators",
            "NITI Aayog initiative supporting world-class incubators across universities and institutions offering workspace, mentorship, labs, and ecosystem connections.",
            "Early-stage innovators and startups aligned with host AIC sector focus areas.",
            "Co-working infrastructure, lab access, mentorship, investor demo days, and ecosystem referrals.",
            "Startup Pitch Deck, Founder Profiles, Prototype/Problem Brief.",
            "https://aim.gov.in/",
            "DeepTech, HealthTech, CleanTech, EdTech",
            "India",
            "Idea / MVP",
            "2026-01-15",
        ),
        (
            "SIDBI Fund of Funds for Startups (FFS)",
            "Venture capital",
            "₹10,000 Crore corpus managed by SIDBI that invests in SEBI-registered Alternative Investment Funds (AIFs), which in turn invest in DPIIT-recognized Indian startups.",
            "Startups do not apply directly to SIDBI; they raise equity capital from SEBI-registered AIFs supported under FFS.",
            "Catalyses domestic venture capital availability across Seed, Pre-Series A, and Series A stages.",
            "Pitch Deck, Cap Table, Audited Financials, Traction Metrics (submitted to participating AIFs).",
            "https://www.sidbivcf.in/",
            "Technology, SaaS, FinTech, Consumer",
            "India",
            "Seed / Series A+",
            "2026-01-15",
        ),
        (
            "Startup India DPIIT Recognition & Section 80-IAC Tax Exemption",
            "Grants",
            "Official recognition portal for startups in India unlocking self-certification compliance, fast-track IP examination, and eligibility to apply for 3-year income tax holiday.",
            "Private Limited Company, Partnership Firm, or LLP incorporated in India under 10 years old with turnover below ₹100 Crore working on innovation/scalability.",
            "Self-certification under labour & environment laws, 80% patent fee rebate, fast-track trademark processing, and eligibility for 80-IAC application.",
            "Certificate of Incorporation/Registration, PAN, Brief write-up on innovation & scalability, Website/Deck.",
            "https://www.startupindia.gov.in/",
            "All",
            "India",
            "All",
            "2026-01-15",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO funding_resources (
            name, category, description, eligibility, benefits, required_documents,
            official_url, industry_focus, location_focus, stage_focus, last_verified_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        schemes,
    )


def _seed_legal_resources(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM legal_resources").fetchone()[0] > 0:
        return
    topics = [
        (
            "Sole Proprietorship",
            "Business Structure",
            "An unincorporated business owned, managed, and taxed under a single individual's PAN.",
            "Simplest and lowest-cost way for solo founders, freelancers, or local retail/service businesses to begin operations.",
            "Single founders testing an early-stage business or small local service without external equity investors.",
            "Obtain PAN, open a current bank account using two prescribed identity/business proofs (such as Udyam Registration or Shop & Establishment licence), and register for GST if thresholds apply.",
            "PAN Card, Aadhaar Card, Address Proof of business premises, Rent Agreement / NOC if rented.",
            "https://udyamregistration.gov.in/",
            "Suitable for solo non-equity ventures; carries unlimited personal liability.",
            "2026-01-15",
        ),
        (
            "Partnership Firm",
            "Business Structure",
            "A business owned by two or more partners governed by the Indian Partnership Act, 1932 and a written Partnership Deed.",
            "Formalizes profit-sharing, capital contribution, and responsibilities among co-founders without full corporate compliance.",
            "Traditional family businesses, small agencies, or 2+ co-founders not planning immediate VC equity fundraising.",
            "Draft Partnership Deed on stamp paper, sign before witnesses, apply for firm PAN, and optionally register with the state Registrar of Firms.",
            "Partnership Deed, PAN/Aadhaar of all partners, Business Address Proof.",
            "https://www.incometax.gov.in/",
            "Optional registration with Registrar of Firms (strongly recommended to enforce legal rights); partners have unlimited liability.",
            "2026-01-15",
        ),
        (
            "Limited Liability Partnership (LLP)",
            "Business Structure",
            "A corporate body under the LLP Act, 2008 combining partnership flexibility with limited liability protection.",
            "Protects partners' personal assets from business debts while keeping compliance lighter than a Private Limited Company.",
            "Consulting firms, bootstrapped tech agencies, professional service teams, and co-founded businesses not raising equity VC.",
            "Obtain DSC & DPIN for designated partners, reserve LLP name via MCA RUN-LLP, file FiLLiP incorporation form, and file LLP Agreement within 30 days.",
            "PAN/Aadhaar of Partners, Address Proof, Utility Bill + NOC for registered office, Digital Signature Certificate (DSC).",
            "https://www.mca.gov.in/",
            "Mandatory annual filings (Form 8 & Form 11) with MCA regardless of turnover.",
            "2026-01-15",
        ),
        (
            "Private Limited Company (Pvt Ltd)",
            "Business Structure",
            "A separate legal entity under the Companies Act, 2013 with shareholders, directors, and transferable equity shares.",
            "Standard structure required by angel investors and venture capital funds; also required for DPIIT startup equity incentives.",
            "Growth-oriented startups planning to raise angel/VC funding, issue ESOPs, or scale nationally.",
            "Obtain DSC for directors, reserve company name via SPICe+ Part A on MCA portal, file SPICe+ Part B (includes DIN, PAN, TAN, EPFO, ESIC, bank account), receive Certificate of Incorporation.",
            "PAN, Aadhaar/Passport, Director photographs, Bank Statement/Utility bill, Registered Office proof & NOC.",
            "https://www.mca.gov.in/",
            "Requires minimum 2 directors and 2 shareholders, statutory auditor appointment, and annual ROC filings.",
            "2026-01-15",
        ),
        (
            "Udyam (MSME) Registration",
            "Government Registration",
            "Zero-cost online registration certifying a business as a Micro, Small, or Medium Enterprise.",
            "Unlocks priority bank credit, government tender preferences, collateral-free guarantee schemes, and delayed payment protection.",
            "Any eligible manufacturing or service enterprise (Proprietorship, Partnership, LLP, or Pvt Ltd).",
            "Visit udyamregistration.gov.in, validate Aadhaar via OTP, enter PAN & enterprise details, and download the instant Udyam Certificate.",
            "Aadhaar Number of proprietor/managing partner/director, PAN, Bank Account details.",
            "https://udyamregistration.gov.in/",
            "Free government portal — never pay third-party fees claiming mandatory charges.",
            "2026-01-15",
        ),
        (
            "GST Registration",
            "Tax & Compliance",
            "Goods and Services Tax identification (15-digit GSTIN) required above statutory turnover limits or for interstate/e-commerce supply.",
            "Legally collect GST on taxable supplies, issue GST-compliant invoices, and claim Input Tax Credit (ITC).",
            "Mandatory when aggregate turnover exceeds ₹40 Lakhs (goods) / ₹20 Lakhs (services) [₹20L/₹10L in special category states], or for interstate taxable supply & certain e-commerce sellers.",
            "Apply online at gst.gov.in (TRN generation -> Part B application -> Aadhaar authentication -> ARN & GSTIN issuance).",
            "PAN, Aadhaar, Business Registration Proof, Registered Office Address Proof, Bank Cancelled Cheque/Statement, Photo.",
            "https://www.gst.gov.in/",
            "Threshold exemptions vary by goods vs services, state category, and interstate/online marketplace rules.",
            "2026-01-15",
        ),
        (
            "Trademark Registration",
            "Intellectual Property",
            "Legal protection of your brand name, logo, or tagline under the Trade Marks Act, 1999 across 45 Nice classes.",
            "Prevents competitors from copying your brand identity and builds verifiable IP value.",
            "Any startup launching a consumer brand, software product, or D2C label.",
            "Run public trademark search on IP India portal, identify relevant classes, file Form TM-A online (50% fee concession for Individuals/Startups/MSMEs), respond to examination if raised.",
            "Logo/Wordmark file, Applicant identity & Udyam/DPIIT certificate (for fee rebate), Power of Attorney (if via agent), User Affidavit (if prior use).",
            "https://ipindia.gov.in/",
            "DPPIT-recognized startups & MSMEs pay ₹4,500 per class (vs ₹9,000 for large entities) when filing online.",
            "2026-01-15",
        ),
        (
            "PAN, TAN & Startup Taxation",
            "Tax & Compliance",
            "Permanent Account Number (PAN) for income tax identity and Tax Deduction Account Number (TAN) for deducting TDS.",
            "Required for opening corporate bank accounts, filing income tax returns, and deducting TDS on salaries or vendor payments.",
            "All businesses (Proprietors use individual PAN; Firms/LLPs/Pvt Ltd need separate entity PAN; TAN needed when deducting TDS).",
            "Entity PAN/TAN is auto-issued via MCA SPICe+ for companies, or via NSDL/UTIITSL portals for Partnerships/LLPs.",
            "Certificate of Incorporation / Partnership Deed, Authorized Signatory KYC.",
            "https://www.incometax.gov.in/",
            "Consult a Chartered Accountant for TDS, advance tax, and Section 80-IAC eligibility.",
            "2026-01-15",
        ),
        (
            "Industry-Specific Licences (FSSAI, Shop & Establishment, IEC)",
            "Sector Licences",
            "Mandatory operational clearances depending on business category, premises, and import/export activity.",
            "Ensures legal compliance before selling food products, operating physical offices/shops, or trading internationally.",
            "Food/F&B startups need FSSAI; physical commercial offices/retailers need state Shop & Establishment Act registration; exporters/importers need DGFT IEC.",
            "Apply on respective government portals: FoSCoS for FSSAI, State Labour Dept portal for Shop & Establishment, DGFT portal for IEC.",
            "Business KYC, Premises Address Proof, Product/Activity details, Food Safety Plan (for FSSAI).",
            "https://foscos.fssai.gov.in/",
            "Strictly conditional on sector, state municipal rules, and annual turnover.",
            "2026-01-15",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO legal_resources (
            topic_name, category, meaning, why_required, who_needs_it, application_process,
            required_documents, official_url, applicability_conditions, last_verified_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        topics,
    )


def _seed_learning_articles(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM learning_articles").fetchone()[0] > 0:
        return
    articles = [
        (
            "How to Validate a Startup Idea Before Writing Code",
            "Idea Validation",
            "Learn how to interview 15-20 target customers, quantify pain points, and run low-cost smoke tests before building an MVP.",
            "Start with the problem, not the product. Define who experiences the problem weekly, how they solve it today, and what measurable cost (time or money) they incur. Use Startup Sarthi's Idea Validator and Lean Canvas to document hypotheses before spending capital.",
            "Startup Sarthi Guide",
            "https://www.startupindia.gov.in/content/sih/en/reources/online-courses.html",
        ),
        (
            "Understanding TAM, SAM, and SOM Without Guessing",
            "Market Research",
            "A beginner-friendly walkthrough on sizing your Total, Serviceable, and Obtainable market using verifiable bottom-up math.",
            "Avoid top-down clichés like 'if we get 1% of India's market'. Instead, calculate SOM bottom-up: (Target reachable customers in your launch city) x (Realistic conversion rate) x (Annual revenue per customer). Cross-check sector activity using Startup Sarthi's Historical Funding Explorer.",
            "Startup Sarthi Guide",
            "https://www.startupindia.gov.in/",
        ),
        (
            "Indian Startup Funding Stages Explained: Pre-Seed to Series C",
            "Funding",
            "Decode what investors expect at Angel, Pre-Seed, Seed, Pre-Series A, and Series A stages based on Indian ecosystem patterns.",
            "In early rounds (Pre-Seed/Seed), investors back founder-problem fit and early customer validation. By Series A, repeatable unit economics and retention matter most. Explore 5,006 historical Indian rounds in the Startup Directory to see real stage patterns.",
            "Startup Sarthi Research",
            "https://www.sidbivcf.in/",
        ),
        (
            "Unit Economics & Break-Even Basics for First-Time Founders",
            "Finance",
            "Master Fixed Costs, Variable Cost per Unit, Contribution Margin, and Break-Even Quantity with practical examples.",
            "Contribution Margin = Selling Price - Variable Cost per Unit. Your business only generates net profit once units sold exceed Fixed Costs / Contribution Margin. Model your exact numbers inside Startup Sarthi's Financial Planner.",
            "Startup Sarthi Finance Guide",
            "https://udyamregistration.gov.in/",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO learning_articles (title, category, summary, content, source_label, external_url)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        articles,
    )


def _seed_mentors(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM mentors").fetchone()[0] > 0:
        return
    # Note: Sample mentor directory entries start with is_verified = 0 so we never display fake verified mentors.
    # Admins can add real mentors and mark them verified via the Admin Panel.
    mentors = [
        (
            "Sample Mentor — Early-Stage Product & Validation",
            "Illustrative Mentor Profile (Awaiting Admin Verification)",
            "Idea Validation, MVP Scoping, Customer Discovery",
            8,
            "SaaS & Technology",
            "Sample mentor slot demonstrating consultation workflow. Admins can replace or verify real ecosystem mentors in the Admin Dashboard.",
            "Weekends (IST) — Sample Schedule",
            "",
            0,
        ),
        (
            "Sample Mentor — Finance, Unit Economics & MSME Schemes",
            "Illustrative Mentor Profile (Awaiting Admin Verification)",
            "Financial Modelling, MUDRA/CGTMSE, Pricing Strategy",
            11,
            "FinTech & MSME",
            "Sample mentor slot covering Indian startup unit economics and government credit schemes. Mark verified in Admin only after real onboarding.",
            "Tue & Thu Evenings (IST) — Sample Schedule",
            "",
            0,
        ),
        (
            "Sample Mentor — D2C, Retail & Go-To-Market",
            "Illustrative Mentor Profile (Awaiting Admin Verification)",
            "D2C Marketing, Distribution Channels, Branding",
            7,
            "Retail & Consumer",
            "Sample mentor slot for consumer brands and college founder teams exploring launch channels.",
            "By Request — Sample Schedule",
            "",
            0,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO mentors (name, background, expertise, experience_years, industry, biography, availability, avatar_url, is_verified)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        mentors,
    )


def _seed_accounts(conn) -> None:
    # Seed default Admin account (if missing)
    admin_exists = conn.execute("SELECT id FROM profiles WHERE email = ?", ("admin@startupsarthi.in",)).fetchone()
    if not admin_exists:
        conn.execute(
            """
            INSERT INTO profiles (
                email, password_hash, full_name, role, is_active, email_verified,
                onboarding_completed, education_background, persona, startup_stage,
                preferred_industry, preferred_location, estimated_budget, business_goals
            ) VALUES (?, ?, ?, 'admin', 1, 1, 1, 'Platform Administration', 'Existing business owner', 'Already launched', 'SaaS & Technology', 'Bengaluru', '₹10L+', 'Manage Startup Sarthi ecosystem')
            """,
            ("admin@startupsarthi.in", hash_password("Admin@Sarthi2026"), "Platform Administrator"),
        )

    if ENABLE_DEMO_MODE:
        demo_email = "founder@demo.startupsarthi.in"
        demo_row = conn.execute("SELECT id FROM profiles WHERE email = ?", (demo_email,)).fetchone()
        if not demo_row:
            cur = conn.execute(
                """
                INSERT INTO profiles (
                    email, password_hash, full_name, role, is_active, email_verified,
                    onboarding_completed, education_background, persona, startup_stage,
                    preferred_industry, preferred_location, estimated_budget, business_goals
                ) VALUES (?, ?, ?, 'user', 1, 1, 1, 'B.Tech Computer Science', 'Student', 'Planning stage', 'EdTech', 'Bengaluru', '₹2 Lakhs - ₹5 Lakhs', 'Validate MVP and apply for SISFS grant')
                """,
                (demo_email, hash_password("Demo@Sarthi2026"), "Aarav Mehta (Demo)"),
            )
            demo_uid = cur.lastrowid
            conn.execute(
                "INSERT INTO subscriptions (user_id, plan_slug, status, amount_inr) VALUES (?, 'free', 'active', 0)",
                (demo_uid,),
            )
            st_cur = conn.execute(
                """
                INSERT INTO startups (
                    user_id, name, industry, business_description, business_category,
                    product_or_service, location, target_customers, estimated_investment,
                    current_stage, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    demo_uid,
                    "SkillBridge Campus (Sample Project)",
                    "EdTech",
                    "A vernacular micro-mentorship and skill-assessment platform connecting Tier-2/3 engineering students with industry practitioners for project-based hiring readiness.",
                    "B2C / EdTech",
                    "SaaS Web Platform",
                    "Bengaluru",
                    "College students and fresh graduates in Tier-2 and Tier-3 Indian cities",
                    350000.0,
                    "Planning stage",
                    "Active",
                ),
            )
            startup_id = st_cur.lastrowid
            starter_tasks = [
                ("Idea Development", "Document top 3 student employability pain points", "High", 1),
                ("Market Research", "Benchmark Indian EdTech funding trends in Startup Research", "High", 1),
                ("Idea Validation", "Interview 15 final-year students on placement readiness", "High", 0),
                ("Business Planning", "Finalize 17-section business plan and Lean Canvas", "Medium", 0),
                ("Financial Planning", "Run unit economics and 12-month cash flow model", "Medium", 0),
                ("Legal Preparation", "Compare LLP vs Private Limited for future SISFS grant", "Low", 0),
            ]
            for stage, title, priority, completed in starter_tasks:
                conn.execute(
                    """
                    INSERT INTO roadmap_tasks (user_id, startup_id, stage, title, description, priority, completed)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (demo_uid, startup_id, stage, title, f"Demo starter milestone for {stage}.", priority, completed),
                )
