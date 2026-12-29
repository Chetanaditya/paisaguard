# PaisaGuard

**Think before you spend.**

A multilingual, AI-powered financial intelligence agent that helps Indian consumers compare offers, detect unnecessary charges and eliminate recurring financial waste.

Built for the **Sarvam AI Year-End Hackathon 2026 — Save More Money** track.

[Live Application](https://paisaguard-pa1h.onrender.com) | [GitHub Repository](https://github.com/Chetanaditya/paisaguard)

## The Problem

Making informed financial decisions shouldn't require financial expertise.

Indian consumers frequently encounter:

- EMI offers with hidden fees and additional charges.
- Bills that differ from the originally agreed pricing.
- Recurring subscriptions that quietly drain their monthly budgets.
- Complex financial documents and language barriers.

PaisaGuard helps consumers understand these expenses before making financial decisions.

## The Solution

PaisaGuard transforms financial documents into actionable, evidence-grounded insights through three dedicated intelligence services.

### 1. Offer Intelligence

Compare the real cost of competing purchase and financing offers.

- Compare quotations and EMI offers.
- Identify processing fees and additional charges.
- Calculate total payable amounts.
- Identify potential savings.
- Explore savings through recalculation.
- Generate grounded negotiation assistance.

### 2. Bill Intelligence

Understand whether an invoice matches the charges you originally agreed to.

- Compare agreements or plan confirmations against invoices.
- Identify billing discrepancies.
- Highlight potentially unnecessary charges.
- Review supporting evidence.

### 3. Subscription Intelligence

Understand recurring expenses and identify opportunities to reduce financial waste.

- Analyze recurring payments from financial documents.
- Identify potential savings opportunities.
- Explore savings scenarios.
- Receive cancellation assistance.

## Powered by Sarvam AI

Sarvam AI is integrated into PaisaGuard's financial document intelligence workflow.

| Capability | Application |
| --- | --- |
| Sarvam Document AI | Financial document parsing and extraction |
| Sarvam LLM — sarvam-105b | Structured financial information extraction |
| Translation | Multilingual financial explanations |
| Text-to-Speech | Audio-based financial explanations |

AI handles document understanding and language accessibility, while deterministic backend logic handles financial calculations.

This separation reduces reliance on AI-generated arithmetic and helps keep financial insights grounded in extracted information.

## How It Works

1. Choose a financial intelligence service.
2. Upload the relevant financial documents.
3. Sarvam AI processes and extracts financial information.
4. The backend calculates and evaluates financial data.
5. Review the results, supporting evidence and potential savings.
6. Explore available recommendations and savings scenarios.

Supported document formats: PDF, PNG, JPG and WEBP.

## Try PaisaGuard

**Live demo:** https://paisaguard-pa1h.onrender.com

For demonstration purposes, use synthetic or anonymized financial documents rather than documents containing sensitive personal or banking information.

The application includes public-demo usage limits to protect API resources. Analysis availability may depend on the remaining server allowance.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS |
| Animations | Framer Motion |
| Icons | Lucide React |
| Backend | Python, FastAPI |
| Data validation | Pydantic |
| Financial calculations | Python Decimal |
| AI integration | Sarvam AI SDK |
| Containerization | Docker |
| Deployment | Render |
| Backend testing | Pytest |

## Design Principles

- **Evidence-grounded insights:** Financial findings are based on extracted document information.
- **Deterministic calculations:** Financial arithmetic is handled by backend logic.
- **Multilingual accessibility:** Financial explanations are designed to be more accessible to Indian consumers.
- **Mobile-first accessibility:** Responsive navigation and layouts support mobile and desktop usage.
- **Responsible API usage:** Server-side limits protect paid AI operations.
- **Consumer control:** PaisaGuard provides insights and assistance rather than automatically executing financial transactions.

## Public-demo protection settings

All limits are process-local, reset on every process restart, and count operations — they are **not exact monetary caps**. Cached or idempotent responses spend no new allowance; failed paid attempts stay counted; paid calls are never automatically retried.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `PAID_BUDGET_TOTAL_CALLS` | `100` | Lifetime paid operations per process across Document AI submission, LLM extraction, translation and TTS. `0` disables paid calls. |
| `PAID_BUDGET_WINDOW_CALLS` | `30` | Paid operations allowed per rolling budget window. `0` disables paid calls. |
| `PAID_BUDGET_WINDOW_SECONDS` | `60` | Rolling budget window length in seconds. |
| `PAID_MAX_CONCURRENCY` | `2` | Maximum simultaneous paid upstream operations across all clients. |
| `RATE_LIMIT_MAX_REQUESTS` | `60` | Per-client requests allowed per window on paid-capable routes (`analyze` and `explanation`). |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Per-client rate-limit window in seconds. |
| `TRUSTED_PROXY_CIDRS` | `127.0.0.1/32,::1/128` | Direct peers allowed to supply `X-Forwarded-For`. Empty trusts no forwarded headers. Arbitrary forwarded headers are ignored from untrusted peers. |
| `MAX_REQUEST_BYTES` | `33554432` (32 MiB) | Request-body cap enforced before multipart parsing, including chunked bodies without `Content-Length`. Allows valid 30 MiB three-statement uploads. |

Health checks, recalculation, simulation, recommendations, cancellation assistance and navigation are not rate-limited or charged against paid budgets.

Limit responses use the standard sanitized error envelope with `429` (`paid_budget_exhausted`, `paid_concurrency_limit`, `rate_limit_exceeded`) or `413` (`request_too_large`).

Production deployments may override the defaults through environment variables.

## Deployment and Verification

PaisaGuard is deployed on Render using Docker, with the React frontend and FastAPI backend served through a single origin.

Completed verification includes:

- Successful production deployment.
- Production backend health verification.
- Desktop and mobile navigation checks.
- Local configuration, production-serving and public-demo protection tests: 18 passed.

Health endpoint:

https://paisaguard-pa1h.onrender.com/api/health

## Limitations

- Document extraction accuracy depends on document quality and available information.
- Missing or ambiguous financial information may require user verification.
- Public-demo analysis availability is subject to API usage limits.
- Process-local usage limits reset when the server restarts.
- PaisaGuard provides informational financial assistance and does not replace professional financial advice.

## Hackathon

- **Event:** Sarvam AI Year-End Hackathon 2026
- **Track:** Save More Money
- **Project:** PaisaGuard
- **Developer:** Chetanaditya Neelam

## Vision

Financial intelligence should not be limited to people who understand complex financial terminology.

PaisaGuard aims to make everyday financial decisions more transparent, accessible and informed.

**Understand what you pay. Know where you can save.**

Built with Sarvam AI.
