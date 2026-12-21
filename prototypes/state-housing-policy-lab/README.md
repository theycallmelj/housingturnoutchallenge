# State Housing Policy Lab: web interface

The React + TypeScript interface of the tool. It started as a design prototype with fictional data (still online at https://state-housing-policy-lab.brave-clove-0797.chatgpt.site) and now runs on the live model:

- **Results** come from `housing-web` (`/api/compare`) for Massachusetts, New Hampshire, Vermont and Washington. `src/demoEngine.ts` keeps its original names so the interface code is unchanged, but `demoAdapter` now runs `runLiveSimulation`. Each reform shows its challenge-benchmark result; a package adds the selected reforms, labeled as an upper bound because reforms overlap. Custom settings aren't modeled yet and fall back to the benchmark. The development fee card is hidden.
- **The AI assistant** sends questions to the expert panel (`/api/ask`). Requests that change the controls ("change this to six units", "find proposals that add 6,000 units") keep their built-in handling. Visitors choose the model access: offline models, their own OpenRouter key, or the team password (see `docs/deploy/aws.md`).
- **Production:** `python3 scripts/build_web_ui.py` (from the repository root) builds this folder and inlines it into `agents/web/index.html`, which `housing-web` serves. CI fails if that file is out of date.

## Run locally

Start the model first (`scripts/start.sh` from the repository root, port 8787), then from this folder:

```bash
pnpm install
pnpm dev        # http://127.0.0.1:5173, with /api forwarded to the model
pnpm test       # engine and live-adapter tests
pnpm build      # typecheck and production build
```

## What to try

- Pick a state on the landing page, then **Explore policies**, or **Try example scenario** to turn on ADUs, missing middle and parking.
- Turn reforms on and off. The tiles show the state's baseline under today's rules, the selected reforms' added permits (an upper bound when more than one is on), and homes finished by 2030. **Why did the result change?** shows the zoning notes and the overlap caveat.
- **Compare** saved packages, or load three single-reform benchmarks. **Start from the end** searches the benchmark combinations for a target.
- Ask the assistant a question; open **AI access** to choose offline models, your own OpenRouter key, or the team password.
- **Documents** and saved chats work as in the design prototype; saved work stays in your browser.

`runDemoSimulation` and `DEMO_FIXTURES` (the original fictional arithmetic) remain only for `tests/engine.test.ts`; the interface doesn't use them.

## Verification

`pnpm test` runs 18 tests: the original engine and session tests (on the fictional fixture) and six tests of the live adapter (benchmark results, zoning notes, the overlap caveat for packages, custom settings flagged as not modeled, loading state, goal search on live numbers). The pages were checked in a browser against a running `housing-web`: landing, simulator with the example scenario, AI access settings. `QA.md` records the original design prototype's checks.

## Dependencies and licenses

Runtime dependencies are React and React DOM only. There are no external fonts, image libraries or chart libraries. Installed dependency license metadata was reviewed; see `DEPENDENCIES.md`. This is an early license inventory, not an SBOM. The project itself is licensed under Apache-2.0 (see the repository root `LICENSE`).
