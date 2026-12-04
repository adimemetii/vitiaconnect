# VitiaConnect në Render

## Shkaku i 500

VitiaConnect përdor SQLAlchemy me MySQL/PyMySQL. Nëse Render nuk ka `DATABASE_URL` ose `DB_*`, konfigurimi production nuk bie më te Laragon-i lokal; ai ndalon me gabim konfigurimi dhe nuk provon `127.0.0.1`. Handler-i publik shfaq vetëm një mesazh të përgjithshëm, ndërsa hosti, porti, kodi dhe gabimi real logohen në Render pa password.

U zgjodh MySQL i jashtëm (p.sh. Aiven MySQL), sepse ky kodbase përdor `ENUM`, `AUTO_INCREMENT`, `SHOW TABLES`, `DESCRIBE` dhe migrime MySQL. Kalimi në PostgreSQL do të kërkonte ndryshim të skemës dhe SQL-së me risk më të madh.

## Variablat në Render

Vendosi në Render Dashboard → Service → Environment. Emrat janë:

```text
DATABASE_URL
DB_SSL
DB_SSL_VERIFY
DB_SSL_CA
SECRET_KEY
ADMIN_PASSWORD
APP_ENV
FLASK_ENV
FLASK_DEBUG
COOKIE_SECURE
UPLOAD_FOLDER
DB_CONNECT_TIMEOUT
DB_POOL_SIZE
DB_MAX_OVERFLOW
DB_POOL_TIMEOUT
DB_STARTUP_RETRIES
DB_STARTUP_BACKOFF
PUBLIC_BASE_URL
MAX_UPLOAD_MB
```

Për Aiven, vendos `DATABASE_URL`-in e MySQL-it dhe përdor `ssl-mode=REQUIRED` në query të URL-së. `SECRET_KEY` dhe `ADMIN_PASSWORD` duhet të jenë të rinj dhe të fortë. Mos vendos kredenciale në GitHub. `.env` është në `.gitignore`.

Alternativa pa `DATABASE_URL` është të vendosen të gjitha këto pesë variabla:

```text
DB_HOST
DB_PORT
DB_NAME
DB_USER
DB_PASSWORD
```

Në development përdoren fallback-et e Laragon-it vetëm kur `APP_ENV`/`FLASK_ENV` është `development`, `local` ose `test`.

## Eksporto databazën lokale

Në PowerShell, përshtat vetëm rrugën e `mysqldump.exe` nëse Laragon ka version tjetër:

```powershell
$dump = "C:\laragon\bin\mysql\mysql-8.4.3-winx64\bin\mysqldump.exe"
& $dump --host=127.0.0.1 --port=3306 --user=root --single-transaction --routines --triggers --set-gtid-purged=OFF vitiaconnect > .\vitiaconnect-production.sql
```

Komanda nuk e përfshin password-in në Git. Nëse `root` lokal ka password, përdor `--password` dhe jep password-in në prompt.

Importoje dump-in në provider-in MySQL duke përdorur kredencialet e tij:

```powershell
$mysql = "C:\laragon\bin\mysql\mysql-8.4.3-winx64\bin\mysql.exe"
& $mysql --protocol=tcp --host=$env:DB_HOST --port=$env:DB_PORT --user=$env:DB_USER --password=$env:DB_PASSWORD --database=$env:DB_NAME < .\vitiaconnect-production.sql
```

Nëse provider-i kërkon TLS, shto `--ssl-mode=REQUIRED`. Pastaj kontrollo skemën pa fshirë të dhëna:

```powershell
python db/migrate.py
```

Në Render, `render.yaml` e ekzekuton këtë migrim idempotent para Gunicorn-it. Ai përdor `CREATE TABLE IF NOT EXISTS` dhe vetëm shton kolonat e fotove që mungojnë; nuk bën `DROP`.

## Fotot e raportimeve

Render është konfiguruar me disk persistent `vitiaconnect-uploads` në `/var/data` dhe `UPLOAD_FOLDER=/var/data/uploads`. `PUBLIC_BASE_URL` ruan URL-në absolute HTTPS të aplikacionit në DB për fotot e reja. Upload-et e reja ruhen aty, origjinali ruhet pa ndryshim dhe versioni i shfaqjes korrigjon EXIF orientation pa crop/distortion. HEIC/HEIF ruhet si source dhe konvertohet në JPEG browser-compatible. Faqja admin përdor variantin display, ndërsa klikimi hap variantin full-size.

Fotot e vjetra që kanë qenë në diskun ephemeral nuk mund të rikrijohen nga vetëm path-i në DB. Kopjo një herë skedarët në `/var/data/uploads` në Render (ose nga object storage), pastaj ekzekuto:

```powershell
python scripts/repair_report_photos.py --dry-run
python scripts/repair_report_photos.py
```

Nëse një skedar mungon, admini shfaq `Fotoja nuk u ngarkua` me retry/link, jo ikonë të thyer.

## Start dhe verifikim

Render përdor:

```text
python db/migrate.py && gunicorn --bind 0.0.0.0:$PORT wsgi:app
```

Kontrollo:

```text
/health
/auth/login
/admin/raportimet/3
/admin/dashboard
```

`/health` kthen 200 vetëm kur `SELECT 1` nga DB funksionon; ndryshe kthen 503 dhe logon diagnostikën e sanitizuar. Pas deploy-it, bëj login admin, hap listën, hap raportin 3 dhe provo foton në madhësi të plotë.
