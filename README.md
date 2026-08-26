# Puritan Bible

A personal Bible reading app with highlights and notes, supporting multiple translations (KJV, NET).

## Features

- Multi-translation support (KJV via bible-api.com, NET via labs.bible.org)
- Per-user highlights and notes (translation-specific)
- User registration and authentication
- Dark-themed reading interface

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python server.py
```

The app runs on `http://127.0.0.1:8183` by default.

## Architecture

- **server.py** — Flask backend with SQLite storage (users, tokens, highlights, notes)
- **index.html** — Single-page frontend (HTML/CSS/JS)
- **headings.json** — Bible book/chapter headings shared across translations

## Deployment

Deployed at [bible.1031soft.com](https://bible.1031soft.com) via Caddy reverse proxy on port 8183.
