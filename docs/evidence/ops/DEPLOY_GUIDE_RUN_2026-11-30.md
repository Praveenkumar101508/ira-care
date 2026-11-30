# The deployment guide, followed on a fresh runner (G4.a)

Run: <https://github.com/Praveenkumar101508/ira-care/actions/runs/46336093371/job/141576650692>.
Merge commit `e39b286` (branch `test/ira-deployment-verification` onto main `ff6b587`). Job:
`deploy-guide.yml`, called by `deployment-checks.yml`, standard `ubuntu-latest`, 3 min 22 s.
`docs/DEPLOY.md` sections 2 to 7 were followed as an operator would. Every secret was a fresh random
value, never stored. No people were created, and the message providers only log.

| Guide step | What the run did | Result |
|---|---|---|
| 2, 3: configure | `deploy/.env` copied from `.env.example`, every secret filled | done |
| 4: start | `docker compose -f docker-compose.yml -f compose.nomodel.yml up -d --build`: api, worker, dashboard, caddy, postgres (pgvector 16), redis, backup | all up; api, caddy, dashboard, postgres, redis `healthy` |
| 4: health | `https://localhost/health` through Caddy (its local certificate) | `{"status":"ok","database":"ok","redis":"ok"}` after six 503s while the api migrated and started |
| 4: worker jobs | `https://localhost/health/jobs` | `care_checkins` and `care_monitoring` ran 3 s before, not stale; overdue deliveries 0; recent failures 0; model `off` (the no-model variant) |
| 4: dashboard | `https://localhost/login` | HTTP 200 |
| 6: encrypted backup | `backup.sh` in the backup container | `/backups/ira-care-20261130T0141Z.sql.gz.enc` (96 KB) |
| 6: restore | `restore.sh` into a scratch database | `migrations live=120 restored=120`; scratch database dropped |
| 7: update | `up -d --build` again (rebuild and restart) | `/health` ok again; api healthy 6 s after restart |

**What this does not show.** The run used no conversation model (the guide's no-model variant; the
model profile is G1.b and the GPU profile is G1.c), served a local certificate rather than a public
domain's, and ran on a runner rather than a rented server (G4.d is the owner's decision to spend).

**Also tried: this development container.** Docker runs here, but the network policy refuses
`dl-cdn.alpinelinux.org` (`403 no rule allows this host`), so the dashboard and backup images,
which `apk add curl`, cannot build. The run above is the evidence.
