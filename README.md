# SimplifIQ — AI Lead Automation System

> **Capture → Enrich → Report → Deliver** — fully automated, zero human intervention.

When a prospect submits the intake form, the system automatically researches their company, 
generates a personalised AI audit PDF, and emails it to them — typically in under 30 seconds.

---

## Architecture Overview

```
Browser (HTML Form)
        │  POST /api/submit-lead (JSON)
        ▼
┌──────────────────────────────────────────────────────┐
│  Flask App  (app.py)                                  │
│                                                       │
│  1. validate_lead()     ← utils/validator.py         │
│  2. enrich_company()    ← utils/enrichment.py        │
│     ├─ scrape_website() (requests + BeautifulSoup)   │
│     └─ _ai_enrich()     (Claude claude-opus-4-5)     │
│  3. generate_report()   ← utils/pdf_generator.py    │
│     └─ ReportLab Platypus (multi-page PDF)           │
│  4. send_report_email() ← utils/email_sender.py     │
│     └─ SendGrid or SMTP                              │
│  5. log_to_sheets()     ← utils/sheets_logger.py    │  ← BONUS
│  6. upload_to_drive()   ← utils/drive_uploader.py  │  ← BONUS
└──────────────────────────────────────────────────────┘
        │  JSON response with pipeline status
        ▼
Browser (animated status panel → success message)
```

---

## Quickstart

### 1. Clone & Install

```bash
git clone <repo>
cd simplifiq
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env and fill in at minimum:
#   ANTHROPIC_API_KEY
#   SENDGRID_API_KEY  (or SMTP_* vars)
#   FROM_EMAIL
```

### 3. Run

```bash
chmod +x setup.sh && ./setup.sh   # one-time: venv + .env
.venv/bin/python app.py
# Open http://localhost:5000
```

**No API keys?** With default `EMAIL_DEV_MODE=auto`, the full pipeline still runs: scrape → PDF → delivery saved under `outbox/`. Add `ANTHROPIC_API_KEY` and SendGrid/SMTP for production behavior.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | ✅ Yes | Powers company enrichment & analysis |
| `SENDGRID_API_KEY` | ✅ One of these | SendGrid for email delivery |
| `SMTP_HOST/USER/PASS` | ✅ One of these | SMTP fallback (e.g. Gmail) |
| `FROM_EMAIL` | ✅ Yes | Sender address |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | BONUS | Google service account (JSON string) |
| `SHEETS_ID` | BONUS | Google Sheet ID from its URL |
| `DRIVE_FOLDER_ID` | BONUS | Google Drive folder ID |
| `EMAIL_DEV_MODE` | No | `auto` (default): outbox when no mail creds; `true`/`false` to force |
| `FLASK_DEBUG` | No | Set `true` for development |
| `PORT` | No | Default 5000 |

---

## Pipeline Stages

### 1. Validation (`utils/validator.py`)
- Checks required fields: `name`, `email`, `company`
- Validates email format via regex
- Validates website URL format if provided
- Returns field-level errors; form shows inline messages

### 2. Company Enrichment (`utils/enrichment.py`)
Two-layer approach:

**Layer 1 — Web scraping:**
- Fetches homepage + `/about` page
- Extracts: title, meta description, OG tags, keywords, visible body text, social links
- Fetches company logo via Clearbit Logo API (free, no key)
- Respects timeouts and handles HTTP errors gracefully

**Layer 2 — Claude AI analysis:**
- Sends scraped data + form inputs to `claude-opus-4-5`
- Returns structured JSON: company summary, tech stack, challenges, automation opportunities, personalized hook, next steps
- Gracefully degrades if scraping fails — AI still generates useful content from form data alone

### 3. PDF Generation (`utils/pdf_generator.py`)
- Built with **ReportLab Platypus** (production-grade, no browser dependency)
- Multi-page professional layout with:
  - Full-bleed dark cover page with company logo
  - Executive summary + personalized hook paragraph
  - Company profile key-value table
  - Technology chips grid
  - Numbered opportunity cards with colour-coded impact
  - Recommended next steps with teal accent bars
  - Prepared-for section with submission metadata
