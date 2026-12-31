# Environment configuration

Backend settings go in `01_Source_Code/Backend/.env`. Copy `.env.example`, which holds placeholders only. **Never commit `.env`.** The app starts without any external key.

## Set these

| Variable | Purpose | If empty |
|---|---|---|
| `DATABASE_URL` | Database address | SQLite file `pratisaad.db` |
| `AUTH_SECRET` | Signs sign-in sessions. Use a long random value | Set it for anything beyond a local trial |
| `CITIZEN_REF_SALT` | Makes the masked citizen reference | Change the placeholder |
| `IDENTITY_KEY` | Encrypts the identity behind confidential complaints | A key file in your user folder (local) |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH` | Administrator sign-in; only the hash is stored | Nobody can open the administrator console |
| `CORS_ORIGINS` | Website addresses allowed to call the backend | `http://localhost:3000` in the template |

Make a random value: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

## Needs external credentials

| Service | Variables | Without them |
|---|---|---|
| Google Gemini: language, embeddings, server transcription, photo recognition | `GOOGLE_API_KEY` (models: `LLM_MODEL`, `LLM_FALLBACK_MODEL`, `EMBEDDING_MODEL`) | Offline rules. Photo recognition is off, and the citizen is asked to describe the problem |
| Langfuse traces | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | No outside traces; the audit log still works |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Messages are stored and labelled SIMULATED |
| SMS and WhatsApp (Twilio) | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, `TWILIO_SMS_FROM` | Messages are SIMULATED; password reset by SMS is not available |
| Department webhooks | `WEBHOOK_URLS` or `WEBHOOK_URL`, `WEBHOOK_SECRET` | Deliveries are recorded as SIMULATED |

## Other settings

| Variable | Default | Meaning |
|---|---|---|
| `CONFIDENCE_THRESHOLD` | 0.80 | Below this, a person decides |
| `AUTO_SEED` | true | Loads the supplied CSV files into an empty database |
| `RATE_LIMITS_ENABLED` | true | Request limits |
| `TRUST_PROXY_HEADERS` | false | True only behind a trusted proxy |
| `REQUIRE_PHONE_VERIFICATION` | false | Switch on only when SMS works |
| `UPLOAD_DIR` | `uploads` | Folder for complaint photos |

## Website

| Variable | Default |
|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` |

Set it in `01_Source_Code/Frontend/.env.local`, or at the host. It is visible in the browser, so never put a secret in a `NEXT_PUBLIC_` variable.
