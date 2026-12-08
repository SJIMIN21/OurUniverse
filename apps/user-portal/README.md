# UNIVERSE · User Portal

The participant-facing website: see the universe, connect a computer, start and stop computing, and explore your verified contribution. It never runs the engine in the browser; computing happens only in a Worker the user explicitly allowed.

```sh
pnpm install                                     # at the repository root
python -m visualization.portal_export results/run   # optional: real 3D particles from the engine checkpoint
pnpm --filter user-portal fetch-results          # optional: Phase 2A results from feature/distributed-pm (read-only, gitignored) + export
pnpm --filter user-portal dev                    # fixture server :8787 + web :5173
```

Open http://localhost:5173. To test the connection flow end to end, go to *Start Contributing*, create an account, and run the code it shows:

```sh
pnpm --filter user-portal mock-worker --code ABC-DEF
```

For a populated account without waiting, use *Development: explore with a demo account* on the sign-in page.

## Where the data comes from

Every API response carries `provenance`, and the UI badges anything that is not `live`.

| Source | Provenance | Shown as |
|---|---|---|
| `results/phase-2a/run/` (fetched into `dev/.engine-results/`) — initial and final snapshots, worker ID ranges, `measurements.json` / `standalone.json` | `live` | "Real engine output" + "Local processes on one machine · no remote computers" |
| `results/<run>/` from `run.py` (density maps every 5 steps, `state.h5` exported by `visualization/portal_export.py`) | `live` | "Real engine output · not yet verified" |
| `dev/fixtures/engine-status.json`, transcribed from `results/validation.txt` and `results/energy.txt` | `live` values in a fixture file | Engine status and checks, with the commit they came from |
| Accounts, computers, work units, credits (`dev/fixture-server.ts`) | `mock` | "Development data" |
| Procedural point cloud for the fixture "shared universe" (`dev/example-universe.ts`) | `example` | "Illustrative example · not simulation output" |

Physics that the engine does not compute yet (halos, gas, temperature, stars, metallicity) is listed as locked with its ROADMAP stage, never rendered.

## Layout

| Path | Purpose |
|---|---|
| `src/api/types.ts` | Portal API v1 types. Fields marked `[DESIGN]` are DESIGN.md's minimum contract; the rest are proposed extensions. To be replaced by types generated from `server/`'s OpenAPI. |
| `src/api/client.ts` | Typed client for `/v1`; records provenance for the badges |
| `src/pages/` | Landing, Join (onboarding), Dashboard (`/me`), Contribution (`/me/history`), Explore, Settings, Community |
| `src/components/UniverseView.tsx` | Three.js point renderer with progressive LOD, snapshot interpolation by particle id, and id-range highlighting |
| `dev/fixture-server.ts` | Development stand-in for `server/`. Remove once `server/` serves the same contract. |
| `dev/mock-worker.ts` | Development stand-in for `worker/`. Follows connection, consent, start/stop and settings rules; computes no physics. |

Point the web app at a real server with `UNIVERSE_API=http://host:port pnpm --filter user-portal web`.

## Rules the UI enforces

- A computer is shown as computing only when the worker itself reports it (`computing`), never because the user pressed Start.
- Start requires explicit, revocable consent (`409 consent_required` otherwise). Pairing a computer does not grant consent.
- New computers get the conservative *Light* preset. Settings show as applied only after the worker acknowledges the version.
- Pending credits are labeled as not issued. Tokens are shown as not yet available.
