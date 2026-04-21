# ChannelCaseTracker (CCT)

Lightweight case-lookup widget for agency producers.

- **Public search** — anyone with the URL can look up a case by **case name** or **group number**.
- **Mobile-first cards + desktop table** — works on phone, tablet, laptop.
- **Admin-only upload** — password-protected `/admin` page replaces all cases from the daily `.xlsx`.
- **Channel One branded** (#0ace0a / black / white).

## Stack
Flask + SQLite + Docker + Nginx + Jinja2 (same pattern as ChannelView).

## Run locally

```bash
cd cct
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export CCT_ADMIN_PASSWORD=letmein
python app.py
# open http://localhost:5000
```

## Deploy to the existing DO droplet (68.183.16.6)

1. **Add DNS**: A record `cct.mychannelview.com` → `68.183.16.6`.
2. **Push code to the server** (either `git clone` a repo, or `scp -r cct/ root@68.183.16.6:/root/`).
3. **Create `.env`** in `/root/cct`:
   ```
   CCT_ADMIN_PASSWORD=<pick a strong password>
   CCT_SECRET_KEY=<run `openssl rand -hex 32`>
   ```
4. **Build & run**:
   ```bash
   cd /root/cct
   docker compose up -d --build
   curl http://127.0.0.1:5080/health  # → {"ok": true}
   ```
5. **Nginx + HTTPS**:
   ```bash
   cp nginx-cct.conf /etc/nginx/sites-available/cct.mychannelview.com
   ln -sf /etc/nginx/sites-available/cct.mychannelview.com /etc/nginx/sites-enabled/
   nginx -t && systemctl reload nginx
   certbot --nginx -d cct.mychannelview.com
   ```
6. **Visit** `https://cct.mychannelview.com`, then `/admin`, sign in, upload the daily `Quillin Cases.xlsx`.

## Daily update flow
1. Admin opens `https://cct.mychannelview.com/admin` from phone or laptop.
2. Enters admin password.
3. Drops the new `.xlsx` onto the upload card → **Replace all cases**.
4. The search page shows the new **Last updated** timestamp and count.

## Expected spreadsheet format
14 columns, header row required. Columns in order:
`Producer | Case | Eligibles | Participants | Participation | Premium | Group Number | Premium Applied Date | Commission Paid Date | Need Contracted? | Date Quote Sent To CS | Day of Meeting | Status | Effective Date`

Rows missing a **Case** name are ignored (they're assumed to be blank/draft rows).

## Environment variables
| Var | Default | Purpose |
|-----|---------|---------|
| `CCT_ADMIN_PASSWORD` | `changeme-in-prod` | Password for `/admin` |
| `CCT_SECRET_KEY` | random | Flask session signing |
| `CCT_DB_PATH` | `./cct.db` | SQLite path |
| `CCT_UPLOAD_DIR` | `./uploads` | Where uploaded `.xlsx` copies are archived |
| `PORT` | `5000` | App port |
