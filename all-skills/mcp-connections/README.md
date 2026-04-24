# MCP Connections

Every MCP (Model Context Protocol) connection available to premium members. Each connection lets Claude Code talk directly to an external tool — your CRM, your database, your Slack, whatever. Install one, and Claude gets new superpowers.

Each folder contains:
- `LESSON.md` — The Skool lesson page (what it does, how to install, how to verify)
- `config.json` — The MCP server config (paste into your `.mcp.json` with your API keys)

---

## Available Connections (12 total)

### Tier 1 — Core (Start Here)

| Connection | What It Does | Skills It Unlocks |
|------------|-------------|-------------------|
| [Gmail](gmail/) | Read email, search inbox, draft replies from the terminal | `/manage-email`, `/morning` (email triage module) |
| [Airtable](airtable/) | Read, write, and search your Airtable bases — CRM, tasks, pipelines | `/respond-to-leads`, `/onboard`, task management, any data-driven skill |
| [Google Calendar](google-calendar/) | View schedule, create events, find free time, manage calendar | `/morning` (scheduling context), meeting prep |

### Tier 2 — Build & Automate

| Connection | What It Does | Skills It Unlocks |
|------------|-------------|-------------------|
| [n8n](n8n/) | See, build, edit, and run n8n workflows from the terminal | `/n8n`, any automation skill |
| [GitHub](github/) | Access repos, create issues, open PRs, manage branches | `/claude-api`, code skills, deployment workflows |
| [Meta Ads](meta-ads/) | Manage Facebook/Instagram ad campaigns — performance, budgets, targeting | `/launch-ads`, `/ad-brief`, full ad agency pipeline |
| [Notion](notion/) | Search, read, and navigate your Notion workspace | SOP reference, meeting notes, project docs |

### Tier 3 — Power Tools

| Connection | What It Does | Skills It Unlocks |
|------------|-------------|-------------------|
| [Slack](slack/) | Read messages, send updates, search conversations across your workspace | Team communication, client channel monitoring, automated status updates |
| [Supabase](supabase/) | Query your database, create tables, run migrations, manage edge functions | `/morning` (account stats), `/content-analyst` (performance data), any skill that stores or reads data |
| [Apify](apify/) | Scrape any website — social media, reviews, listings, product data | `/competitor-analyst`, `/scrape-ads`, `/daily-content-researcher`, `/youtube-competitor-analysis` |
| [Google Drive](google-drive/) | Search files, read documents, browse folders in your Google Drive | Document lookup, SOP reference, cross-referencing client files |
| [GoHighLevel](gohighlevel/) | Manage contacts, check pipelines, create/update CRM records | `/respond-to-leads`, `/onboard`, CRM management, pipeline tracking |

---

## Which MCPs Do I Need?

Start with what matches your tools. You don't need all of them — just the ones for services you actually use.

```
Do you use Gmail?
├── Yes → Install Gmail (Tier 1 — most people start here)
└── No → Skip it

Do you track things in Airtable?
├── Yes → Install Airtable (CRM, tasks, content pipeline)
└── No → Skip it

Do you use Google Calendar?
├── Yes → Install Google Calendar
└── No → Skip it

Do you build automations in n8n?
├── Yes → Install n8n
└── No → Skip it

Do you run Meta ads (Facebook/Instagram)?
├── Yes → Install Meta Ads
└── No → Skip it

Do you run ads or an agency?
├── Yes → Install Apify (competitor scraping) + GoHighLevel (if GHL is your CRM)
└── No → Skip both for now

Do you create content?
├── Yes → Install Apify (competitor research, social scraping)
└── No → Skip it

Do you store data in Supabase?
├── Yes → Install Supabase (required for data-driven skills)
└── No → Skip it (you can always add it later)

Do you use Slack for team/client communication?
├── Yes → Install Slack
└── No → Skip it

Are your business docs in Google Drive?
├── Yes → Install Google Drive
└── No → Skip it

Do you use Notion for docs/SOPs?
├── Yes → Install Notion
└── No → Skip it

Do you have code on GitHub?
├── Yes → Install GitHub
└── No → Skip it
```

**The "I just want content skills" starter pack:** Gmail + Apify

**The "I run an agency" starter pack:** Gmail + Airtable + Meta Ads + Apify + GoHighLevel

**The "solopreneur" starter pack:** Gmail + Google Calendar + Airtable

**The "I want everything" pack:** All 12

---

## How MCP Connections Work

An MCP server is a bridge between Claude Code and an external service. When you install one:

1. You add the config to your `.mcp.json` file (tells Claude where the server is and how to authenticate)
2. Claude Code starts the server in the background when you open a session
3. New tools become available — you can see them by asking Claude "what tools do you have?"
4. You use the tools naturally in conversation — "search my Slack for..." or "query my database for..."

You don't call the tools directly. Just talk to Claude like normal and it picks the right tool.

---

## Installing a Connection

For every connection in this library, the install process is the same:

1. **Get your API key/token** — instructions are in each LESSON.md
2. **Open Claude Code** and say: "Install this MCP server" then paste the `config.json` contents with your credentials filled in
3. **Verify** — ask the test question from the lesson to make sure it works

That's it. Claude handles the rest.

---

## Where Configs Live

| Scope | File | When to Use |
|-------|------|-------------|
| **This project only** | `.mcp.json` in your project root | When the MCP is specific to one project |
| **All projects** | `~/.claude.json` | When you want the MCP available everywhere |

Most people put connections in `~/.claude.json` (global) so they're always available.

---

## Troubleshooting

**"MCP server failed to start"**
Usually a bad API key or missing dependency. Check the Stuck? section in the specific connection's lesson.

**"Tool not found"**
Restart Claude Code after adding a new MCP server. Tools load on startup.

**"I installed it but Claude doesn't use it"**
Claude uses tools when relevant. Ask explicitly: "Using Slack, read the latest messages in #general." Once you've used it a few times, Claude learns when to reach for it automatically.

---

**12 MCP connections available — Last updated March 2026**
