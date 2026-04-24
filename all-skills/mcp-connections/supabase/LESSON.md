# MCP Install: Supabase

## What You'll Walk Away With

Claude Code connected to your Supabase database. You'll be able to query data, create tables, run migrations, and manage your entire backend — all from plain English in the terminal.

---

## What This Connection Lets Claude Do

- **Query your database** — "Show me all customers who signed up this week." Claude writes and runs the SQL for you.
- **Create and modify tables** — "Add a 'referral_source' column to the customers table." Claude handles the migration.
- **Build dashboards from your data** — "What are my top 10 best-selling products this month?" Claude queries the data and presents it.
- **Manage edge functions** — Deploy serverless functions, check logs, debug issues — all through conversation.

**Real examples:**
- A gym owner asks "How many new members joined in March?" and gets the answer instantly from their member database
- An ecommerce store owner says "Show me orders over $500 that haven't shipped yet" and Claude pulls the exact records
- A coach asks Claude to create a new table for tracking client progress notes with the right columns and types

---

## How to Install It

Open Claude Code and say:

```
Install the Supabase MCP server. Here's my config:
```

Then paste the contents of `config.json` (attached to this lesson) with your project URL and service role key filled in.

Claude will install and register the server automatically.

**To get your credentials:**
1. Go to [supabase.com/dashboard](https://supabase.com/dashboard) and open your project
2. Click **Settings** (gear icon) → **API**
3. Copy your **Project URL** (looks like `https://abcdefgh.supabase.co`)
4. Copy your **service_role key** (the long one under "Project API keys" — NOT the anon key)

**Important:** The service role key bypasses Row Level Security. This is what you want for Claude (it needs full access to help you), but never expose this key publicly.

---

## How to Verify It Works

After installing, ask Claude:

```
List all the tables in my Supabase database.
```

If you see your tables listed, you're connected. If it errors, check the Stuck? section below.

---

## Key Takeaway

Supabase MCP gives Claude direct access to your database. Instead of writing SQL yourself or clicking through the Supabase dashboard, you just describe what you want in plain English. This is the backbone for any skill that needs to store or retrieve data.

---

## Stuck?

**"Connection refused" or "invalid URL"**
Double-check your Project URL. It should be `https://[your-project-id].supabase.co` — no trailing slash, no `/rest/v1` at the end.

**"Invalid API key"**
Make sure you're using the **service_role** key, not the **anon** key. The service_role key is longer and starts differently. Find it in Settings → API.

**"Permission denied"**
If you're using the anon key instead of service_role, you'll hit Row Level Security restrictions. Switch to the service_role key.

**"Project paused"**
Free-tier Supabase projects pause after 1 week of inactivity. Go to the dashboard and click "Restore" to unpause it.

---

## Download

**One file included with this lesson:**

1. **`config.json`** — The MCP server configuration
   Add to your project's `.mcp.json` or `~/.claude.json` (global)
