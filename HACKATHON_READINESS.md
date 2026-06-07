# Ask London - Hackathon Readiness

Honest review of where the project stands against the brief ("Your Agents. Your Models. Your
Edge." - agentic apps on open models, **local on a DGX Spark**, real-world utility), and the
critical path to finish.

**Last validated:** cloud NIM, **2026-06-07** - full end-to-end re-run after the SQL-lane refactor and
v0.4: `doctor.py` healthy, fresh NVIDIA-embedded ingest (202 chunks, 1024D), both lanes cited and
correct, `tests.py` **22/22** in NIM mode. First validated 2026-06-06 (tag `cloud-validated-2026-06-06`).

## Scorecard

| What the brief rewards | Status | Note |
|---|---|---|
| **Agentic app** | ✅ done | Two-lane Nemotron agent: RAG+graph (`search_london`) + PydanticAI text-to-SQL (`compute_over_data`), cited |
| **Open London data** | ✅ done | Income, housing affordability, deprivation (IMD), health - live from London Datastore + OHID |
| **Real-world utility** | ✅ done | Affordability / inequality answers, cross-source per borough, exact rankings + aggregates |
| **Cited, never invents** | ✅ done | Every figure traced to a source chunk or its SQL; anti-fabrication guard in code - refuses if no SELECT ran |
| **Cloud NIM validated** | ✅ done | End-to-end on cloud NIM, re-run 2026-06-07 after the refactor. RAG + graph + SQL lane all correct |
| **SQL lane model** | ✅ done | `SQL_NIM_MODEL` separate knob. Nano-9B-v2 confirmed clean. Super 49B malforms tool-call JSON - excluded from compute lane |
| **Test strategy** | ✅ done | `tests.py` = 22 checks: pipeline plumbing + product guarantees (read-only SQL, never-invent, exact ranking, exact compute). All offline; 22/22 also in NIM mode |
| **Best use of Nemotron** | 🟡 partial | Nemotron reasons + NVIDIA embeds, via NIM. Full RAG+safety stack = prepped in nim_stack.sh, not run |
| **Local-first on DGX Spark** | ❌ **NOT DONE** | **Validated only on cloud NIM. Never run on real Spark hardware.** |
| **Voice (ElevenLabs sponsor)** | 🟡 wired | STT/TTS seam in place, stubbed - key pending |
| **Demo-ready** | 🟡 works | Runs end-to-end, but not rehearsed on the box; benchmark/telemetry prepped |

## The one critical gap

**It has never run on the actual Spark.** Everything else is strong; the core differentiator of
this hackathon - *local-first on the DGX Spark* - is unproven on hardware. Closing that is the
whole game. The risk concentrates in one place: do the **NIM container images run on the GB10
(Blackwell, ARM64)**, and does the box have outbound network + disk for the model profiles.

## Critical path (ordered)

1. **Get it on the Spark** (the #1). On the box, in order:
   - **inventory**: `nvidia-smi`, `docker run --gpus all ubuntu nvidia-smi`, `df -h`, internet
     to `nvcr.io`, what's preinstalled.
   - `docker login nvcr.io` (NGC key); `./nim_stack.sh up` (LLM + embed NIM, pulls profiles -
     allow 10-20 min first run).
   - `./bootstrap.sh` (app venv + deps); configure `.env` with `NIM_BASE_URL=http://localhost:8000/v1`,
     `EMBED_BASE_URL=http://localhost:8001/v1`, `NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2`,
     `SQL_NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2`, `EMBED_MODE=nim`, `LLM_MODE=nim`.
   - `./deploy_spark.sh` -> ingest + tests + chat app on `:8501`, fully local.
     **This is the milestone.**
   - Full sequence: [DEPLOY_SPARK.md](DEPLOY_SPARK.md).

2. **Push the box** (best-use + impressive): `./nim_stack.sh up` runs LLM + embed + rerank +
   safety **co-resident**; `monitor.sh` shows GPU pegged; `benchmark.py` shows tokens/sec under
   concurrency. Stretch: swap `LLM_NIM` in `nim_stack.sh` to **Super-3 120B-A12B NVFP4** as the
   "120B model on a desktop" headline, Nano as the one-env-var fallback.

3. **Voice live** - drop the ElevenLabs key into `.env`; `voice.ENABLED` flips, no code change.

4. **Demo rehearsal** - one scripted 3-minute run: a spoken cross-source question (income +
   affordability + deprivation for a borough), the live agent trace + sources, the GPU monitor
   on screen. Have a rock-solid scripted question you've run that morning; cloud NIM as the
   instant fallback.

## What's shipped and validated (as of 2026-06-07)

- **Two-lane agent**: RAG+graph lane and SQL lane both validated on cloud NIM. RAG returns cited
  cross-source answers; SQL lane returned £37,821 avg median income and 13 boroughs above average
  with the SQL query as citation. Re-run 2026-06-07 after the refactor: both lanes still cited and correct.
- **Anti-fabrication guard**: `sql_lane.finalize_answer` - if no SELECT ran (`_Deps.executed` empty),
  returns `"compute unavailable"` rather than a model-generated figure. Enforced in code, pinned by tests.
- **Test strategy**: `tests.py` = 22 checks - pipeline plumbing plus the product guarantees
  (read-only SQL safety incl. stacked queries, never-invent, exact ranking, exact compute). All offline;
  22/22 also confirmed in NIM mode 2026-06-07.
- **SQL_NIM_MODEL**: separate env var so the compute lane is pinned to Nano-9B-v2 independently
  of the main reasoning model. Super 49B excluded from the compute lane (malforms tool-call JSON).
- **nim_stack.sh**: co-resident LLM:8000 + embed:8001 + rerank:8002 + safety:8003. All NIM
  containers, all images verified from the Nemotron repo (embed, rerank, safety ids confirmed).
- **Config-swappable**: cloud->Spark is a `.env` change, not a code change. Verified by reading
  all inference paths through `config.py`.
- **Pristine**: a scan for the previous build's internal serving / UI / database tooling returns
  zero references in shipped code - verified by graphify across the full graph (282 nodes, 421
  edges, 24 communities).

## Honest unknowns to resolve on-site

- **GB10/ARM64 NIM support**: whether the chosen NIM images run on the Blackwell ARM64 SoC.
  This is the biggest hardware risk.
- **LLM NIM image/tag**: `nim_stack.sh` defaults to `nvcr.io/nim/nvidia/nemotron-3-nano:1`.
  Confirm the exact tag for the target model on [build.nvidia.com](https://build.nvidia.com)
  before first run. Embed / rerank / safety image ids are confirmed from the Nemotron repo.
- **NGC key vs NVIDIA_API_KEY**: confirm whether `nvapi-` doubles as the NGC key for `nvcr.io`,
  or whether a separate NGC API key is needed.
- **Box network policy**: pull from `nvcr.io` + the London Datastore must be reachable.

## Bottom line

The app is **done and strong on every criterion except the one that defines the event**: running
local on the Spark. Cloud NIM validated end-to-end. The remaining work is bring-up + a
3-minute rehearsed demo, not app building.
