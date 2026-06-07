# Ask London - the value, in plain words

For business readers. The technical version is [ARCHITECTURE.md](ARCHITECTURE.md).

## The value to the user
London's facts are real but scattered across thousands of spreadsheets, so almost nobody can put
them together. **Ask London does the putting-together.** You ask a question (you can speak it), and
it grabs the right facts, joins them up, and explains the answer in plain English - and it **shows
you where every number came from**, so you can trust it. It never makes a number up; if it does not
have the answer, it says so.

Who it helps:
- **A resident** - "Can I afford to live in this borough, and is it a healthy place?"
- **A council or charity** - "Which boroughs are falling behind, and on what?"
- **An analyst or CFO** - "Rank the boroughs by income, and how does that line up with deprivation?"

What used to take half a day of spreadsheet work takes seconds, cited.

## The helpers inside (simple)
| Helper | What it does | Value it adds |
|---|---|---|
| **The Explainer** *(Nemotron)* | understands the question, writes the answer | a clear, trustworthy story, not a pile of numbers |
| **The Finder** *(NVIDIA embeddings)* | finds the matching facts fast | the right facts, every time |
| **The Connector** *(the graph)* | joins facts about the same borough | answers across topics ("rich here, but healthy?") |
| **The Calculator** *(SQL)* | exact sums and rankings | the maths is always right |
| **The Engine Room** *(NIM on a DGX Spark)* | runs it all on one private box | safe, fast, works with no internet |

## The map: code -> tech -> business -> user value
```
CODE                       TECH DOC                BUSINESS                USER VALUE
agent.py (the agent)   ->  two-lane reasoning   -> "it decides and        -> a clear, spoken,
retrieval.py + graph   ->  cited RAG + graph        explains, and cites"      trustworthy answer
sql_lane.py            ->  text-to-SQL          -> "exact figures"        -> numbers you can rely on
connector/economy.py   ->  open-data ingest     -> "real London data"     -> grounded in the facts
nim_stack / Spark      ->  NIM, local-first     -> "private, on our box"  -> nothing leaves the room
```

## One sentence
> Ask London turns London's scattered open data into clear, spoken, cited answers - powered by
> NVIDIA Nemotron doing both the thinking and the finding, running privately on one NVIDIA box.
