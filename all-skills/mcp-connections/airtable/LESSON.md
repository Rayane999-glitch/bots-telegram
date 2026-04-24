# Connect Airtable

## What You Walk Away With

Claude can read, write, and search your Airtable bases. Your CRM, task board, content pipeline, client tracker — Claude can pull data from any of them and add new records without you opening a browser.

---

## What This Connection Lets Claude Do

- **Pull records** — "Show me all active clients from my CRM base."
- **Add new rows** — "Add a new lead to my pipeline: John Smith, gym owner, Austin TX, interested in Meta ads."
- **Update records** — "Change the status of the CoachIQ project to 'Onboarded'."
- **Search across bases** — "Find every task assigned to me that's due this week."

If you use Airtable as your business operating system (CRM, task board, content calendar, etc.), this connection is a must. Claude becomes a natural language interface for your entire database. Instead of clicking through views and filters, you just ask.

---

## How to Install It

**Step 1: Create your API token**

Go to [airtable.com/create/tokens](https://airtable.com/create/tokens) and click "Create token."

- **Name:** Claude Code (or whatever you want)
- **Scopes:** Check these three:
  - `data.records:read`
  - `data.records:write`
  - `schema.bases:read`
- **Access:** Select the specific bases you want Claude to see (or "All current and future bases" if you want full access)

Copy the token. It starts with `pat`.

**Step 2: Give it to Claude**

Open Claude Code and say:

```
Install the Airtable MCP server. Here's the config — add it to my MCP settings.
```

Then paste the contents of the `config.json` file included with this lesson. Replace `YOUR_AIRTABLE_PERSONAL_ACCESS_TOKEN` with the token you just copied.

Restart Claude Code and the connection is live.

---

## How to Verify It Works

After restarting Claude Code, ask:

```
List all my Airtable bases.
```

If Claude returns the names of your bases — you're connected. Then try pulling records from a specific table to confirm read access works.

---

## Key Takeaway

Airtable MCP gives Claude direct access to your bases. Read, write, search — all through natural language. This is the backbone for skills like `/manage-email` (which can log brand deals to your CRM), task management, and client tracking. The more you use Airtable as your business hub, the more powerful this connection gets.

---

## Stuck?

**"Unauthorized" or "Invalid token"**
Double-check that you copied the full token (starts with `pat`). Go back to airtable.com/create/tokens and verify the token exists and hasn't been revoked.

**"No bases found"**
Your token might not have access to any bases. Edit the token at airtable.com/create/tokens, scroll to the "Access" section, and add the bases you want Claude to see.

**"Can't write records"**
Make sure your token has the `data.records:write` scope. If you only gave it read access, edit the token and add the write scope.

**"Table not found"**
Claude needs the exact table name or ID. Ask Claude to "list all tables in [base name]" first, then reference the table by its exact name.
