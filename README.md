# TYNEX LIKE API

CREDIT: ZEXXY (original)
MODIFY: TYNEX

## Setup
1. Add token files next to app.py: `token_bd.json`, `token_ind.json`, `token_br.json`
   Format: `[{"token": "JWT1"}, {"token": "JWT2"}]`
   (about 100 different tokens are needed for 100 likes per call)
2. Vercel Environment Variables (optional):
   - `API_KEY` (default `TYNEX`)
   - `DAILY_LIMIT` (default `200`)
   - `VERIFY_SSL=0` only if the game server certificate is rejected

## Endpoints
- `/like?key=TYNEX&uid=UID&region=BD`
- `/remain`
