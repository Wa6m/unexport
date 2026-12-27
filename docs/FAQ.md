# FAQ & Troubleshooting

Answers for common real-world export quirks, verified against the current CLI and extractors.

## My export zip has an extra top-level folder or localized file names

`unexport detect` and `unexport convert` unpack `.zip` archives into a temporary directory and check the root plus the first two nested directory levels (`_candidate_paths()` in `unexport/core.py`). A single extra wrapper folder inside the zip usually works automatically.

If an archive nests files deeper than two levels, unzip it first and pass the inner folder containing the export file directly, or pass `-e <extractor>` to force a specific extractor:

```bash
unexport detect path/to/inner-folder
unexport convert path/to/inner-folder -e chatgpt -o my-data
```

Most extractors match canonical English filenames (for example `conversations.json`, `result.json`, `Timeline.json`, `watch-history.json`, `activities.csv`, or `your_instagram_activity/messages/inbox/*/message_*.json`). For WhatsApp `.txt` exports, the detector checks the message line timestamps rather than the filename, and strips `WhatsApp Chat`, `Chat`, or `Chat with` prefixes when deriving the title. If your export uses localized filenames that are not recognized, pass the specific file or open an issue with a scrubbed sample so the extractor's pattern can be broadened.

## WhatsApp

### Android vs. iOS `.txt` formats

The WhatsApp extractor (`unexport/extractors/whatsapp.py`) matches both common layouts with a single line pattern:

- Android style: `DD/MM/YYYY, HH:MM - Sender: message`
- iOS style: `[DD/MM/YY, HH:MM:SS] Sender: message`

It tries `%d/%m/%Y`, `%d/%m/%y`, `%m/%d/%Y`, and `%m/%d/%y` with either `HH:MM:SS` or `HH:MM`. Multi-line messages are appended to the previous message, and lines without a `Sender: ` prefix are recorded as system messages.

Detection requires a `.txt` file where at least 2 of the first 60 lines match the timestamp pattern, and the first 20,000 characters contain `" - "`, `"] "`, or a left-to-right mark (`\u200e`).

### "Without media" vs. with media

Use **Export chat → Without media**. You only need the `.txt` file. If you already exported with media in a zip or folder, the extractor only reads `.txt` files and ignores media attachments.

### Invisible direction marks and emojis

WhatsApp exports often include Unicode direction/control marks such as `\u200e`, `\u200f`, and `\u202a`–`\u202e`. Before parsing, `_emoji_clean()` strips those marks so sender names and text stay clean while keeping regular emojis intact.

## ChatGPT

### `conversations.json` is very large

The ChatGPT extractor (`unexport/extractors/chatgpt.py`) loads `conversations.json` into memory with `json.loads()` (`read_json()` in `unexport/extractors/base.py`). Very large exports can take extra time and RAM, and it is normal for there to be no progress output while parsing. Use `--dry-run` first if you want to verify detection and item count before writing Markdown files:

```bash
unexport convert path/to/conversations.json --dry-run
```

### Branches and edited messages

ChatGPT stores each conversation as a node tree (`mapping`) with a `current_node` pointer. `_linearize()` walks backward from `current_node` to the root and reverses the chain, so the output reflects the active branch only. Earlier edits or alternative branches are not included. If `current_node` is missing from `mapping`, it falls back to the last key in `mapping`.

## Instagram

### Multi-part threads (`message_1.json`, `message_2.json`, …)

Instagram splits long DM threads across numbered files in the same inbox folder (`your_instagram_activity/messages/inbox/<name>/message_*.json` or `messages/inbox/<name>/message_*.json`). The extractor groups all matching `message_*.json` files by parent folder and combines them into a single Markdown conversation.

### Garbled text (mojibake)

Instagram JSON exports famously store UTF-8 text mis-encoded as Latin-1 (for example, accented characters or emojis appearing as sequences like `Ã©`). `_decode()` attempts `value.encode("latin-1").decode("utf-8")` on participant names, sender names, and message content, falling back to the original string if the text is already clean UTF-8.

Note: attachment files themselves are not copied; the extractor notes counts such as `*(1 photo(s))*`, `*(1 video(s))*`, `*(1 audio)*`, and shared link URLs.

## Installation & running

`unexport` uses only the Python 3.10+ standard library (zero runtime dependencies).

### Install with `pipx` (recommended)

```bash
pipx install unexport
```

### Run from source

```bash
git clone https://github.com/Wa6m/unexport && cd unexport
pip install -e ".[dev]"
unexport list
```

You can also run it as a module without installing entry points:

```bash
python3 -m unexport list
```

### Windows

Use `py` (the Python Launcher) if `python3` is not on your `PATH`, and prefer PowerShell or Windows Terminal (UTF-8):

```powershell
pipx install unexport
unexport convert "$HOME\Downloads\whatsapp-chat.zip" -o my-data
```

Or from a source checkout:

```powershell
py -m pip install -e ".[dev]"
py -m unexport list
```

## Can I commit my own export as a test fixture?

Never commit real personal data. Test fixtures must use fake or scrubbed data only. Run `unexport anonymize` before copying a sample into `tests/fixtures/<app>/`:

```bash
unexport anonymize path/to/export.txt -o tests/fixtures/<app>/
```

`anonymize` replaces emails (`<email>`), IPv4 addresses (`<ip>`), international phone numbers (`<phone>`), 13–19 digit card-like numbers (`<number>`), 28+ character token-like strings (`<token>`), and `@handle` mentions (`@<handle>`). Always review the scrubbed file manually—names, street addresses, and private message text are not automatically redacted.

## Where does the output go, and how do I reset it?

By default, `unexport convert` writes to `./unexported` (override with `-o <DIR>` / `--output <DIR>`):

```text
unexported/
├── README.md        # index grouped by extractor, newest first
├── manifest.jsonl   # one JSON line per converted item
└── <extractor>/
    └── <slug>.md    # item with JSON-encoded YAML frontmatter
```

Each run overwrites `README.md`, `manifest.jsonl`, and any `<extractor>/<slug>.md` files with the same slug, while leaving unrelated files in that directory untouched. To start completely clean, delete the output directory and run `unexport convert` again:

```bash
rm -rf unexported
unexport convert <path> -o unexported
```
