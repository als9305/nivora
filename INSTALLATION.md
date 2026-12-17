# DeepGuard Installation & Setup Guide

This guide describes how to install and configure the **DeepQShield** deepfake detection subsystem.

---

## Prerequisites

- Python 3.12
- PyTorch & Torchvision
- Node.js 18+ (for frontend dashboard)

---

## 1. Backend Installation

```bash
# Install required Python packages
python3.12 -m pip install -r backend/requirements.txt
python3.12 -m pip install scikit-learn matplotlib pandas timm albumentations
```

---

## 2. Frontend Installation

```bash
cd frontend
npm install
```

---

## 3. Environment Configuration

Copy the example to the repository root for Docker Compose interpolation:

```bash
cp backend/.env.example .env
```

For direct backend runs, copy it to `backend/.env` instead:

```bash
cp backend/.env.example backend/.env
```

Configure the Google OAuth and SMTP values in `.env` as needed. For local
Docker Compose development, explicitly select development mode and generate
independent keys (Compose does not provide hard-coded secret defaults):

```bash
export ENV=development
export JWT_SECRET="$(openssl rand -hex 32)"
export BIOMETRIC_ENCRYPTION_KEY="$(openssl rand -hex 32)"
export MONGO_INITDB_ROOT_PASSWORD="$(openssl rand -hex 32)"
export MONGO_APP_PASSWORD="$(openssl rand -hex 32)"
docker compose up --build
```

For production Docker Compose, provide production mode and independent secrets
through the host environment or project `.env`:

```bash
export ENV=production
export JWT_SECRET="$(openssl rand -hex 32)"
export BIOMETRIC_ENCRYPTION_KEY="$(openssl rand -hex 32)"
export MONGO_INITDB_ROOT_PASSWORD="$(openssl rand -hex 32)"
export MONGO_APP_PASSWORD="$(openssl rand -hex 32)"
docker compose up --build
```

Compose forwards `GOOGLE_CLIENT_ID`, the SMTP settings, and
`AUTH_PUBLIC_BASE_URL` to the backend. For a direct backend deployment, set
the same values in `backend/.env`.
Production startup rejects missing, default, or weak keys. Do not copy the
development defaults into a production deployment. Rotating the biometric key
requires re-encrypting existing templates.

Docker Compose keeps MongoDB on the private Compose network, requires database
authentication, and pins the MongoDB image by digest. The root account is only
used by MongoDB initialization; the backend uses a separate `readWrite` account
restricted to `deepguard_db`. Both passwords must be URI-safe; the hexadecimal
commands above generate them. MongoDB creates these accounts when initializing
a fresh `mongo_data` volume. Existing volumes must be migrated to authenticated
root and application accounts before deploying this configuration; do not
delete the volume to bypass migration.

## Phase 2 integration dependencies

- **Fraud alerts:** Alert access requires a trusted `tenant_id` claim on the
  active access token. Current accounts and token issuance do not provide a
  trusted tenant binding; the listing and resolution endpoints therefore fail
  closed with `FRAUD_TENANT_SCOPE_UNAVAILABLE` until tenant membership is
  provisioned. Do not infer tenant ownership from the user-supplied
  `organization` field or add a global admin role as a workaround.
- **Face liveness:** No compatible trained face-liveness checkpoint is
  currently available. Liveness-required authentication remains unavailable
  until the existing trained artifact is supplied at
  `checkpoints/liveness_best.pth`. The service must remain fail-closed; do not
  generate or retrain a checkpoint as a deployment workaround.
- **Frontend token lifecycle (separate task):** The frontend must retain the
  appropriate pre-auth/access token, send it as a bearer token to protected
  APIs, and call backend logout before clearing local session state. No
  frontend files were changed in this audit.
