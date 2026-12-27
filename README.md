# unexport

**Your data, out of the app's basement.** Turn data exports from any app into clean, searchable Markdown + JSON.

Every app lets you "download your data" and every app gives you an unsorted zip of proprietary JSON nobody can read. `unexport` reads those exports and gives you back real files: readable Markdown, consistent frontmatter, a searchable manifest. Everything runs locally. No account, no server, no upload.

I started this after downloading my own exports and realizing I had no way to actually read any of it. I didn't want a closed website to upload my chats to, so I wrote a handful of small extractors for the apps I use and wired them to one CLI, and contributors have been adding the rest. If your app isn't there, each one is one file — that's the whole point of the layout.

```bash
pipx install unexport     # or: pip install unexport
unexport convert ~/Downloads/whatsapp-chat.zip -o my-data
```

```
my-data/
├── README.md            # index of everything, grouped by app
├── manifest.jsonl       # one JSON record per item, for scripts
└── whatsapp/
    └── alice.md         # conversation, with frontmatter + quoted messages
```

## Supported today (14)

| App | What you get | Export to grab |
| --- | --- | --- |
| **Google Maps Timeline** | one `.md` per day with visits and activities | Takeout → Maps → `Timeline.json` or `location-history.json` |
| **WhatsApp** | one `.md` per chat, messages as quotes, participants | Export chat → Without media (`.txt`) |
| **ChatGPT** | one `.md` per conversation, user/assistant turns | Settings → Data controls → Export data → `conversations.json` |
| **Telegram** | one `.md` per chat/channel | Desktop → Export Telegram data → JSON → `result.json` |
| **Google Keep** | one `.md` per note, checklists as `- [ ]` | takeout.google.com → Keep → `Takeout/Keep/*.json` |
| **Instagram** | one `.md` per DM thread, photos/links noted | Accounts Center → Download your information → Messages (JSON) |
| **X / Twitter** | one `.md` per post, with metrics | Settings → Download an archive → `data/tweets.js` |
| **Kindle** | one `.md` per book with highlights, from CSV or `My Clippings.txt` | Manage Your Content and Devices → Request My Data |
| **Spotify** | one `.md` per month of streaming history | Account → Privacy → Download your data → `StreamingHistory_music_*.json` |
| **YouTube** | one `.md` digest per month of watch history | Takeout → YouTube and YouTube Music → JSON → `watch-history.json` |
| **Strava** | one `.md` per activity | Settings → My Account → Download your archive → `activities.csv` |
| **Goodreads** | one `.md` per book with rating, shelves, review, notes | My Books → Import/Export → `goodreads_library_export.csv` |
| **Reddit** | one `.md` per post and per comment | Settings → Request your data → `posts.csv`, `comments.csv` |
| **Trello** | one `.md` per card, with board, list, labels, due date, checklists, comments | Board → Menu → Export as JSON |

## Wanted — pick one and ship it

**Signal · Snapchat · Messenger · Viber · Line · WeChat · TikTok · Apple Health · Garmin · Fitbit · Pocket · Todoist · Joplin · Google Calendar · Gmail · Notion · Obsidian · Apple Notes · Google Tasks · Google Chat · Evernote · TickTick · Google Tasks · Uber · Steam · Discord · Slack · Teams · Bluesky · Pinterest · Twitch · Substack · Mastodon**

Missing yours? [Open an issue](https://github.com/Wa6m/unexport/issues) or, better, [add it yourself in an evening](docs/ADD_EXTRACTOR.md).

Not into parsers? There are also small CLI/docs issues labelled `good first issue`: `unexport stats`, `--format json`, `unexport search`, date filters, FAQ.

## How it works

- **One extractor per app.** Each one lives in `unexport/extractors/<app>.py`, is ~60 lines, and only does two things: `detect(path)` and `extract(path) -> Iterator[Item]`.
- **Inputs** can be a file, a folder, or the original `.zip` (auto-extracted to a temp dir).
- **Output** is uniform: `<out>/<app>/<slug>.md` with JSON frontmatter, plus `manifest.jsonl` and a `README.md` index.
- **Zero dependencies.** Pure Python 3.10+ stdlib. The files it writes are plain text — grep them, sync them, index them, keep them forever.
- **Scrub before you share.** `unexport anonymize file.txt` replaces emails, phone numbers, IPs, card-like numbers and long tokens so you can turn your own export into a safe test fixture.

## Commands

```bash
unexport list                          # available extractors
unexport detect <path>                 # which extractor recognises this export
unexport convert <path> [-o DIR]       # convert (file, folder or zip) to Markdown + JSON
unexport convert <path> --format json  # write files and print one JSON summary with manifest entries
unexport convert <path> --dry-run      # preview without writing
unexport anonymize <path> [-o OUT]     # scrub personal data from text files
unexport new-extractor <name>          # scaffold a new extractor (in a repo checkout)
```

## Add your app

Read [docs/ADD_EXTRACTOR.md](docs/ADD_EXTRACTOR.md). Short version:

```bash
git clone https://github.com/Wa6m/unexport && cd unexport
pip install -e ".[dev]"
unexport new-extractor signal          # creates scaffold + test + fixture dir
# fill in detect() and extract(), add a scrubbed fixture, then:
pytest
```

Open a PR. CI runs in under a minute. If it passes and the fixture is real, it gets merged.

## Contributors

Thanks to everyone who added an app:

<!-- CONTRIBUTORS:START -->
- [@Alitan999](https://github.com/Alitan999) — Google Maps Timeline, Kindle extractors
- [@noeljj77](https://github.com/noeljj77) — Goodreads, Reddit, YouTube, Trello, Strava extractors
- [@Mr-Neutr0n](https://github.com/Mr-Neutr0n) — Spotify extractor
<!-- CONTRIBUTORS:END -->

## License

MIT
