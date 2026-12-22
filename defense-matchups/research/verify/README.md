# Checking the play-caller research

Our four research agents couldn't open news pages, so every quote in
`research/playcallers_*.json` came from search-result text. This folder sends the
checking to tools from other companies, so their mistakes don't line up with ours.

| Tool | Job | Files to give it | Prompt |
|---|---|---|---|
| ChatGPT, agent mode | Open each page, confirm the quote word for word | `quotes_batch_1.csv` to `_3.csv`, one per chat | `prompt_quotes.md` |
| Gemini, Deep Research | Answer from scratch: who called this defense, each week | `blind_batch_1.csv` to `_4.csv`, one per chat | `prompt_blind.md` |
| ChatGPT, agent mode | The same blind batches, for a second independent answer | `blind_batch_1.csv` to `_4.csv` | `prompt_blind.md` |
| Grok | Search X for the disputed cases | none, the list is in the prompt | `prompt_grok.md` |

The blind batches never show our answer: 57 team-seasons where we think someone
other than the official coordinator called plays (or the caller changed mid-season),
mixed with 20 random "normal" team-seasons so the tool can't guess which are which.

## Steps

1. Paste the prompt, then attach or paste one batch file. One batch per chat keeps it
   from cutting corners.
2. Each tool answers with a CSV block. Save it as a file here, named after the
   tool and batch: `results_gemini_blind_1.csv`, `results_chatgpt_quotes_2.csv`,
   `results_grok.md`, and so on. Pasting the text into Claude Code is fine too.
3. Claude Code merges them into the records: a quote that checks out keeps its
   confidence, one that fails is fixed or dropped, and a blind answer that disagrees
   with ours is listed for you or Tommy to settle.

Eight quotes are on paywalled sites (Star Tribune, AJC, Buffalo News, Dallas News),
marked `paywalled=yes`. The agent will probably fail on those; skip them unless you
have access.
