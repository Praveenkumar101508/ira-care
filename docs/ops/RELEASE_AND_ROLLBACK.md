# Releasing and rolling back (safety audit R2, D-165)

A bad update can break every watch at once, and a broken watch says nothing. This is the written
procedure: how a release goes out, what is watched after it, and how it is rolled back. The server
part is code and is tested; the watch part is a Play Console action the founder takes, and the
drill at the end has **not yet been run**.

## 1. Which version is running

- `GET /health` on the API says `version` (the `VERSION` file at the repository root, copied into the
  image by `deploy/Dockerfile.api`) and `git_sha` when the deployment sets `IRA_BUILD_SHA`. Check it
  before and after every change: `curl -s https://<domain>/health`.
- Every watch report carries `app_version`; the operator console's Updates page lists the versions in
  use and, since D-165, the release-health view below.

## 2. Releasing the server

1. Build and tag the image with the version before starting it, so the previous image stays on the
   machine under its own tag:

   ```bash
   cd deploy
   docker compose build api
   docker tag ira-care/api:local ira-care/api:$(cat ../VERSION)
   IRA_BUILD_SHA=$(git rev-parse --short HEAD) docker compose up -d --no-build api worker
   ```

2. Check `GET /health`: `version` is the new one, `database` and `redis` are `ok`.
3. Watch `GET /api/v1/care/ops/status` (or the dashboard's health page) for ten minutes: jobs
   running, delivery healthy, no error-rate page.
4. Migrations apply on start and are forward-only in normal use. Never run two API containers of
   different versions against the same database at once.

## 3. Rolling the server back

The previous image is still on the machine under its version tag:

```bash
cd deploy
docker tag ira-care/api:<previous version> ira-care/api:local
docker compose up -d --no-build api worker
curl -s https://<domain>/health      # version must read <previous version>
```

If the release carried a migration that the previous code cannot run against, the release notes say
so and name the rollback file (`supracloud-jarvis/postgres/rollback/NNN_*_down.sql`), which the
migrator role applies by hand before the old image starts. A release that cannot be rolled back
without a down migration is not released on a Friday or in the evening.

## 4. Releasing the watch app (founder's Play Console actions)

1. **Staged rollout at 5 %**, never 100 % on day one. Raise to 20 %, 50 %, 100 % on separate days.
2. **No overnight rule.** A release goes out between 09:00 and 15:00 on a weekday, so the hours after
   it are watched by someone awake. Nothing is released on a Friday afternoon or before a bank holiday.
3. **Watch the release-health view** for two hours after each step: the Updates page (and
   `/care/ops/status`, `release_health`) groups the paired watches by platform and app version, says
   when each version was first seen and how many of its watches went silent within
   `IRA_CARE_RELEASE_SILENT_WINDOW_S` (default two hours) of first reporting it. When more than
   `IRA_CARE_RELEASE_SILENT_THRESHOLD` (default 2) watches on one version went silent soon after the
   update, the view carries `new_version_silent_watches: true` and the page says **Stop the rollout**.
4. **Halting and rolling back.** In the Play Console: Release, Production, **Halt rollout**. Then
   release the previous version's bundle as a new release to the same track (Play does not downgrade
   a watch that already updated; those watches are called and checked on, by the care team, from the
   fleet page's list of silent watches).
5. The server keeps working with every version it has seen; a watch that cannot sync is an
   `offline` notice to its circle after its own interval, as before.

## 5. The drill

The procedure above is not proven until it has been walked through once on the pilot machine, with
the time each step took written down. **Not yet run.** Record each run here:

| Date | Who | Server rollback: from, to, minutes | Watch halt: minutes to halt, watches affected | What went wrong |
| --- | --- | --- | --- | --- |
| | | | | |
