# Pragati AI — Lightweight Sync Backend (Render + Supabase Postgres)

Receives anonymized offline usage batches (`attempt`, `turn`, `rating`) from `pragya/sync.py` whenever a pilot laptop comes online. No EC2 or SSH needed.

## Setup Steps (5 minutes)

### 1. Create the Database on Supabase (Free)
1. Go to [supabase.com](https://supabase.com) → **New Project**.
2. Go to **Project Settings → Database → Connection string (URI)** (use **Session pooler** URI for IPv4 compatibility on Render) and copy `DATABASE_URL`.
   - *(Optional)* You can also paste `schema.sql` into **Supabase SQL Editor** and click **Run** — or let `main.py` create the tables automatically on startup.

### 2. Deploy the API on Render
1. Push this repo (`sync-backend/` included) to GitHub.
2. Go to [render.com](https://render.com) → **New + → Web Service** → connect `Pragati-AI`.
3. Set:
   - **Root Directory:** `sync-backend`
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Under **Environment Variables**, add:
   - `DATABASE_URL` = your Supabase Postgres URI
   - `SYNC_TOKEN` = a secret random token (e.g. `pragati-pilot-secret-2026`)
5. Click **Deploy Web Service** and copy your Render URL (e.g. `https://pragati-sync.onrender.com`).

### 3. Connect Pilot Laptops (`pragya.config.json`)
Add your deployed URL and token to `pragya.config.json` on the laptops:
```json
{
  "sync_url": "https://pragati-sync.onrender.com/sync",
  "sync_token": "pragati-pilot-secret-2026"
}
```

### 4. View Usage Data
- **Supabase Dashboard:** Open **Table Editor** (`laptops`, `sync_events`) or run `SELECT * FROM pilot_summary;` in **SQL Editor**.
- **API Check:** `GET https://pragati-sync.onrender.com/stats` with header `Authorization: Bearer <SYNC_TOKEN>`.
