# Content Generation Tool

A local Python tool that reads Google Alert emails from Gmail, scores and ranks stories, suggests writing topics, and generates content drafts using your choice of LLM.

## How It Works

1. Connects to your Gmail via the Gmail API
2. Reads unread Google Alert digest emails from a configured label
3. Extracts individual stories (headline, snippet, source URL)
4. Scores stories by **recency** and **keyword match**, drops anything older than the cutoff
5. Presents the top suggestions and saves them to a markdown file
6. You pick which topics to draft and choose a format (blog post, LinkedIn post, Twitter thread)
7. Generates full drafts via your configured LLM and saves them as markdown files

## Setup

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Up Gmail API Credentials

You need a Google Cloud project with the Gmail API enabled:

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select an existing one)
3. Go to **APIs & Services > Library**, search for **Gmail API**, and click **Enable**
4. Go to **APIs & Services > Credentials**
5. Click **Create Credentials > OAuth client ID**
6. Choose **Desktop app** as the application type
7. Download the JSON file and save it as `credentials.json` in this project's root directory

On first run, a browser window will open asking you to authorize the app. After authorization, a `token.json` file is created automatically for future runs.

### 3. Set Up Google Alerts

Make sure you have [Google Alerts](https://www.google.com/alerts) configured to send digest emails to your Gmail. Optionally, create a Gmail filter to label these emails (e.g., "Google Alerts") — then set that label in `config.yaml`.

### 4. Configure the LLM Provider

Edit `config.yaml` and set `llm_provider` to one of:

| Provider | `llm_provider` | API Key Env Var | Notes |
|----------|----------------|-----------------|-------|
| Gemini   | `gemini`       | `GEMINI_API_KEY` | Free tier: `gemini-2.0-flash`. Get a key at [AI Studio](https://aistudio.google.com/app/apikey) |
| Kimi     | `kimi`         | `KIMI_API_KEY`   | Model: `moonshot-v1-8k`. Get a key at [Moonshot](https://platform.moonshot.cn/) |
| Ollama   | `ollama`       | None needed      | Runs locally. Install [Ollama](https://ollama.ai), pull a model, and set `ollama_model` in config |

Set the API key as an environment variable:

```bash
# Linux/macOS
export GEMINI_API_KEY="your-key-here"

# Windows PowerShell
$env:GEMINI_API_KEY = "your-key-here"

# Windows CMD
set GEMINI_API_KEY=your-key-here
```

### 5. Edit config.yaml

Customize your settings:

```yaml
gmail_label: "Google Alerts"       # Gmail label to read from
recency_cutoff_hours: 48           # Drop stories older than this
max_suggestions: 8                 # How many top stories to show
keywords:                          # Stories matching more keywords score higher
  - "Claude"
  - "LLM"
  - "AI agent"
llm_provider: "gemini"             # gemini, kimi, or ollama
ollama_model: "llama3"             # Only used when provider is ollama
writing_persona: >                 # Used in every generation prompt
  You are a knowledgeable tech writer...
```

## Usage

```bash
python main.py
```

The tool will:

1. Fetch and parse unread Google Alert emails
2. Score stories and show you the top suggestions
3. Save suggestions to `output/suggestions-YYYY-MM-DD.md`
4. Prompt you to select topics (e.g., `1,3,5`)
5. Ask you to choose a format for each topic
6. Generate drafts and save them to `output/YYYY-MM-DD-title-slug.md`

## Output Files

All output goes to the `output/` directory:

- `suggestions-2026-02-16.md` — the ranked topic suggestions for the day
- `2026-02-16-new-claude-model-announced.md` — a generated content draft

Each draft file includes YAML front matter with the source URL and original headline for reference.

## Project Structure

```
content generation/
├── main.py              # Entry point — the interactive CLI
├── gmail_reader.py      # Gmail API auth + Google Alert email parser
├── scorer.py            # Recency + keyword scoring engine
├── llm_provider.py      # Unified LLM abstraction (Gemini/Kimi/Ollama)
├── config.yaml          # All configuration
├── requirements.txt     # Python dependencies
├── credentials.json     # Gmail OAuth client secrets (you provide this)
├── token.json           # Auto-generated after first Gmail auth
├── output/              # Generated suggestions and drafts
└── README.md
```

## Troubleshooting

- **"No unread Google Alert emails found"**: Check that the `gmail_label` in config matches your actual Gmail label, and that you have unread alert emails.
- **"GEMINI_API_KEY not set"**: Set the environment variable for your chosen provider before running.
- **Ollama connection refused**: Make sure Ollama is running (`ollama serve`) and you've pulled the model (`ollama pull llama3`).
- **Gmail auth fails**: Delete `token.json` and re-run to re-authorize.
