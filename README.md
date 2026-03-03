# Upwork Hunter 🏹

Automatically find and get notified about new Upwork projects matching your keywords. Never miss another opportunity.

## Features

- **Real-time monitoring** - Checks Upwork every 5 minutes (configurable)
- **Smart filtering** - Relevance scoring and budget filters
- **Multiple notifications** - Email, webhook (Slack/Discord), console
- **Duplicate detection** - Tracks seen jobs to avoid spam
- **Keyword matching** - Multiple search terms with relevance scoring

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Basic usage
python upwork_hunter.py --keywords "python automation" --email you@email.com

# Setup configuration file
python upwork_hunter.py --setup

# Run continuously 
python upwork_hunter.py --config config.json --continuous
```

## Configuration

Create `upwork_config.json`:

```json
{
  "keywords": ["python", "automation", "scraping"],
  "email": {
    "enabled": true,
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "username": "your@gmail.com",
    "password": "your-app-password",
    "from_email": "your@gmail.com",
    "to_email": "your@gmail.com"
  },
  "filters": {
    "min_budget": 100,
    "exclude_words": ["wordpress", "content writing"]
  },
  "check_interval": 300
}
```

## Use Cases

- **Freelancers** - First to apply to relevant projects
- **Agencies** - Monitor opportunities for your services
- **Market research** - Track demand for specific skills

## How It Works

1. Searches Upwork RSS feeds for your keywords
2. Calculates relevance scores based on keyword matches
3. Filters out jobs you've already seen
4. Sends notifications for new matches
5. Stores job history in SQLite database

Perfect for staying ahead of the competition. 🤙