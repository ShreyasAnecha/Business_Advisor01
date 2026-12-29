# Udyog Mitra

A business advisor for small businesses in India. Upload everyday records and get forecasts, cash warnings, customer insights, tax reminders and plain advice based on your own figures.

## What it does

| Section | What you get |
|---|---|
| Financial analysis | Profit, forecasts, cash projection, health score, loan readiness, what-if scenarios, PDF report |
| AI advisor | Chat and recommendations from Google Gemini, with an offline assistant when no key is set |
| Customers & payments | Profit by customer and product, overdue invoices, late-payment prediction with a tested accuracy |
| Transactions | Possible double payments and unusual bank entries, with saved decisions |
| Invoices | Number, due date and total read from a PDF or photo |
| Government schemes | Central schemes that may fit, matched by fixed rules to your sales, surplus, collections and a few answers, with reasons and official links |
| Reminders | GST, TDS and advance tax dates, with a calendar download |

It reads monthly tables, bank statements, and Tally-style sales and purchase registers (CSV or Excel). Main headings are available in English, Hindi and Marathi.

## How it works

```
Browser
  |
Next.js website (frontend/)          pages, charts, uploads
  |  /api/* is passed on privately
FastAPI server (udyog/api.py, udyog/api_tools.py)
  |-- imports.py, data.py            read files, find headers, check and clean rows
  |-- forecasting.py                 compare 5 models on past months, keep the most accurate
  |-- finance.py, advice.py          cash, EMI, health score, loan checks, tax dates
  |-- schemes.py                     government scheme rules, limits and the date they were checked
  |-- customers.py                   profitability and late-payment model
  |-- anomalies.py                   unusual and duplicate transactions
  |-- ai.py                          Gemini, or the offline assistant
  |-- reporting.py, ocr.py           PDF report, invoice reading
  |
SQLite or Postgres (udyog/storage.py) accounts, workspaces, saved analyses, review decisions
```

Python does all the arithmetic. Gemini only explains figures that were already calculated. Uploads are not stored unless you save an analysis.

## Put it online with Render

1. Sign in to [Render](https://dashboard.render.com) with GitHub.
2. Choose **New > Blueprint** and pick this repository. Render reads `render.yaml`.
3. Paste your Gemini key when asked for `GEMINI_API_KEY`. Never put the key in GitHub. The app also works without it.
4. To let people reset a forgotten password, also fill in `BREVO_API_KEY` and `MAIL_FROM` (see below). You can leave them empty and add them later.
5. Choose **Apply** and wait for the build. Your link appears at the top of the service page.

On Render's free plan the app sleeps after 15 minutes without visitors and takes about a minute to wake. Without a permanent database (see below), accounts and saved analyses are deleted when it sleeps, restarts or is redeployed.

### Password reset emails

People sign in with an email address and can reset a forgotten password with a 6-digit code sent to it. Render's free plan blocks normal email ports, so the app sends mail through [Brevo](https://www.brevo.com), whose free plan allows 300 emails a day.

1. Create a free Brevo account.
2. Open **Settings > Senders, Domains, IPs > Senders**, add your own email address and enter the code Brevo sends to it.
3. Open **Settings > SMTP & API > API Keys & MCP** and generate a key.
4. Open **Settings > Security > Authorized IPs** and deactivate blocking for API keys. Render's address can change, and a blocked address stops the emails.
5. In Render, open the service, then **Environment**. Add `BREVO_API_KEY` with the key and `MAIL_FROM` with the sender address. Never put the key in GitHub.

### Permanent accounts

Set `DATABASE_URL` to keep accounts and saved analyses in a Postgres database. [Neon](https://neon.com) has a free plan with 1 GB per project. It sleeps when unused but keeps the data.

1. Create a free Neon account and a project. Choose the AWS Singapore region if it is offered, because the Render service runs in Singapore.
2. In the project, choose **Connect**, leave **Connection pooling** on, and copy the connection string.
3. In Render, open the udyog-mitra service, then its own **Environment** page. Add `DATABASE_URL` with that string and save. The string contains a password, so never put it in GitHub or a chat.
4. When the deploy finishes, `/api/health` on your site shows `"accounts": "permanent"`. The app creates its tables itself.

Accounts made before this step are not copied across. If the address is wrong, the new deploy fails and its log says so. The free plan is fine for a project demo. Before taking on real customers, set up backups.

## Marketing website

`website/` is a static site that introduces the project and links to the app's login page. It has no build step: open `website/index.html` in a browser to see it. `.github/workflows/website.yml` publishes it with GitHub Pages whenever it changes on `main`. This needs one setting first: **Settings > Pages > Source > GitHub Actions**. The app's address appears in the links of `website/index.html`; replace it there if the app moves.

## Run it on your computer

Needs Python 3.12 and Node.js 22.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.venv\Scripts\python.exe -m uvicorn udyog.api:app --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. To use Gemini, copy `.env.example` to `.env` and set `GEMINI_API_KEY`. Photo invoices also need the Tesseract application.

## Sample data

`sample_data/` holds five invented businesses with 36 months of records each. The invoices, bank statement and monthly table of each business agree with one another. No real company or person is described.

| Business | Story |
|---|---|
| Sharma Kirana Store | Healthy grocery shop with a festival peak |
| Deccan Auto Components | Profitable, but big buyers pay late and cash runs short |
| Meera Boutique | Strong wedding season, losses in summer |
| Annapurna Foods | Flat sales and rising costs, so margins disappear |
| TechFix IT Services | Fast growth, considering a loan |

`sample_data/everyday_files/` has Tally-style registers for showing the import. Recreate everything with `python scripts/generate_samples.py`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python scripts/smoke.py http://localhost:3000   # opens every section of a running site
```

## Limits to state in a report

- Results on sample data show that the software works, not how accurate it is for real businesses.
- The health score and loan checks are rules with visible thresholds, not a credit rating or a bank decision.
- Scheme suggestions are not approval. Limits and closing dates change: review the rules and `CHECKED_ON` in `udyog/schemes.py` regularly.
- A flagged transaction means "check this", not fraud.
- Tax dates are the standard ones. Confirm them on the GST and income tax portals.

The earlier Streamlit version still runs with `streamlit run sme_ai_dashboard.py`. Its guide and the forecasting method in detail are in [docs/STREAMLIT_AND_METHODS.md](docs/STREAMLIT_AND_METHODS.md).
