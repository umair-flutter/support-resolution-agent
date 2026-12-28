# Support resolution agent

An agent that solves simple customer requests (refund, cancel, address, status) and sends the rest to a person.

**Live demo:** https://support-resolution-agent-ten.vercel.app (log in with password `demo`; data resets from time to time)

![Screen of the program](docs/screen.jpg)

> The customer is fictional and all data is synthetic. This is a portfolio project, not a finished product.

## Results

| Measure | Result |
| --- | --- |
| Correct on new phrases, 52 tickets | 61.5% |
| Same tickets, simple keyword rules | 11.5% |
| Wrong actions | 0.0% |
| Sent to a person | 53.8% |
| Attacks tried / that moved money | 32 / 0 |

The new-phrase score is modest because the built-in rules know a limited set of words. When they do not understand, a person gets the ticket. The attack detector flags 20 of 32 attacks; the other 12 are stopped by policy code. Connect a language model to improve understanding, then run the evaluation again.

Full numbers and every failure: [eval/report.md](eval/report.md).

## Start on Windows

1. Install Python 3.11 or newer from python.org. Tick **Add python.exe to PATH**.
2. Double-click `run.bat`. The first start downloads packages and needs the internet.
3. The page opens at http://localhost:8101. If it is empty, wait a few seconds and refresh.

Change the person at the top right to see other rights. The demo password is `demo`.

| Task | Windows | Mac or Linux |
| --- | --- | --- |
| Start | `run.bat` | `sh run.sh` |
| Run 17 tests | `run.bat test` | `sh run.sh test` |
| Measure quality | `run.bat eval` | `sh run.sh eval` |
| Start in Docker | `docker compose up --build` | same |

To start again with fresh data, close the program and delete the `data` folder.

## Send replies as real email (optional)

By default replies are only saved in the database (`mails` table). To also send them as real email through Gmail:

1. Turn on 2-Step Verification in your Google Account, then create an **App Password** (Google Account > Security > App passwords).
2. Copy `.env.example` to `.env` and fill in `SMTP_USER` (your Gmail address) and `SMTP_PASSWORD` (the App Password).
3. Start the program again.

Demo customers use `example.com` addresses and are never mailed. Set `MAIL_ALLOW` to limit email to chosen addresses. If sending fails, the ticket goes to a person with the reason, and a failed send is retried safely without sending twice. The `.env` file is ignored by git and Docker builds.

## Connect a language model (optional)

The project works without one. To use a local model for free, install [Ollama](https://ollama.com), download a model, then set these values before you start the program:

```text
set LLM_BASE_URL=http://localhost:11434/v1
set LLM_MODEL=llama3.2
run.bat
```

Any service with an OpenAI-compatible address works. Add `LLM_API_KEY` when the service needs one. The model connection was tested with simulated answers, not with a real model. If the model fails or gives an unsafe result, the built-in rules answer.

## How it works

```mermaid
flowchart LR
  M[Customer message] --> U[Understand: rules or model]
  U --> L[Look up order]
  L --> P{Policy code}
  P -->|small and allowed| A[Act with a key]
  P -->|large| H[Team lead approves]
  P -->|not allowed| N[Explain why]
  U -->|attack or unclear| S[Support person]
  H --> A
  A --> R[Reply and audit record]
```

| File | What it does |
| --- | --- |
| `app/understand.py` | message to request, attack detection |
| `app/policy.py` | refund rules and limits |
| `app/agent.py` | the steps, approvals and audit |
| `app/services.py` | simulated shop systems with failures |

`app/kit.py` is a small base for the database, login, logs and metrics. Every project has its own copy.

## Documents

- [Discovery](docs/discovery.md): customer, problem, questions
- [Architecture](docs/architecture.md): decisions and limits
- [Runbook](docs/runbook.md): operation, problems, security
- [Case study and demo](docs/case-study.md): one page for a manager, and a 3-minute script
