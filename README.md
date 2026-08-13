# Daily Brief Agent

Reads your sources every morning, works out what's new, summarises it with a **local** language
model, and sends you a short brief on Telegram.

Running continuously since 30 July 2026: **1,953 items across 14 unbroken days, ~150/day, at
£0/day.** The summarisation runs on Ollama on the same machine, so there is no API bill.

```
feeds ──▶ dedupe (sqlite) ──▶ summarise (local LLM) ──▶ Telegram
```

## Why local

The obvious build calls a hosted model per item and costs a few pounds a day forever. This one
runs the model locally, so the only ongoing cost is electricity. For a personal brief that reads
150 items a day, that difference is the whole project.

## What it actually does

- **Fetches** RSS/Atom feeds and Hacker News, grouped into topics you define
- **Deduplicates** against a SQLite table of everything seen before, so you are never shown the
  same story twice — this is the part that makes a daily brief bearable
- **Summarises** only what's new, one line per item, with a short overall read at the end
- **Delivers** to Telegram directly, or posts to an n8n webhook if you'd rather route it
- **Speaks** the brief aloud via Piper, optionally

No third-party Python packages. Standard library only, so it runs anywhere Python does.

## Setup

```bash
git clone https://github.com/SPUK888/daily-brief-agent
cd daily-brief-agent
cp .env.example .env        # add your Telegram bot token and chat id
ollama pull llama3.1        # or any model you prefer
python daily_brief.py
```

Then schedule it. On Windows, Task Scheduler at a fixed time each morning; on Linux, cron:

```cron
0 7 * * *  cd /path/to/daily-brief-agent && python3 daily_brief.py
```

## Configuration

Edit `FEEDS` near the top of `daily_brief.py`. Each entry is a topic name and a list of feed
URLs — the topic name is what appears as a heading in your brief.

Credentials come from the environment, never the source:

| Variable | Purpose |
|---|---|
| `TG_BOT_TOKEN` | Telegram bot token from [@BotFather](https://t.me/botfather) |
| `TG_CHAT_ID` | your chat id |
| `OLLAMA_MODEL` | which local model to summarise with |
| `BART_N8N_WEBHOOK` | optional — post the brief to an n8n workflow instead |

## Notes from running it

- **Deduplication is the feature.** Without it you re-read yesterday's news every morning and
  stop opening the message within a week.
- **Feed quality decides everything.** A general feed will bury you in items that are irrelevant
  to your topic; measure what proportion of each source you actually care about and cut the ones
  that aren't earning their place.
- **A local 8B model is enough** for one-line summaries. Reasoning quality matters far less than
  reading everything reliably and for free.

MIT licensed — take it and point it at your own topics.
