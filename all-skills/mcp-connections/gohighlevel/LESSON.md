# MCP Install: GoHighLevel

## What You'll Walk Away With

Claude Code connected to your GoHighLevel CRM. You'll be able to manage contacts, check pipelines, view opportunities, and run your CRM — all from the terminal without logging into GHL.

---

## What This Connection Lets Claude Do

- **Search and manage contacts** — "Find all contacts tagged 'hot lead' that we haven't followed up with." Claude queries your CRM instantly.
- **Check pipeline status** — "How many deals are in the 'proposal sent' stage?" Claude pulls live pipeline data.
- **Create and update contacts** — "Add this new lead: John Smith, john@example.com, interested in the premium package." Claude creates the record.
- **Pull opportunity data** — "Show me all open opportunities worth over $5,000." Claude filters and displays your deals.

**Real examples:**
- A gym owner asks "How many trial members haven't converted to paid this month?" and gets the answer from their GHL pipeline
- A real estate agent says "Show me all my seller leads from last week" and Claude pulls them from the CRM
- An agency owner asks "List all clients whose contracts expire in the next 30 days" and Claude searches through opportunities
- A coach says "Create a contact for this new discovery call signup" and Claude adds them with all the right tags

---

## How to Install It

Open Claude Code and say:

```
Install the GoHighLevel MCP server. Here's my config:
```

Then paste the contents of `config.json` (attached to this lesson) with your API key filled in.

Claude will install and register the server automatically.

**To get your API key:**
1. Log in to your GoHighLevel account
2. Go to **Settings** → **Business Profile** (or **Company** settings)
3. Scroll to **API Key** and click **Generate** (or copy your existing key)
4. If you're on the Agency plan, you can also generate keys per sub-account under **Sub-Accounts** → select account → **Settings** → **API Key**

**Note:** The API key gives access to the specific sub-account or location it was generated for. If you manage multiple businesses in GHL, you'll need the key for the one you want Claude to access.

---

## How to Verify It Works

After installing, ask Claude:

```
List recent contacts in my GoHighLevel account.
```

If you see contacts from your CRM, you're connected. If it errors, check the Stuck? section below.

---

## Key Takeaway

GoHighLevel MCP turns Claude into your CRM assistant. If your leads, clients, and pipeline live in GHL, Claude can search, create, and update records without you ever opening the dashboard. Essential for agency owners and anyone running their business on GoHighLevel.

---

## Stuck?

**"Invalid API key" or "unauthorized"**
Make sure you're using the API key from the correct sub-account/location. GHL keys are scoped to specific accounts — a key from one sub-account won't work for another.

**"No contacts found"**
If your account is new or empty, this is expected. Try creating a test contact first through the GHL dashboard, then ask Claude to find it.

**"Rate limited"**
GoHighLevel has API rate limits. If you're making lots of requests quickly, slow down. Claude will usually stay within limits for normal usage.

**"Endpoint not found"**
Make sure the base URL is set to `https://services.leadconnectorhq.com`. This is the correct API endpoint for GoHighLevel — not `app.gohighlevel.com`.

---

## Download

**One file included with this lesson:**

1. **`config.json`** — The MCP server configuration
   Add to your project's `.mcp.json` or `~/.claude.json` (global)
