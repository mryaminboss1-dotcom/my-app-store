# TYNEX LIKE API

CREDIT: ZEXXY (original)
MODIFY: TYNEX

## How it works
One `/like` call sends like requests from ALL accounts in the token file, in rounds,
and stops as soon as **220 likes** were really added (never more). If the first round
only gives e.g. 20, the next round continues with the remaining accounts until 220
or until the accounts run out. No daily call limit by default.

## Setup
1. Put `token_bd.json`, `token_ind.json`, `token_br.json` next to app.py
   Format: `[{"token": "JWT1"}, {"token": "JWT2"}]`
2. Vercel Environment Variables (all optional):
   - `API_KEY` (default `TYNEX`)
   - `LIKE_TARGET` (default `220`)
   - `TIME_BUDGET` seconds before no new round starts (default `35`)
   - `CONCURRENCY` parallel requests (default `60`)
   - `DAILY_LIMIT` (default `0` = unlimited)
   - `VERIFY_SSL=0` only if the game server certificate is rejected

## Endpoints
- `/like?key=TYNEX&uid=UID&region=BD`
- `/remain`
