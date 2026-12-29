# Udyog Mitra - working Python prototype

A modular Streamlit application for uploaded SME records: validated imports, forecast model comparison, cash warnings, editable scenarios, transaction screening, repayment arithmetic, business-data questions, local invoice extraction, PDF reports and account-scoped history.

The application starts empty. It contains no sample business results, fixed approval percentages, fabricated confidence scores, embedded passwords or API keys. Column names are mapped by the user. Model settings, currency label and business assumptions are editable. Configuration defaults and model algorithms are necessarily defined in code/configuration; they are not precomputed business answers.

## Quick start on Windows

Use Python 3.12 (the tested version). Extract the entire ZIP; keep `udyog/` beside `sme_ai_dashboard.py`. Open a terminal inside the extracted `udyog_mitra` folder:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run sme_ai_dashboard.py
```

Open the local URL shown by Streamlit, usually http://localhost:8501. Virtual-environment activation is not necessary with these commands.

On macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run sme_ai_dashboard.py
```

Direct dependencies are pinned to the tested environment. Install into a fresh environment. Internet is needed to download dependencies initially; the core analysis works locally afterward. No ChatGPT/Claude API key is required.

## Web front end + API layer (new)

The Streamlit app is unchanged. A FastAPI layer (`udyog/api.py`) now exposes the same Python backend (`Store`: accounts, workspaces, saved runs, reviews) over HTTP, and `frontend/` is a Next.js + TypeScript + Tailwind app with the animated sign-in page.

```bash
# 1. API (from the project root)
python -m pip install -r requirements-api.txt
python -m uvicorn udyog.api:app --port 8000        # docs: http://127.0.0.1:8000/api/docs

# 2. Web app (second terminal)
cd frontend
npm install
npm run dev                                        # http://localhost:3000
```

- The browser only talks to Next.js; `next.config.mjs` proxies `/api/*` to `BACKEND_URL` (default `http://127.0.0.1:8000`), so the session cookie is first-party and no CORS setup is needed.
- Sessions: a random token in an `HttpOnly`, `SameSite=Lax` cookie (`udyog_session`); only its SHA-256 hash is stored in SQLite (`sessions` table, 7-day expiry). Logout deletes it server-side. Set `UDYOG_COOKIE_SECURE=true` behind HTTPS.
- Existing accounts work unchanged (same username/password rules, PBKDF2 hashes and login lockout).
- All front-end calls live in `frontend/lib/api.ts`.

| Method & path | Purpose |
|---|---|
| `POST /api/auth/register`, `/login`, `/logout`; `GET /api/auth/me` | Authentication |
| `GET/POST /api/businesses` | List / create workspaces |
| `GET/POST /api/businesses/{id}/runs`, `GET .../runs/{run_id}` | Saved analyses |
| `GET/PUT /api/businesses/{id}/reviews` | Transaction review decisions |

Forecasting, cash, loan and transaction-screening endpoints are not exposed yet; add them in `udyog/api.py` by calling the existing modules (`forecasting.py`, `finance.py`, ...). Tests: `tests/test_api.py`.

## First use

1. Create an account and sign in. There are no default login credentials.
2. Create a business workspace in the sidebar.
3. On **Data**, upload CSV, XLSX or XLS records and choose a worksheet if needed.
4. Map date, revenue and expenses. Map cash received and cash paid when available.
5. Review duplicate-month, missing-month and invalid-row policies, then click **Validate and use financials**.
6. Open **Overview** and **Forecasts**. Adjust forecast settings in the sidebar.
7. For cash analysis, enter cash immediately before the first uploaded month and tick the confirmation checkbox.
8. Apply scenario/loan inputs using their form buttons. Save your run and generate its PDF in **Reports & history**.

Uploads are held in the active session until you save an analysis. Switching workspaces clears active data; restore a saved run to resume. Transaction review decisions are saved separately when you click their save button. A new browser session requires login. There is no password-recovery email service in this local prototype.

## Data meaning and formats

### Monthly financials

`templates/monthly_financials_template.csv` contains headers only. Your own names are supported through dropdown mapping.

| Field | Required | Meaning |
|---|---|---|
| date | Yes | A date with a year, representing a complete month; ISO `2026-09-01` is safest |
| revenue | Yes | Revenue earned during that month |
| expenses | Yes | Expenses recognised during that month |
| cash_received | For cash analysis | Actual money received during the month |
| cash_paid | For cash analysis | Actual money paid during the month |
| Additional categories | Optional | Additive expense-category values for change explanations |

