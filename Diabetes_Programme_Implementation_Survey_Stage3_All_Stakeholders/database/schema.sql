PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS programmes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    level TEXT NOT NULL CHECK(level IN ('national','state','district','other')),
    state_id INTEGER REFERENCES states(id),
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    source_reference TEXT
);

CREATE TABLE IF NOT EXISTS hospitals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    state_id INTEGER NOT NULL REFERENCES states(id),
    district TEXT,
    facility_name TEXT NOT NULL,
    facility_type TEXT,
    registration_status TEXT NOT NULL DEFAULT 'pending'
      CHECK(registration_status IN ('pending','approved','rejected')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hospital_programmes (
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id),
    programme_id INTEGER NOT NULL REFERENCES programmes(id),
    implementation_status TEXT,
    PRIMARY KEY (hospital_id, programme_id)
);

CREATE TABLE IF NOT EXISTS questionnaire_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    questionnaire_version_id INTEGER NOT NULL REFERENCES questionnaire_versions(id),
    question_code TEXT NOT NULL,
    section_code TEXT NOT NULL,
    stakeholder_category TEXT,
    programme_scope TEXT NOT NULL DEFAULT 'common',
    question_type TEXT NOT NULL,
    text_en TEXT NOT NULL,
    text_hi TEXT,
    required INTEGER NOT NULL DEFAULT 0,
    display_order INTEGER NOT NULL DEFAULT 0,
    UNIQUE(questionnaire_version_id, question_code)
);

CREATE TABLE IF NOT EXISTS question_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES questions(id),
    option_value TEXT NOT NULL,
    label_en TEXT NOT NULL,
    label_hi TEXT,
    display_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS survey_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id),
    stakeholder_category TEXT NOT NULL,
    language_code TEXT NOT NULL CHECK(language_code IN ('en','hi')),
    filling_mode TEXT NOT NULL CHECK(filling_mode IN ('self_filled','interviewer_assisted')),
    consent_given INTEGER NOT NULL CHECK(consent_given IN (0,1)),
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS submission_programmes (
    submission_id INTEGER NOT NULL REFERENCES survey_submissions(id),
    programme_id INTEGER NOT NULL REFERENCES programmes(id),
    PRIMARY KEY (submission_id, programme_id)
);

CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id INTEGER NOT NULL REFERENCES survey_submissions(id),
    question_id INTEGER NOT NULL REFERENCES questions(id),
    answer_text TEXT,
    answer_json TEXT,
    UNIQUE(submission_id, question_id)
);
