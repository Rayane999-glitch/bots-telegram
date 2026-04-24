# Connect GitHub

## What You Walk Away With

Claude can access your GitHub repos — read code, create issues, open pull requests, and manage branches. If you build software, websites, or automations that live in GitHub, this connection lets Claude work with your code directly.

---

## What This Connection Lets Claude Do

- **Browse your repos** — "Show me all my GitHub repositories. Which ones were updated this week?"
- **Create issues** — "Create a GitHub issue on the client-app repo: 'Fix mobile nav bug on iOS Safari.'"
- **Open pull requests** — "Open a PR from the feature branch to main with a summary of what changed."
- **Read code** — "Show me the contents of server.py in the n8n-workflows repo."

This is especially useful if you're building apps for clients, managing open-source projects, or collaborating with a developer. Claude can create issues, review PRs, and navigate code — all from your terminal.

---

## How to Install It

**Step 1: Create a Personal Access Token**

Go to [github.com/settings/tokens](https://github.com/settings/tokens) and click "Generate new token" (use the fine-grained tokens option for better security).

- **Name:** Claude Code
- **Expiration:** 90 days (or longer if you prefer)
- **Repository access:** Select the repos you want Claude to access (or "All repositories")
- **Permissions:** At minimum, enable:
  - Contents: Read and write
  - Issues: Read and write
  - Pull requests: Read and write

Copy the token. It starts with `github_pat_`.

**Step 2: Give it to Claude**

Open Claude Code and say:

```
Install the GitHub MCP server. Here's the config — add it to my MCP settings.
```

Then paste the contents of the `config.json` file included with this lesson. Replace `YOUR_GITHUB_PERSONAL_ACCESS_TOKEN` with the token you just copied.

Restart Claude Code and the connection is live.

---

## How to Verify It Works

After restarting Claude Code, ask:

```
List my GitHub repositories. Show me the 5 most recently updated.
```

If Claude returns your actual repos with names and last-updated dates — you're connected.

---

## Key Takeaway

GitHub MCP gives Claude direct access to your repositories. It can read files, create issues, open PRs, and manage branches. If you have a developer on your team, this lets Claude create issues from conversations ("make a bug report for that thing we just discussed") without anyone switching context.

---

## Stuck?

**"Bad credentials" or "Unauthorized"**
Make sure you copied the full token (starts with `github_pat_`). If you're using a classic token instead of fine-grained, it starts with `ghp_`. Both work.

**"Repository not found"**
Your token might not have access to that repo. Edit the token at github.com/settings/tokens and add the repository to the access list.

**"Can't create issues/PRs"**
Check that your token has Issues and Pull Requests write permissions. Read-only tokens can browse but not create.

**"Rate limit exceeded"**
GitHub has API rate limits (5,000 requests/hour for authenticated users). This is rarely an issue for normal use. If you hit it, wait an hour.
