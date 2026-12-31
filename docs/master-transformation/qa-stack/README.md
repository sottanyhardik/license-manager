# Throwaway QA stack (isolated from `lmanagement`)

- Django :8001 -> DB `lm_qa`; Vite :5174 -> proxies /api to :8001. User's :8000/:5173 untouched.
- Login: UI at http://localhost:5174, user `qa_admin`, password in `.qa-credentials` (git-excluded via .git/info/exclude).
- Uploads go to `qa-stack/media/` (empty; existing media files from the source DB will 404).
- Redis db 9 is used (user's stack uses 0/1).

```
./create-db.sh      # once: creates lm_qa from a read-only pg_dump of lmanagement; refuses if lm_qa exists
./start.sh          # then ./create-admin.sh (once per fresh DB)
./stop.sh           # kills only the recorded PIDs
./drop-db.sh        # stop first; drops lm_qa only (refuses any other name)
```
Reset to fresh data: `./stop.sh && ./drop-db.sh && ./create-db.sh && ./create-admin.sh && ./start.sh`.
Celery is not started; async tasks will not run.