- Enter amounts in one currency per workspace. Changing the currency label does not perform conversion.
- Supported examples: `125000`, `1,25,000.50`, `Rs. 125,000`, `₹1,25,000`, `(2500)`, `2500 DR` and `2500 CR`. Use a dot decimal separator.
- Revenue and expenses must use distinct mapped columns. Cash receipts/payments must both be mapped or both left unmapped.
- If the books are genuinely cash-basis, explicitly check the declaration that revenue/expenses equal money received/paid. Otherwise profit is never labelled cash.
- Dates are sorted and normalised to months. Numeric Excel serial dates should first be converted to real dates in the spreadsheet. Every date needs a year.
- Missing months and duplicate months block analysis by default. You may explicitly confirm zero activity or sum genuinely additive records. No interpolation is silently performed.
- Invalid rows block analysis unless you explicitly exclude them. Negative values require an explicit policy and then forecasts can also be negative.
- Use complete historical periods; an incomplete current month can distort a monthly forecast.
- At least two distinct months unlock a limited last-value baseline. Under default settings, model evaluation starts at 12 months; seasonal candidates need more history. Two years is a useful collection target, and 30+ months supports the default seasonal-model evaluation windows.

### Transactions

Required: amount. Optional: date, description, vendor, category and transaction ID. Signed debits/credits are retained. The whole uploaded batch is screened; it is not automatically restricted to the financial-history dates. Do not mix unrelated businesses or currencies.

No transaction upload means no transaction result. Nothing is simulated to fill the gap.

### Additional commitments and invoices

Cash commitments are **incremental to the baseline forecasts**. Enter only additional receipts/payments excluded from those forecasts to avoid double counting. Each commitment has a date, extra receipts, extra payments and a description. An invoice already included in the cash forecast should not be added again.

Out-of-horizon commitments are retained but visibly excluded from the displayed cash projection. The editable table requires new commitments to be within the current horizon.

## Features and methodology

### Forecasts

- Candidates: last-value baseline, fitted linear trend, damped additive ETS trend, seasonal naive and additive seasonal ETS.
- Eligible candidates use exactly the same expanding-window origins and target points.
- The winner has the lowest rolling-validation MAE. RMSE and horizon-specific errors are also shown.
- The final holdout months do not influence model selection or error-band calibration. Holdout MAE, RMSE and available observed coverage are reported separately.
- After evaluation, the selected model is refitted using all uploaded history for future forecasts.
- Candidate failures and insufficient history are shown, not replaced with claimed accuracy.
- Empirical error bands use the selected model's past absolute forecast errors by horizon. They are not guaranteed probabilistic confidence intervals. Missing calibration support leaves the band blank.
- Cash-balance bands use paired cumulative receipt-minus-payment errors, preserving their dependence. Scenario/loan projections do not receive invented confidence bands.

There is no fixed "AI business score", sector risk constant or model-confidence percentage. Evidence-based checks flag observed losses, profit deterioration, projected cash shortfalls and transactions requiring review. No unsupported peer benchmark claims are made.

### Cash and scenarios

Current cash = entered opening cash + historical receipts - historical payments.

Forecast closing cash adds projected receipts, subtracts projected payments, and applies explicitly entered commitments. The simulator changes receipts/payments by a user-selected percentage, adds recurring costs and delays forecast receipts by whole months. Receipts shifted beyond the horizon are reported, not treated as collected. These are scenario assumptions, not estimates of causal effects on sales.

### Transaction screening

Isolation Forest learns from the uploaded batch using amount magnitude, sign, vendor/category frequency and deviation, and available date features. Settings include minimum rows, review fraction, tree count and reproducibility seed. The default minimum is 30 records. Smaller batches run duplicate checks only.

The displayed unusualness percentile is a within-batch rank, not fraud probability. Review context includes source-comparison amounts; it is not a SHAP attribution. Repeated IDs or matching dated/contextual transactions are flagged for verification. User decisions persist per business and transaction identity.

Precision/recall apply only to reviewed labels. Reviewing only flagged transactions biases the result; include unflagged examples and independently reviewed labels for an academic evaluation.

### Loan calculations

Enter principal, annual interest rate, tenure, existing repayments and the upfront use of proceeds. The system calculates fixed-rate reducing-balance EMI, interest and amortization. A zero interest rate is supported.

New proceeds, upfront spending and the first installment occur in the first forecast month. New installments stop at the entered tenure. Existing installments are deducted separately only if you say they are absent from cash-paid history/forecasts. The projected comparison is scenario versus scenario plus loan. It does not predict bank approval or evaluate lender eligibility. Cash headroom only covers the displayed forecast horizon; the repayment table covers the full tenure. Fees, insurance and variable-rate resets are not included.

### Business-data questions

The offline assistant recognises a defined set of questions and calculates answers from the current data. Examples:

- What is my total revenue?
- Why did profit change?
- What were expenses in 2026-06?
- Which was my best month?
- What is the next month revenue forecast?
- When does cash fall below my buffer?
- Which transactions are flagged?
- What is the EMI?

Its change explanation is arithmetic, not a claim about business causation. Unsupported questions return a capability explanation. Answers from a previous analysis are hidden when inputs change.

