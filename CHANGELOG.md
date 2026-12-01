# Changelog

## 2026-10-24 — UI/UX responsive polish

- U hoq korniza e gabuar e hapit aktiv në stepper; hapat tani janë kolona flex me rrathë të pastër, etiketa të rreshtuara dhe focus-ring vetëm rreth rrethit.
- U rregullua scroll-i i wizard-it që stepper-i të mos fshihet nën navbar-in sticky gjatë kalimit mes hapave.
- U ekzekutua `scripts/wizard_visual_audit.py`: 24 screenshot-e për 4 hapa në 360/768/1280px dhe light/dark mode, pa overlap, gabime konsolë apo asete të dështuara.
- U centralizua kontrasti i kontrolleve: butonat pastel përdorin tekstin `#1E1F3B`, gjendjet hover/focus/active janë të dukshme dhe CTA-të ruhen në një rresht deri në 480px.
- U rigjeneruan `favicon.ico` me 16/32/48px transparente, PNG-të 16/32/192/512px dhe apple-touch-icon 180px nga logoja me rezolucion të lartë; u përditësuan head/manifest dhe logoja e navbar-it.
- U shtua emri `VitiaConnect` pranë logos, u zvogëlua logoja e sidebar-it admin në 48px dhe u rregullua scroll-i i navigimit/profilit për ekrane të ulëta, zoom dhe drawer mobile.
- Toast-et janë fixed nën navbar, me ngjyrë/ikonë sipas kategorisë, animacion, mbyllje manuale dhe auto-dismiss pas 4.7 sekondash.
- Stepper-i i raportimit tani ka vijë progresi, check për hapat e mbaruar, etiketa responsive dhe dropzone me ikonë/preview; faqja e suksesit ka kartë monospace për kodin dhe feedback `U kopjua ✓` për 2 sekonda.
- Menyja admin u konsolidua në `Pasqyra` me KPI, grafikë dhe tabelë raportimesh; `/admin/raportimet` ruhet si redirect 301 drejt `/admin/dashboard`.
- U ruajtën screenshot-et `after_*` në `docs/screenshots`; audit-i Playwright kaloi 80 screenshot-e në 360/768/1280/1920px dhe light/dark mode, pa gabime konsolë ose asete të dështuara.

## 2026-10-18 — audit dhe hardening profesional

- U ruajt paleta e brief-it: `#9FA1FF`, `#B5BAFF`, `#AEE2FF`, `#D9F9DF`, `#1E1F3B` dhe `#FF8FA3` për urgjencë.
- U shtuan faqe të stilizuara për 403, 413 dhe 429 dhe handler global për exception-et.
- U shtuan CSP, HSTS vetëm në HTTPS, `Cross-Origin-Resource-Policy`, cookies HttpOnly/SameSite dhe rate limiting process-local.
- U forcuan validimet server-side për titullin, përshkrimin, adresën, vendbanimin dhe koordinatat finite.
- U përmirësua kontrolli i pikës në hartë me polygon-in e GeoJSON-it të Vitisë; shtohet `ResizeObserver`, invalidate-size dhe respekt për `prefers-reduced-motion`.
- U rregulluan wizard progress buttons, preview URL cleanup, CSRF për `/api/similar`, toast auto-dismiss dhe gjendjet responsive/mobile safe-area.
- U shtuan eksportet CSV me BOM, Excel dhe PDF; dashboard-i ka lidhje të dukshme për të treja.
- U shtua cache TTL 20 sekonda për analytics dhe invalidim pas krijimit të raportimit, ndryshimit të statusit dhe upvote-it.
- U bë status health `503 degraded` kur DB nuk lidhet.
- U përputh admini ekzistues me `admin / admini123` dhe hash bcrypt u rifreskua pa fshirë të dhëna.
- U shtua `test_quality.py` me klasifikim, duplicate score, point-in-polygon, upload, login admin, status transition dhe qasje pa login.
- U ekzekutua `scripts/playwright_audit.py` me Chrome lokal: 52 kontrolle page/viewport kaluan dhe u ruajtën screenshot-et “after”.

### Supozime të bëra

- Raportimi duhet të ketë një vendbanim nga lista e Komunës së Vitisë; adresa mbetet tekst i lirë deri në 220 karaktere.
- Fotoja mbetet opsionale, sepse UI-ja e përshkruan si ndihmë dhe jo si fushë të detyrueshme.
- Eksporti PDF/Excel përdor `reportlab` dhe `openpyxl`; të dyja janë tani të fiksuara në `requirements.txt`.
- Contact form-i nuk ruan të dhëna personale në DB pa një tabelë të dedikuar; logon vetëm metadatat jo-sensitive dhe jep feedback të qartë.
