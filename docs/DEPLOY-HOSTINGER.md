# Deploying AI Company OS to Hostinger

## 0. Which Hostinger plan? (read this first)

This app runs **persistent Python (FastAPI + WebSockets), Node (Next.js),
PostgreSQL + pgvector, and Redis** in Docker. That requires root-level control.

| Hostinger product | Works? | Why |
|---|---|---|
| **Web / Cloud hosting** (shared, hPanel) | ❌ **No** | No persistent processes, no Docker, no WebSockets, MySQL only (no Postgres/pgvector) |
| **VPS (KVM plans)** | ✅ **Yes** | Full root, Docker, any DB/service, WebSockets |

> If you only have shared/Cloud hosting, the **full app cannot run there**. You
> could host a *static marketing page* on it, but the platform itself needs a VPS.
> Everything below assumes a **Hostinger VPS**.

### Recommended VPS spec
- The app builds two Docker images and runs 5 containers (Caddy, Postgres,
  Redis, backend, frontend).
- **Minimum:** 2 vCPU / 4 GB RAM / 40 GB disk (Hostinger "KVM 2" tier).
- **Comfortable:** 4 GB+ RAM — Next.js builds and Postgres are the memory users.
- OS: **Ubuntu 22.04 / 24.04** (Hostinger offers a Docker template too).

---

## 1. Point a domain at the VPS

In your DNS (Hostinger or elsewhere) create an **A record**:

```
app.example.com   →   <your VPS IP>
```

Caddy will fetch a free HTTPS certificate for it automatically. One domain is
all you need (the API and dashboard share it).

---

## 2. Prepare the server (one time)

SSH in (`ssh root@<VPS IP>`), then install Docker:

```bash
apt-get update && apt-get install -y ca-certificates curl git
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
  https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
docker --version && docker compose version
```

Open the firewall for web traffic (if `ufw` is enabled):

```bash
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
```

---

## 3. Get the code onto the VPS

The repo is **private**, so cloning needs auth. Pick one:

**A. GitHub Personal Access Token (simplest)**
```bash
git clone https://<TOKEN>@github.com/mohitviionn-star/AICompany.git
cd AICompany
```
(Create a token at github.com → Settings → Developer settings → Tokens, scope `repo`.)

**B. Deploy key** — generate `ssh-keygen` on the VPS, add the public key as a
read-only Deploy Key in the repo settings, then `git clone git@github.com:...`.

**C. No-Git** — `scp` a tarball of the project up if you prefer not to install keys.

---

## 4. Configure secrets

```bash
cp .env.prod.example .env
nano .env
```

Set at minimum:
- `DOMAIN` — your `app.example.com`
- `POSTGRES_PASSWORD` — a long random string
- `API_KEY` — a long random string (locks the API; the dashboard uses it automatically)
- `LLM_PROVIDER` — leave `mock` for a first/offline deploy, or set `openai` /
  `anthropic` and the matching key.

Generate strong values quickly:
```bash
openssl rand -hex 32   # run twice, for POSTGRES_PASSWORD and API_KEY
```

---

## 5. Launch

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

First run builds both images and pulls Postgres/Redis/Caddy — a few minutes.
The backend applies database migrations automatically on start.

Check it:
```bash
docker compose -f docker-compose.prod.yml ps          # all services "Up"/healthy
curl -s https://app.example.com/healthz                # {"status":"ok"}
```

Then open **https://app.example.com** — the dashboard, on HTTPS.

---

## 6. Operate

```bash
# Logs (all or one service)
docker compose -f docker-compose.prod.yml logs -f
docker compose -f docker-compose.prod.yml logs -f backend

# Update to the latest code
git pull
docker compose -f docker-compose.prod.yml up -d --build

# Stop / start
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml up -d

# Back up the database
docker compose -f docker-compose.prod.yml exec db \
  pg_dump -U aico aico > backup-$(date +%F).sql
```

Data lives in named Docker volumes (`pgdata`, `redisdata`, `caddy_data`) and
survives `down`/reboots. `down -v` would delete them — don't use `-v` in prod.

### Publishing the docs site (`/docs`)

The documentation at `https://<domain>/docs` is served by nginx from
`/var/www/aicompany-docs` (a copy — the repo under `/root` is mode 700 and nginx
can't read it). After any change to `docs/`, republish with the helper script:

```bash
# on the VPS, after git pull / rsync:
cd /root/AICompany && bash deploy/sync-docs.sh
# or in one line from your laptop:
ssh hostinger 'cd /root/AICompany && bash deploy/sync-docs.sh'
```

It mirrors `docs/*.pdf|*.html|*.md` into the web root, fixes ownership/permissions,
and prunes deleted files. No nginx reload is needed (static files). The nginx site
has a `location /docs/ { alias /var/www/aicompany-docs/; ... }` block.

---

## 7. What's exposed

Only Caddy publishes ports (80/443). Postgres, Redis, the backend, and the
frontend are reachable **only on the internal Docker network** — not from the
public internet. With `API_KEY` set, every API route also requires the key
(except `/healthz` and the docs).

---

## Troubleshooting

- **HTTPS cert didn't issue** — the A record must resolve to the VPS *before*
  `up`, and ports 80/443 must be open. Check `docker compose ... logs caddy`.
- **Dashboard loads but calls fail** — `NEXT_PUBLIC_*` are baked at build time
  from `DOMAIN`; if you change the domain, rebuild: `... up -d --build frontend`.
- **Out of memory during build** — use a ≥4 GB VPS, or build the frontend image
  elsewhere and push to a registry.
- **New API route 404s through the proxy** — add its path prefix to the `@api`
  matcher in `deploy/Caddyfile`, then `... up -d caddy`.

---

## Cost sketch (verify current Hostinger pricing)

- Hostinger VPS KVM 2 (~2 vCPU / 8 GB on current plans) is typically the
  sweet spot for this stack.
- Add LLM API usage if you switch off `mock` (OpenAI/Anthropic billed separately).
- `mock` mode costs nothing in LLM fees and is perfect for a live demo.

> Pricing/specs change — confirm on hostinger.com before purchasing.
