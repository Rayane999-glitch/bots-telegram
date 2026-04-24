# Connect n8n

## What You Walk Away With

Claude can see, build, edit, and run your n8n workflows — directly from the terminal. No clicking through the n8n UI, no manual node wiring. Tell Claude what you want automated and it builds the workflow for you.

---

## What This Connection Lets Claude Do

- **List your workflows** — "Show me all my active n8n workflows."
- **Build new workflows** — "Create an n8n workflow that triggers every morning at 8am, pulls my latest Instagram stats from the API, and saves them to Airtable."
- **Edit existing workflows** — "Add an error notification node to my email triage workflow. If Gmail fails, send me a Slack message."
- **Run workflows on demand** — "Test my content pipeline workflow. Run it once and show me the output."

This is the automation engine. If you're a gym owner, Claude can build a workflow that auto-sends a welcome email when someone fills out your lead form. If you're a coach, it can build a workflow that posts your content to 3 platforms at once. If you're an ecommerce store, it can build a workflow that tracks inventory and alerts you when stock is low.

---

## How to Install It

**Step 1: Get your n8n API key**

In your n8n instance, go to **Settings > API** and create a new API key.

- If you're on n8n Cloud: Go to your-instance.app.n8n.cloud, click your profile icon, Settings, API
- If you're self-hosting: Same path, just your custom URL

Copy the API key.

**Step 2: Give it to Claude**

Open Claude Code and say:

```
Install the n8n MCP server. Here's the config — add it to my MCP settings.
```

Then paste the contents of the `config.json` file included with this lesson. Replace:
- `YOUR_N8N_INSTANCE_URL` with your actual n8n URL (e.g., `https://yourname.app.n8n.cloud`)
- `YOUR_N8N_API_KEY` with the API key you just copied

Restart Claude Code and the connection is live.

---

## How to Verify It Works

After restarting Claude Code, ask:

```
List all my n8n workflows. Show which ones are active.
```

If Claude returns your workflows with names and active/inactive status — you're connected.

---

## Key Takeaway

n8n MCP turns Claude into your automation builder. Instead of dragging nodes in a visual editor, you describe what you want in plain English and Claude builds it. This is the backbone for skills like `/manage-email` (Gmail webhooks), `/morning` (daily briefing), and any custom automation you want to create. Once connected, Claude can also debug and fix broken workflows — just point it at the error.

---

## Stuck?

**"Connection refused" or "Cannot reach n8n"**
Make sure your n8n instance URL is correct and includes `https://`. If you're self-hosting, check that the instance is running and accessible from your machine.

**"Unauthorized"**
Your API key might be wrong or expired. Go back to n8n Settings > API and create a fresh key.

**"Workflow not found"**
Double-check the workflow ID. Ask Claude to "list all workflows" first, then reference the one you want by name or ID.

**"Execution failed"**
This usually means the workflow itself has an error (missing credentials, bad node config), not the MCP connection. Ask Claude to "show me the last execution error for [workflow name]" to diagnose.
