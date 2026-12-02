# Decisions archive (clean copy)
Django 5.2 app. Apps: docmanag (archive + distribution), hr_decisions (HR execution + reports), api, authentication, managers.
Setup: copy `.env.example` to `.env`, fill values (never commit .env), `pip install -r requirements.txt`, `python manage.py check`.
Database: SQL Server (tables/views already exist there). `DB_ENGINE=sqlite3` is only for a quick start check.
Scanner (pyinsane2) is optional and only on the scanning PC.
