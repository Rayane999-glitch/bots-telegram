# MCP Install: Slack

## What You'll Walk Away With

Claude Code connected to your Slack workspace. You'll be able to read messages, send updates, and search conversations — all from your terminal. No more switching tabs to check Slack.

---

## What This Connection Lets Claude Do

- **Read channel messages** — "What did the team say in #marketing today?" Claude pulls the latest messages without you opening Slack.
- **Send messages to channels** — "Post a status update in #client-updates that the new ads are live." Claude writes and sends it.
- **Search across your workspace** — "Find every message about the landing page redesign." Claude searches all channels you've given it access to.
- **Monitor client channels** — If you run an agency or have team channels per client, Claude can check in on conversations and summarize what you missed.

**Real examples:**
- A gym owner asks Claude to post the weekly class schedule in #announcements every Monday
- A coach checks what their VA said in #content-calendar while they were on calls all day
- A real estate agent searches Slack for "the listing on Oak Street" to find the conversation with their photographer

---

## How to Install It

Open Claude Code and say:

```
Install the Slack MCP server. Here's my config:
```

Then paste the contents of `config.json` (attached to this lesson) with your Bot Token filled in.

Claude will install and register the server automatically.

**To get your Bot Token:**
1. Go to [api.slack.com/apps](https://api.slack.com/apps) and click **Create New App** → **From scratch**
2. Name it "Claude Code" and pick your workspace
3. Go to **OAuth & Permissions** → add these Bot Token Scopes: `channels:read`, `channels:history`, `chat:write`, `users:read`, `groups:read`, `groups:history`, `im:read`, `im:history`
4. Click **Install to Workspace** and authorize
5. Copy the **Bot User OAuth Token** (starts with `xoxb-`)
6. In any Slack channel you want Claude to access, type `/invite @Claude Code`

---

## How to Verify It Works

After installing, ask Claude:

```
List all the channels in my Slack workspace.
```

If you see your channels listed, you're good. If it errors, check the Stuck? section below.

---

## Key Takeaway

Slack MCP turns Claude into a team member that can read and send messages on your behalf. Best for agency owners, teams, and anyone who lives in Slack but doesn't want to context-switch every 5 minutes.

---

## Stuck?

**"Authentication failed" or "invalid token"**
Make sure you copied the full Bot User OAuth Token (starts with `xoxb-`). The token from the "OAuth Tokens" page, not the signing secret.

**"Channel not found"**
Claude can only see channels the bot has been invited to. Go to the channel in Slack and type `/invite @Claude Code`.

**"Missing scope"**
Go back to your Slack app → OAuth & Permissions → make sure all 8 scopes listed above are added. Then reinstall the app to your workspace.

---

## Download

**One file included with this lesson:**

1. **`config.json`** — The MCP server configuration
   Add to your project's `.mcp.json` or `~/.claude.json` (global)