For broader natural-language explanations, install and run Ollama separately, download a model suitable for your computer, copy `.env.example` to `.env`, and set `OLLAMA_MODEL` to that installed model's exact name. Select **Local Ollama model** and click Ask. Only a loopback Ollama host is permitted by this prototype. The current analysis is sent to that local process. No model is silently downloaded or selected. Generated explanations can be wrong; their evidence is visible in the app. The app never executes generated code or SQL.

Official API reference: https://docs.ollama.com/api/chat

### Invoice extraction (optional)

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
```

Text PDFs can be extracted directly. Images/scanned PDFs additionally require the **Tesseract OCR application**, installed separately and on PATH. On Windows, set `TESSERACT_CMD` in `.env` if necessary. On Ubuntu/Debian, install `tesseract-ocr`. Install Hindi/Marathi language packs separately if needed, then enter the appropriate language code. OCR is local.

The app extracts text and proposes invoice number, due date and total only when matching evidence is found. Unknown fields stay blank. Review and correct the editable fields against the original, confirm them, and export the result. To add a cash commitment, also confirm the amount is additional to the forecast. OCR values are never automatically posted into historical financials.

### Reports and history

- PDF includes current KPIs, assumptions, candidate comparisons, forecast/error tables, vector charts, cash comparisons and actions.
- ReportLab draws the charts directly; Kaleido/Chrome are not required.
- A fingerprint covers current inputs, settings, source metadata and runtime versions. The download is invalidated when they change.
- Full JSON exports include validated inputs, results, settings, file hashes, runtime versions and transaction review decisions.
- Saved runs retain original results for comparison. Restoring loads the inputs/settings and recomputes with the installed software version. Current review decisions remain the business's current decisions.

## Project structure

| File | Purpose |
|---|---|
| `sme_ai_dashboard.py` | Streamlit entrypoint |
| `udyog/app.py` | Interface and workflow |
| `udyog/data.py` | Parsing, mapping, validation, hashes and safe CSV export |
| `udyog/forecasting.py` | Forecast candidates, rolling evaluation, holdout and bands |
| `udyog/finance.py` | Cash, scenarios, EMI and evidence-based checks |
| `udyog/anomalies.py` | Isolation Forest and review metrics |
| `udyog/storage.py` | Accounts, owner-scoped SQLite data and review persistence |
| `udyog/assistant.py` | Offline questions and optional Ollama connection |
| `udyog/ocr.py` | Optional local document extraction |
| `udyog/reporting.py` | PDF creation without browser dependencies |
| `config.toml` | Defaults, upload limits, model and security settings |
| `tests/` | Synthetic fixtures and regression/UI checks |

## Testing and academic evaluation

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

Tests cover currency parsing, mapping conflicts, missing/duplicate periods, chronology, holdout isolation, low-data behavior, paired cash errors, scenario conservation, EMI, loan double counting, transaction screening, account isolation, review persistence, assistant answers and Streamlit navigation/state/report behaviour. Synthetic fixtures exist only in tests; they do not establish real-world model accuracy.

For your project report, record the data source and consent/anonymisation process, model comparisons, holdout errors, sample counts, limitations, transaction-label quality and feedback from business owners. Report actual measured results from real records separately from synthetic robustness checks. There is no claimed accuracy score bundled with this project.

## Storage and deployment

Default data location: `data/udyog.sqlite3` under the project. Override using `UDYOG_DB_PATH` in `.env`. Passwords use salted PBKDF2 hashes, login attempts are rate-limited per username, and every saved workspace action checks ownership. SQLite stores business records without application-level encryption. Keep the database in a private location and back it up; never include it or `.env` in a public repository. There are no default credentials.

The prototype is designed for a local demo or small controlled pilot. For public deployment, use TLS, managed identity/account recovery and server backups, and review access/retention controls. Do not treat local signup as a complete production identity system.

Optional Docker packaging is provided:

```bash
docker build -t udyog-mitra .
docker run --rm -p 127.0.0.1:8501:8501 -v udyog-data:/app/data udyog-mitra
```

Docker includes English Tesseract. Docker packaging is supplied for convenience; see TEST_RESULTS.md for what was actually verified. The optional loopback Ollama connection expects Ollama in the same runtime/network namespace; the native Python setup is the easiest way to use a desktop Ollama instance.

## Troubleshooting

- **No cash chart:** map both cash columns or make the explicit cash-basis declaration, then confirm the opening balance.
- **Only last-value forecast:** supply more months or adjust the evaluation windows. The app does not claim a validated forecast from two rows.
- **Blank error bands:** that horizon has too few historical forecast errors for your minimum-sample setting.
- **Invalid amount:** remove percentages/text and use a dot decimal separator. Blank required values are not automatically zero.
- **PDF is stale:** generate it again after changing data or assumptions.
- **No OCR:** install optional packages and the native Tesseract application. Text PDFs still need the optional Python PDF packages.
- **Ollama unavailable:** start Ollama, install a model, and set the exact model name in `.env`; restart Streamlit after changing environment settings.
- **Restart loses the active upload:** restore a saved analysis. Unsaved sessions are intentionally not written to the database.
