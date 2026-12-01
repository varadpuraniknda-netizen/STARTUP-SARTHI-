-- Startup Sarthi — Supabase / PostgreSQL Complete Database Schema with Row Level Security (RLS)
-- Compatible with Supabase Auth (auth.users) and standalone PostgreSQL 15+

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Profiles (extends Supabase auth.users or standalone user record)
CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT,
    full_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    onboarding_completed BOOLEAN NOT NULL DEFAULT FALSE,
    education_background TEXT,
    persona TEXT,
    startup_stage TEXT,
    preferred_industry TEXT,
    preferred_location TEXT,
    estimated_budget TEXT,
    business_goals TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Startups
CREATE TABLE IF NOT EXISTS startups (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    industry TEXT NOT NULL,
    business_description TEXT NOT NULL,
    business_category TEXT NOT NULL DEFAULT 'General',
    product_or_service TEXT NOT NULL DEFAULT 'Product & Service',
    location TEXT NOT NULL DEFAULT 'India',
    target_customers TEXT NOT NULL DEFAULT '',
    estimated_investment NUMERIC(14,2) DEFAULT 0,
    current_stage TEXT NOT NULL DEFAULT 'Just an idea',
    status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Paused', 'Completed', 'Archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Idea Analyses
CREATE TABLE IF NOT EXISTS idea_analyses (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    overall_score INTEGER NOT NULL,
    category_scores JSONB NOT NULL,
    analysis_json JSONB NOT NULL,
    input_snapshot JSONB NOT NULL,
    provider_mode TEXT NOT NULL DEFAULT 'dataset-grounded',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Market Research
CREATE TABLE IF NOT EXISTS market_research (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT,
    city TEXT,
    industry TEXT NOT NULL,
    customer_segment TEXT,
    research_json JSONB NOT NULL,
    sources_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Competitors
CREATE TABLE IF NOT EXISTS competitors (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    competitor_name TEXT NOT NULL,
    website TEXT,
    products_services TEXT,
    pricing TEXT,
    customer_segment TEXT,
    strengths TEXT,
    weaknesses TEXT,
    source_reference TEXT,
    dataset_round_id TEXT,
    is_verified_source BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Business Plans
CREATE TABLE IF NOT EXISTS business_plans (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    sections_json JSONB NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Lean Canvases
CREATE TABLE IF NOT EXISTS lean_canvases (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    version_name TEXT NOT NULL DEFAULT 'v1',
    canvas_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Financial Models
CREATE TABLE IF NOT EXISTS financial_models (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    model_name TEXT NOT NULL DEFAULT 'Baseline Forecast',
    inputs_json JSONB NOT NULL,
    outputs_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Roadmap Tasks
CREATE TABLE IF NOT EXISTS roadmap_tasks (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    priority TEXT NOT NULL DEFAULT 'Medium' CHECK (priority IN ('Low', 'Medium', 'High')),
    due_date DATE,
    reminder_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    completed BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Funding Resources (Public read, Admin write)
CREATE TABLE IF NOT EXISTS funding_resources (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    eligibility TEXT NOT NULL,
    benefits TEXT NOT NULL,
    required_documents TEXT NOT NULL,
    official_url TEXT NOT NULL,
    industry_focus TEXT DEFAULT 'All',
    location_focus TEXT DEFAULT 'India',
    stage_focus TEXT DEFAULT 'All',
    last_verified_date DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Legal Resources (Public read, Admin write)
CREATE TABLE IF NOT EXISTS legal_resources (
    id BIGSERIAL PRIMARY KEY,
    topic_name TEXT NOT NULL,
    category TEXT NOT NULL,
    meaning TEXT NOT NULL,
    why_required TEXT NOT NULL,
    who_needs_it TEXT NOT NULL,
    application_process TEXT NOT NULL,
    required_documents TEXT NOT NULL,
    official_url TEXT NOT NULL,
    applicability_conditions TEXT NOT NULL,
    last_verified_date DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Mentors
CREATE TABLE IF NOT EXISTS mentors (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    background TEXT NOT NULL,
    expertise TEXT NOT NULL,
    experience_years INTEGER NOT NULL DEFAULT 0,
    industry TEXT NOT NULL,
    biography TEXT NOT NULL,
    availability TEXT NOT NULL,
    avatar_url TEXT,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. Mentor Requests
CREATE TABLE IF NOT EXISTS mentor_requests (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    mentor_id BIGINT NOT NULL REFERENCES mentors(id) ON DELETE CASCADE,
    startup_id BIGINT REFERENCES startups(id) ON DELETE SET NULL,
    topic TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Accepted', 'Completed', 'Declined')),
    feedback_rating INTEGER CHECK (feedback_rating BETWEEN 1 AND 5),
    feedback_comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. Conversations (AI Assistant)
CREATE TABLE IF NOT EXISTS conversations (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT REFERENCES startups(id) ON DELETE SET NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    message TEXT NOT NULL,
    context_meta JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Reports
CREATE TABLE IF NOT EXISTS reports (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    startup_id BIGINT NOT NULL REFERENCES startups(id) ON DELETE CASCADE,
    report_type TEXT NOT NULL,
    title TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    content_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. Subscriptions & Pricing Plans
CREATE TABLE IF NOT EXISTS pricing_plans (
    id BIGSERIAL PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    price_inr INTEGER NOT NULL DEFAULT 0,
    billing_cycle TEXT NOT NULL,
    description TEXT NOT NULL,
    features_json JSONB NOT NULL,
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    plan_slug TEXT NOT NULL REFERENCES pricing_plans(slug),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled', 'expired')),
    amount_inr INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ
);

-- 17. Feedback & Contact Enquiries
CREATE TABLE IF NOT EXISTS feedback (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    module TEXT NOT NULL,
    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contact_enquiries (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. Notifications
CREATE TABLE IF NOT EXISTS notifications (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    link_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. Historical Indian Startup Funding Dataset (2015-2026)
CREATE TABLE IF NOT EXISTS historical_startup_funding (
    round_id TEXT PRIMARY KEY,
    announced_date DATE,
    year INTEGER,
    company_name TEXT NOT NULL,
    company_domain TEXT,
    country TEXT,
    city TEXT,
    sector TEXT,
    founded_year INTEGER,
    stage TEXT,
    amount_usd NUMERIC(18,2),
    amount_status TEXT,
    lead_investor TEXT,
    investor_count INTEGER,
    news_mentions INTEGER,
    news_source TEXT,
    news_url TEXT,
    news_excerpt TEXT,
    fliar_profile_url TEXT,
    dataset_source TEXT NOT NULL DEFAULT 'fliarbi/indian-startup-funding (Hugging Face)'
);

-- Useful Indexes
CREATE INDEX IF NOT EXISTS idx_startups_user_id ON startups(user_id);
CREATE INDEX IF NOT EXISTS idx_idea_analyses_startup_id ON idea_analyses(startup_id);
CREATE INDEX IF NOT EXISTS idx_reports_user_startup ON reports(user_id, startup_id);
CREATE INDEX IF NOT EXISTS idx_hsf_company_name ON historical_startup_funding(company_name);
CREATE INDEX IF NOT EXISTS idx_hsf_sector ON historical_startup_funding(sector);
CREATE INDEX IF NOT EXISTS idx_hsf_city ON historical_startup_funding(city);
CREATE INDEX IF NOT EXISTS idx_hsf_year ON historical_startup_funding(year);
CREATE INDEX IF NOT EXISTS idx_hsf_stage ON historical_startup_funding(stage);
CREATE INDEX IF NOT EXISTS idx_hsf_lead_investor ON historical_startup_funding(lead_investor);

-- Enable Row Level Security (RLS) on user-owned tables
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE startups ENABLE ROW LEVEL SECURITY;
ALTER TABLE idea_analyses ENABLE ROW LEVEL SECURITY;
ALTER TABLE market_research ENABLE ROW LEVEL SECURITY;
ALTER TABLE competitors ENABLE ROW LEVEL SECURITY;
ALTER TABLE business_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE lean_canvases ENABLE ROW LEVEL SECURITY;
ALTER TABLE financial_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE roadmap_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE mentor_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;

-- Example RLS Policies (user can access only their own rows; admins have full access)
CREATE POLICY "Users manage own profile" ON profiles
    FOR ALL USING (auth.uid() = id OR EXISTS (SELECT 1 FROM profiles p WHERE p.id = auth.uid() AND p.role = 'admin'));

CREATE POLICY "Users manage own startups" ON startups
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own idea_analyses" ON idea_analyses
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own market_research" ON market_research
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own competitors" ON competitors
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own business_plans" ON business_plans
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own lean_canvases" ON lean_canvases
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own financial_models" ON financial_models
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own roadmap_tasks" ON roadmap_tasks
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own mentor_requests" ON mentor_requests
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own conversations" ON conversations
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own reports" ON reports
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users view own subscriptions" ON subscriptions
    FOR SELECT USING (auth.uid() = user_id);

CREATE POLICY "Users manage own notifications" ON notifications
    FOR ALL USING (auth.uid() = user_id);
