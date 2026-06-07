# Ask London - 3-minute demo script

A minute-by-minute script for the hackathon video. It starts with the end in mind, keeps a real
user in front of us, explains the mosaic so an eight-year-old gets it, and sprinkles in a little
humour. NVIDIA Nemotron is the star. Total: 3:00.

## Before you record (2 minutes of setup)
- Run on **cloud NIM** (or the Spark): `NVIDIA_API_KEY=nvapi-...` in `.env`, then
  `.venv/bin/python -m streamlit run chat_app.py`.
- Run `ingest.py --fetch` that morning so the data is fresh; if the London Datastore is down, the
  bundled cache still gives you the sources, so the demo never dies on stage.
- Have `monitor.sh` (GPU telemetry) ready in a corner if you are on the Spark.

**Use these questions (validated, they work well):**
1. Cross-source: *"How does Camden's life expectancy compare, and what is the average median income across London boroughs?"*
2. Never-invent: *"What is the air quality in Camden?"* (not in our data - it should refuse, not bluff)
3. Exact ranking: *"Which borough is the least affordable?"*

**Avoid on camera:** "rank boroughs by deprivation" or "average deprivation score" - deprivation is
cited in text but not yet computable, so keep it out of the live compute moment.

---

## The script

### 0:00 - 0:20  Cold open: the end in mind
- **On screen:** the empty Ask London chat, clean and dark.
- **Say:** "Every Londoner has asked this: is my borough actually a good place to live? The honest
  answer is real, it is public, and it is buried across about thirteen hundred spreadsheets. Nobody
  has that kind of weekend."
- **Do:** type question #1, let the cited answer start to appear.
- **Say:** "Ask London answers in seconds, in plain English, with every number cited - and it never
  makes one up. That is the whole point. Here is how."

### 0:20 - 1:00  The mosaic, explained to an eight-year-old
- **Say:** "Simply: your borough's story is split up. Income is in one drawer, rent in another,
  health in a third. Ask London is the kid who runs round the house, grabs every piece, and lays
  them out as one picture. We call it the mosaic."
- **On screen:** the answer for question #1, then open the **Sources** panel; point at the
  `[Source ID]` tags next to each figure.
- **Say:** "Every line points back to exactly where it came from. It shows its working - like your
  maths teacher always wanted."

### 1:00 - 1:40  Never-invent, and the two lanes (the trust)
- **Say:** "Now the part we care about most. Watch what it does when I ask for something we do not have."
- **Do:** ask question #2 (air quality). It declines.
- **Say:** "It says 'I do not have that' instead of bluffing. An AI that admits when it does not know.
  Revolutionary."
- **Say:** "Under the hood there are two lanes: one looks facts up and cites them, the other writes
  real SQL to do the maths and shows you the query. The model picks the right lane for the question."

### 1:40 - 2:20  NVIDIA, and voice
- **Say:** "All of it runs on **NVIDIA Nemotron**, served through **NIM**, with NeMo Retriever doing
  the search. Cloud today - and fully local on an **NVIDIA DGX Spark**, which means a council's
  residents' data never has to leave the building."
- **Do:** switch to voice. Speak question #3 ("least affordable borough"). Let it answer **out loud**.
- **On screen:** the exact ranking, straight from the civic graph.
- **Say:** "Ask it out loud, hear it answer back - in a voice that suits who is asking."

### 2:20 - 3:00  Close: back to the user, and the team
- **Say:** "Better information, more choices, and the deciding stays human. The machine just holds the
  pieces so a person can see enough to choose well."
- **Say:** "We built this greenfield, this weekend, as a small team that likes the work - so the next
  builders can pull it, take it apart, and learn from it."
- **On screen:** the cited answer on one side, the repo on the other.
- **Say:** "Ask London. A city you can actually ask. By their fruits."

---

## Backups (because something always breaks on stage)
- Cloud NIM is the instant fallback if the Spark misbehaves: flip `NIM_BASE_URL` in `.env`.
- If voice/the key is not ready, the typed flow carries the whole demo.
- Have the three questions above already typed in a notes file to paste, in case nerves hit.
