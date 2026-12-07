# Prototype verification

Verified in Python 3.12 on Linux on 8 October 2026.

| Check | Result |
|---|---|
| Automated regression and Streamlit application tests | 45 passed |
| Python compilation | Passed |
| Local Streamlit startup | Passed |
| Streamlit health endpoint | HTTP 200, `ok` |
| Local app HTML endpoint | HTTP 200 |
| Account creation, login and workspace switching | Passed through Streamlit AppTest |
| Cross-account access to saved runs and transaction reviews | Rejected as intended |
| Forecast model selection without holdout leakage | Passed |
| Cash balance, delay accounting, EMI and duplicate-debt handling | Passed |
| Scenario/loan settings across navigation and saved-input restoration | Passed |
| PDF generation and stale-report invalidation | Passed |
| Report text and charts | Rendered with Poppler and visually reviewed |
| Text-PDF invoice extraction | Passed |
| Image invoice OCR with native Tesseract | Passed on a clearly labelled synthetic fixture |
| Optional Ollama API request and loopback restriction | Passed with a mocked response |

The optional Ollama integration was not tested against a running language model. Docker packaging and installation on Windows were not executed in this environment. The Windows instructions use standard Python virtual-environment commands. Browser workflow checks used Streamlit AppTest rather than a manual browser session.

Tests use generated fixtures, temporary accounts and temporary databases only. No example business results or credentials are bundled into the application. These checks establish implementation behaviour, not real-world forecast accuracy, fraud-detection accuracy or loan eligibility.

Reproduce using `python -m pytest -q` after installing `requirements-dev.txt`. The image OCR test skips if Tesseract or its fixture font is unavailable. PDF rendering tools are needed for a separate visual layout review, not for using the app's PDF export.
