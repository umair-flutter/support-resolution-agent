# Architecture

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

## Decisions

| Decision | Reason |
| --- | --- |
| Limits are in `app/policy.py`, not in a prompt | A message can change what a model says. It cannot change this code. |
| Every write carries a key such as `T_1:refund` | The payment service saves the key, so a repeated call returns the first result. |
| Unknown order and somebody else's order give the same reply | Otherwise anybody could test which order numbers exist. |
| The audit table refuses UPDATE and DELETE | A database trigger enforces it, not a promise. |

## Technology

Python, FastAPI, SQLite and a plain HTML and JavaScript page.

- **SQLite, not PostgreSQL:** the project starts with one double-click. Writes use explicit transactions, so moving to PostgreSQL mainly changes `app/kit.py` and some SQL. SQLite allows one writer, so run one copy of the program.
- **No React:** there is no build step. A bigger product with several developers would justify React and TypeScript.
- **Demo login:** signed tokens with an expiry time. Use company single sign-on for real users.

## Limits

The new-phrase score is modest because the built-in rules know a limited set of words. When they do not understand, a person gets the ticket. The attack detector flags 20 of 32 attacks; the other 12 are stopped by policy code. Connect a language model to improve understanding, then run the evaluation again.
