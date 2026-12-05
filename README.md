# VitiaConnect

## Testim dhe auditim responsive

```powershell
python -m unittest -v
python -m py_compile run.py init_db.py db/migrate.py db/seed_admin.py
```

Për auditim me Playwright, pasi të jetë instaluar paketa dhe Chromium:

```powershell
python -m playwright install chromium
python scripts/playwright_audit.py
```

Script-i kontrollon faqet publike në 360, 768, 1280 dhe 1920 px, mbledh warnings/errors të konsolës dhe ruan screenshot-et te `docs/screenshots/`. Përmbledhja e auditimit ndodhet te [AUDIT.md](AUDIT.md), ndërsa ndryshimet te [CHANGELOG.md](CHANGELOG.md).

## Eksportet dhe deploy

Admini ka CSV, Excel dhe PDF. Për Excel/PDF instalohen `openpyxl` dhe `reportlab` nga `requirements.txt`.

Për Render përdoret `render.yaml` dhe `gunicorn wsgi:app`. Në Aiven krijohet MySQL/MariaDB, pastaj `DATABASE_URL` vendoset si secret në Render. Vendos gjithashtu `SECRET_KEY`, `COOKIE_SECURE=true` dhe një `ADMIN_PASSWORD` të ri në production; kredenciali development i adminit është `admin / admini123`.

### Fotot e raportimeve

Fotot ruhen si origjinal i pandryshuar dhe si kopje PNG e orientuar sipas EXIF-it për shfaqje në browser. Në production, `UPLOAD_FOLDER` duhet të jetë në disk persistent; `render.yaml` krijon `/var/data/uploads`. Pas migrimit të databazës, kontrollo dhe rikthe fotot ekzistuese me `python scripts/repair_report_photos.py --dry-run`, pastaj pa `--dry-run`.

VitiaConnect është platforma responsive e Komunës së Vitisë për raportimin, gjurmimin dhe menaxhimin e problemeve komunale. Ndërfaqja është në shqip dhe përfshin hartë publike, panel qytetari, mesazhe, dashboard administrativ, PWA, dark mode dhe layout mobile-first.

## Funksionalitetet

- Regjistrim, login/logout, sesione të ruajtura në databazë dhe password hashing me bcrypt.
- Çdo raportim lidhet me `user_id`; qytetari sheh vetëm raportimet e veta dhe administrata sheh të gjitha.
- Admini ka panel të ndarë me filtra sipas statusit, kategorisë, datës, përdoruesit, kërkimit, renditjes, pagination, grafikëve, hartës dhe historikut.
- Admini nuk mund të krijojë raportime; serveri kthen 403 edhe nëse URL-ja thirret drejtpërdrejt.
- Mesazhe në thread mes qytetarit dhe administratës, badge për mesazhet e palexuara dhe njoftim kur ndryshon statusi.
- Harta përdor qendrën `42.321, 21.361`, envelope-in mbrojtës `42.22–42.45, 21.14–21.52` dhe overlay-n e kufirit të Vitisë në çdo pamje; kufiri real kontrollohet nga GeoJSON-i.
- Fotoja dhe detajet e raportimit janë private dhe shërbehen vetëm pas kontrollit të pronësisë.

## Databaza: vetëm MySQL/MariaDB

Projekti nuk përdor SQLite, PostgreSQL dhe nuk krijon apo fshin databazë. Databaza duhet të ekzistojë paraprakisht si `vitiaconnect`.

Në XAMPP/phpMyAdmin krijo ose hap databazën ekzistuese, pastaj:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Konfigurimi `.env`:

```dotenv
DB_HOST=localhost
DB_PORT=3306
DB_NAME=vitiaconnect
DB_USER=root
DB_PASSWORD=
```

Apliko skemën idempotente:

```powershell
python db/migrate.py
```

Skripti përdor `CREATE TABLE IF NOT EXISTS`, FK dhe indekse dhe nuk përmban `CREATE DATABASE`, `DROP DATABASE` ose `DROP TABLE`. Tabelat kryesore janë `users`, `user_sessions`, `reports`, `report_photos`, `report_status_history`, `messages`, `comments`, `activity_log` dhe `report_upvotes`. `reports.department` ruan caktimin e departamentit; `report_photos` ruan fotografi të shumta për një raportim; `users` përmban edhe `full_name`; `messages` ruan sender/recipient, raportin, leximin dhe kohën.

## Admini fillestar

Vendos `ADMIN_PASSWORD` në `.env` dhe ekzekuto:

```powershell
python db/seed_admin.py
```

Regjistrimi normal krijon vetëm rol `user`; nuk ka endpoint publik për krijim admini.

## Nisja

```powershell
python run.py
```

Hap `http://localhost:5000`. Nëse MySQL nuk është aktiv ose kredencialet janë gabim, `/health` raporton `database: unavailable`; nuk ka fallback SQLite.

Për të krijuar të dhëna demo pasi skema dhe admini ekzistojnë:

```powershell
python db/seed_demo.py
```

## Kontrolli lokal

Testi statik dhe kontrollet e sintaksës nuk kërkojnë server MySQL:

```powershell
python test_smoke.py
python -m py_compile app.py run.py db/migrate.py db/seed_admin.py
```

Testimi real i login/report/admin kërkon MySQL/MariaDB aktive, `bcrypt` të instaluar dhe skemën e aplikuar.

## Kufijtë gjeografikë

Kufiri i komunës është te [app/static/data/viti_boundary.geojson](app/static/data/viti_boundary.geojson). Validimi bëhet në browser dhe përsëri në server; kur mungon Shapely ose GeoJSON përdoret envelope-i mbrojtës i specifikuar më sipër.