- Filename: `SimplifIQ_{Company}_{timestamp}.pdf`

### 4. Email Delivery (`utils/email_sender.py`)
- **Primary**: SendGrid API (set `SENDGRID_API_KEY`)
- **Fallback**: SMTP (set `SMTP_*` vars; works with Gmail App Passwords)
- Sends branded HTML email with PDF attachment
- Subject personalised with company name

### 5. Sheets Logging — BONUS (`utils/sheets_logger.py`)
- Appends one row per lead: name, email, company, timestamp, pipeline status per stage
- Auto-creates header row on first run
- Requires Google service account with Sheets API enabled

### 6. Drive Archiving — BONUS (`utils/drive_uploader.py`)
- Uploads PDF to specified Drive folder
- Returns shareable `webViewLink` logged to Sheets
- Requires same Google service account with Drive API enabled

---

## Failure Handling & Resilience

| Failure | Behaviour |
|---|---|
| Website unreachable / scraping fails | AI enriches from form data only; `data_confidence: low` |
| AI enrichment fails | Sensible fallback content generated from form fields |
| Logo fetch fails | Logo section omitted gracefully |
| Email fails | Pipeline continues; stage marked `failed` in response |
| Sheets/Drive unavailable | Logged as `skipped`; core flow unaffected |
| Invalid form data | Field-level errors returned; nothing processed |

---

## Setting Up Google Integrations (BONUS)

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a project → Enable **Sheets API** and **Drive API**
3. Create a **Service Account** → download JSON key
4. Share your Google Sheet and Drive folder with the service account email
5. Set `GOOGLE_SERVICE_ACCOUNT_JSON` to the JSON key content (single line)
6. Install extra deps: `pip install google-auth google-auth-httplib2 google-api-python-client`

---

## Design Decisions & Tradeoffs

| Decision | Why |
|---|---|
| **ReportLab over WeasyPrint/Puppeteer** | No browser/Chrome dependency; runs anywhere; fast; no headless issues in containers |
| **Claude for enrichment** | Handles messy/sparse scraped data far better than rule-based extraction; fills gaps intelligently |
| **Two-layer enrichment** | Scraping gives real data; AI gives structure and inference — better together than either alone |
| **SendGrid primary / SMTP fallback** | SendGrid handles deliverability and SPF/DKIM; SMTP fallback keeps it accessible for dev/testing |
| **Pipeline continues on non-critical failures** | Delivering the report is the core value; bonus stages shouldn't block it |
| **No database** | Stateless for simplicity; Google Sheets is the persistence layer (sufficient for a prototype) |

---

## Project Structure

```
simplifiq/
├── app.py                   # Flask app & pipeline orchestration
├── requirements.txt
├── .env.example
├── templates/
│   └── index.html           # Lead intake form (full-screen, dark editorial UI)
├── reports/                 # Generated PDFs (auto-created)
└── utils/
    ├── validator.py         # Form validation
    ├── enrichment.py        # Web scraping + Claude AI analysis
    ├── pdf_generator.py     # ReportLab PDF builder
    ├── email_sender.py      # SendGrid / SMTP email
    ├── sheets_logger.py     # Google Sheets logging (BONUS)
    └── drive_uploader.py    # Google Drive upload (BONUS)
```

---

## Extending This System

- **Webhook support**: Add a `/api/webhook` endpoint to accept leads from Typeform, HubSpot, etc.
- **Queue-based processing**: Move pipeline to Celery + Redis for high volume (avoid request timeouts)
- **Report versioning**: Store enriched data in a DB; allow report regeneration
- **CRM sync**: Push enriched lead data to Salesforce/HubSpot via their APIs
- **A/B email testing**: Vary subject lines and hooks; track open rates via SendGrid events

---

*Built for SimplifIQ AI Software Developer Intern Assessment*
