# VitiaConnect — audit i plotë

Auditimi u krye më 18.10.2026 mbi Flask routes, modelet SQLAlchemy, skemën/migrimet, templates, CSS, JavaScript, analytics dhe endpoint-et HTTP. Playwright u ekzekutua me Chrome lokal në 360, 768, 1280 dhe 1920 px; u kontrolluan faqet publike/admin, screenshot-et dhe console/network failures.

| Problemi | Faqja/skedari | Ashpërsia | Statusi |
|---|---|---:|---|
| Palette UI nuk përputhej me brief-in | `app/static/css/app.css`, `admin.css` | Mesatare | I rregulluar |
| 403 përdorte template 404 | `app/__init__.py`, routes | E lartë | I rregulluar |
| Gabimet e papritura nuk kishin trajtim global të njëtrajtshëm | `app/__init__.py` | E lartë | I rregulluar |
| Mungonte rate limiting për login, register dhe endpoint-et AI | `app/__init__.py` | E lartë | I rregulluar |
| CSP dhe security headers ishin të paplota | `app/__init__.py` | E lartë | I rregulluar |
| Toast-et nuk auto-dismiss-eshin (`data-toast` mungonte në HTML) | `app/static/js/app.js` | E ulët | I rregulluar |
| Butonat e progresit të wizard-it mund të submit-onin formën | `app/templates/report.html`, `report.js` | E lartë | I rregulluar |
| Validimi server-side nuk kontrollonte vendbanimin dhe kufijtë e gjatësive | `app/main/routes.py` | E lartë | I rregulluar |
| Harta klient përdorte vetëm envelope, jo polygon-in real | `map-config.js`, `report.js` | E lartë | I rregulluar |
| Hartat nuk rifreskonin madhësinë pas resize/theme/orientation | të gjitha JS e hartës | Mesatare | I rregulluar |
| `/api/similar` nuk kërkonte CSRF | `app/api/routes.py`, `report.js` | E lartë | I rregulluar |
| Ritrajnimi admin nuk kontrollonte CSRF | `app/admin/routes.py` | E lartë | I rregulluar |
| `Message.id` nuk auto-incrementonte në SQLite test harness | `app/models.py` | Mesatare | I rregulluar |
| Dashboard-i llogaritej nga e gjithë tabela në çdo request | `app/services/analytics.py` | Mesatare | I rregulluar me cache TTL 20s |
| Eksportet Excel/PDF mungonin | admin dashboard/routes | Mesatare | I rregulluar |
| `/health` kthente 200 edhe kur DB ishte e paarritshme | `app/main/routes.py` | Mesatare | I rregulluar |
| Admini ekzistues kishte fjalëkalim `admin123`, jo `admini123` | `.env`, DB `users` | E lartë | I rregulluar; hash u rifreskua |
| Mungonin testet e integruara për rrjedhat kryesore | `test_quality.py` | Mesatare | I rregulluar |

## Kontrolle të kryera

- `python -m unittest -v` / `python -m pytest -q`: 13 teste kalojnë.
- `python -m py_compile ...`: kalon.
- `python scripts/playwright_audit.py`: 52 page/viewport checks kalojnë pa console warnings/errors ose HTTP failures.
- `/health`, `/`, `/login`: HTTP 200 me MySQL të lidhur.
- Schema nuk u fshi dhe nuk u rikrijua; migrimet mbeten additive/idempotente.

## Kufizime të mbetura

- Browser-i i integruar CUA nuk ishte i disponueshëm, por auditimi Playwright u krye lokal me Chrome ekzistues dhe prodhoi 52 screenshot-e “after”. Screenshot-e “before” nuk u kapën para ndryshimeve.
- Lighthouse real duhet të ekzekutohet në një makinë me browser dhe rrjet për CDN-të e Leaflet/Plotly/fonts.
- Rate limiter-i i integruar është process-local; në deploy me shumë worker-a duhet Redis/reverse-proxy limiter.
