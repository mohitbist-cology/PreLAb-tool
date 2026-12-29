# Free 24/7 Hosting Guide (No Credit Card Required) — PreLab Toolkit

PreLab Toolkit includes a production single-container **`Dockerfile`** and **`render.yaml`** blueprint that serve both the mobile-optimized React UI and FastAPI backend on one permanent HTTPS URL.

---

## Option 1: Render.com (Free Web Service + Custom Domain `thepreplab.in`)

1. **Create a GitHub repository:**
   - Go to https://github.com/new and create a new repo (e.g., `prelab-toolkit`).
   - Extract `prelab-toolkit-github.zip` (or use `git push`) and upload all files using **Add file → Upload files** in the browser (drag & drop works — make sure `Dockerfile`, `render.yaml`, `backend/`, and `frontend/` are at the top level).
2. **Deploy on Render.com:**
   - Sign in at https://dashboard.render.com/ with GitHub (free account, no card needed for Free Web Service).
   - Click **New + → Blueprint** (or **New + → Web Service** → connect your `prelab-toolkit` repo → select **Docker** runtime & **Free** plan).
   - Render builds the root `Dockerfile` automatically (~3–5 min) and gives you a **permanent free HTTPS URL** (`https://prelab-toolkit.onrender.com`)!
3. **Connect `thepreplab.in`:**
   - In Render → your service → **Settings → Custom Domains** → add `thepreplab.in` and `www.thepreplab.in`.
   - Render displays the exact `A` and `CNAME` records.
   - Update those records in your **Hostinger DNS panel** (`ns1.dns-parking.com` / `ns2.dns-parking.com`) replacing the old parking IP (`208.91.112.55`).
   - Render automatically issues a **free valid SSL certificate** (green HTTPS padlock, no privacy warning!).

> **Note:** Render's Free Web Service sleeps after 15 min of inactivity (~30s wake-up) and uses ephemeral disk for SQLite. For permanent multi-user storage across restarts, attach a free PostgreSQL DB (e.g., Neon.tech or Supabase) and set `DATABASE_URL` in Render's Environment Variables!

---

## Option 2: Hugging Face Spaces (Free Docker Space — 16 GB RAM!)

1. Go to https://huggingface.co/new-space
2. Name: `prelab-toolkit` → SDK: **Docker** → Hardware: **CPU basic (Free)**.
3. Upload the files from `prelab-toolkit-github.zip`, and add `app_port: 8080` to the YAML header of `README.md` inside the Space.
4. Your permanent HTTPS app URL will be live at `https://<your-username>-prelab-toolkit.hf.space`.
