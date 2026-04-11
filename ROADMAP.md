# Legalize Project Roadmap

*Last updated: 2026-04-11*

## Vision

Open-source, Git-tracked pipeline that converts legislation, case law, regulations, and policy signals into structured, diffable data — free for compliance teams, researchers, journalists, quant traders, and advocacy organizations.

---

## Architecture
┌─────────────────────────────────────────────────────────────┐
│                    SIGNAL / ANALYSIS LAYER                   │
│  Sector tagging · Pass probability · Regulatory diff · NLP  │
└──────────────────────────┬──────────────────────────────────┘
│
┌──────────────────────────┴──────────────────────────────────┐
│                      TRACKING LAYER                          │
│  Bill status changes · Comment periods · Committee actions   │
│  Effective date alerts · Amendment detection                 │
└──────────────────────────┬──────────────────────────────────┘
│
┌──────────────────────────┴──────────────────────────────────┐
│                    DATA COLLECTION LAYER                      │
│  Congress.gov · Federal Register · SEC EDGAR · FRED          │
│  USPTO · USITC · OpenSecrets                                 │
└──────────────────────────┬──────────────────────────────────┘
│
┌──────────────────────────┴──────────────────────────────────┐
│                    LAW TEXT LAYER (DONE)                      │
│  US Code · CA Federal · BC · SCOTUS · Circuit Courts         │
└─────────────────────────────────────────────────────────────┘

---

## Phase 0: Foundation (DONE)

Legislation-as-code: raw legal text in Git-tracked Markdown.

| Component | Status | Notes |
|-----------|--------|-------|
| US Code (USLM XML) | ✅ | All titles, daily sync via Actions |
| Canada Federal (Justice Canada XML) | ✅ | EN acts + regulations |
| Canada BC (CiviX XML) | ✅ | 884 laws |
| US Case Law — SCOTUS + Circuits | ✅ | CourtListener v4, weekly sync |
| Canada Case Law (CanLII) | 🔜 | API key pending |
| GitHub Actions | ✅ | Daily legislation + weekly precedent |

---

## Phase 1: Legislative Pipeline Tracking (IN PROGRESS)

### 1A — Congress.gov Bill Tracker ✅
- Fetch recent bills (all types: HR, S, HJRES, etc.)
- Bill action history + committee passage detection
- Save to Markdown per bill
- TODO: Daily sync via Actions, incremental fetch

### 1B — Federal Register Regulation Tracker ✅
- Proposed rules, final rules, executive orders
- Significant regulation filter (>$100M impact)
- TODO: Daily sync via Actions, comment period countdown

---

## Phase 2: Signal Layer

### 2A — Sector Tagging
Auto-classify bills/regulations by affected industry sector.
- Agency → sector mapping (EPA→Energy, FDA→Healthcare, SEC→Finance)
- CFR title → sector mapping
- NLP keyword classification for bill titles/abstracts

### 2B — Bill Pass Probability
Score likelihood of becoming law based on:
- Bipartisan cosponsors, committee passage speed
- Similar bill historical pass rates
- Sponsor seniority / committee chair status

### 2C — Regulatory Diff Tracking
- Match proposed ↔ final rules via docket ID
- Git diff between proposal and final text
- Strengthened vs. weakened classification

### 2D — Comment Period Timer
- Track open comment periods with days remaining
- Alert when deadlines approach (7/14/30 days)
- Flag significant rules

---

## Phase 3: Additional Data Sources

| Source | API | Use Case |
|--------|-----|----------|
| SEC EDGAR | XBRL + full-text | 10-K, 8-K, insider trading, enforcement |
| FRED | St. Louis Fed API | Fed funds rate, CPI, GDP, unemployment |
| USPTO | PatentsView API | Patent filings, tech trend signals |
| USITC | HTS API | Tariff schedules, trade investigations |
| OpenSecrets | OpenSecrets API | Lobbying spend, PAC contributions |

---

## Phase 4: Target Use Cases

**Quant / Finance** — Regulation → sector signals, bill pass scores, comment period windows, EDGAR + FRED integration

**Compliance** — New regulation alerts by industry, comment deadlines, regulatory diff, multi-jurisdiction comparison

**Journalism / Research** — Bill sponsor ↔ lobbying crosswalk, regulatory language analysis, open dataset

**Advocacy / Nonprofits** — Bill tracking by policy area, committee advancement alerts, comment period reminders

---

## Technical Priorities

### Now
1. ~~Fix Federal XML tag handling~~ ✅
2. ~~Build Congress.gov + Federal Register fetchers~~ ✅
3. Re-run Federal Canada fetch with tag fixes
4. Update Actions for bill/regulation sync
5. Create `bills-us` and `regulations-us` data repos

### Next (2 weeks)
6. Incremental fetch with date filtering
7. Basic sector tagging (agency/CFR → sector)
8. Comment period countdown
9. SEC EDGAR basic fetcher
10. CanLII integration

### Later (1-2 months)
11. Bill pass probability scoring v1
12. Proposed ↔ final rule diff
13. FRED data integration
14. US state fetchers (CA, NY, TX first)
15. USPTO patent trends

### Future (3-6 months)
16. NLP sector classification
17. Lobbying ↔ bill crosswalk
18. Web dashboard
19. Public API
