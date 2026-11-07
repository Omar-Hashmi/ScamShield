# ScamShield AI — Login & Signup module

```
scamshield/
├── backend/    Node.js + Express + MongoDB (Mongoose) + JWT
└── frontend/   React (Vite) + React Router, plain CSS
```

## Run

Requirements: Node 18+, MongoDB running locally (or an Atlas URI).

**Backend**
```bash
cd backend
npm install
cp .env.example .env      # then set JWT_SECRET to a long random string
npm run dev               # http://localhost:5000
```

**Frontend** (second terminal)
```bash
cd frontend
npm install
npm run dev               # http://localhost:5173  (proxies /api -> :5000)
```

## API

| Method | Route | Body | Notes |
|---|---|---|---|
| POST | /api/auth/register | name, email, password | returns `{ token, user }` |
| POST | /api/auth/login | email, password, remember | `remember` => 30d token |
| GET | /api/auth/me | — | `Authorization: Bearer <token>` |

## Test checklist
1. Open /signup, submit empty form -> inline validation errors.
2. Register with a valid account -> redirected to /dashboard.
3. Sign out, open /login with a wrong password -> "Invalid email or password."
4. Sign in correctly; tick "Remember me" and refresh -> still signed in.
5. Register the same email again -> "already registered".
6. Visit /dashboard while signed out -> redirected to /login.

## Notes
- Passwords are hashed with bcrypt (12 rounds); never logged or returned.
- Auth routes are rate limited (50 requests / 15 min / IP).
- "Forgot password?" is a placeholder; password reset is not in this release.
- The dashboard links to the scam checker, history, and multilingual text tools.
- Role field (`user` / `admin`) is included for the later admin dashboard.

## Multilingual text preprocessing

The Module 3 tools are available from **Text analysis** in the app header or directly at `/preprocess`. They normalize English, Urdu-script, Roman Urdu, and code-mixed text; identify language; extract links and contact details; and optionally mask sensitive values. Message scans also use the normalizer before the existing classifier runs.

The preprocessing API is part of the existing backend (`POST /api/preprocess` and `GET /api/preprocess/status`) and shares the existing FastAPI service on port 8000. No separate server or frontend app is needed. Install the Python dependencies from `ai-service/requirements.txt`, then start the AI service as usual:

```bash
cd ai-service
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

If `AI_INTERNAL_KEY` is configured, set the same value in `backend/.env` and the AI service environment. The text tools accept anonymous requests, like guest scans.

## Scam analysis coverage

Message analysis combines the bundled labeled English SMS model with multilingual preprocessing and explainable content signals. Direct payment requests and urgency signals cannot be canceled out by a low-risk SMS-model match, and requests for upfront employment fees are treated as high risk. The SMS training set is limited and its estimate is damped; it does not cover email, caller, or domain reputation. URLs are checked for structural signs such as disguised hosts, brand mismatches, and sign-in paths, but are not opened and no live reputation feed is configured. Phone assessments use the caller's behavior description; number-only scans return inconclusive. Screenshots need Pillow, `pytesseract`, and the Tesseract OCR engine installed on the machine running the AI service; otherwise they return inconclusive rather than safe. OCR currently uses English language data.

Run detector scenario tests from `ai-service/` with `python -m unittest discover -s tests`. Backend validation tests run with `node --test backend/test/validators.test.js` from the repository root.
