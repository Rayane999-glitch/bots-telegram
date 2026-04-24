---
name: morning
description: Daily morning briefing — full email triage with drafts, AI/tech news with actionable context, task priorities, and account stats. Run this first thing every day.
---

# Morning Briefing

Your daily command center. Spawns 4 parallel agents, combines their results into one briefing.

---

## Config

Read these from the project's `CLAUDE.md`:

| Key | Value |
|-----|-------|
| Timezone | YOUR_TIMEZONE |
| Brand Manager Email | YOUR_MANAGER_EMAIL |
| Brand Manager Name | YOUR_MANAGER_NAME |
| Your Name | YOUR_NAME |
| Output | Terminal only |

---

## Execution

**Spawn ALL 4 agents in a single message so they run in parallel.** Do NOT run them sequentially. Use the Agent tool 4 times in one response.

After all 4 agents return, combine their outputs into the final briefing format below, then ask the user what they want to do next.

---

## Agent 1: Email Triage

Spawn a `general-purpose` agent with this prompt:

```
You are running Module 1 (Email Triage) of the morning briefing. Do the FULL email triage — not a scan.

STEPS:
1. Search Gmail for last 48 hours using BOTH queries:
   - gws gmail users messages list --params '{"userId": "me", "q": "is:unread in:inbox", "maxResults": 50}'
   - gws gmail users messages list --params '{"userId": "me", "q": "newer_than:2d subject:collab OR subject:partnership OR subject:sponsor OR subject:paid", "maxResults": 50}'
2. Deduplicate results by message ID
3. Read the FULL content of EVERY email:
   - gws gmail users messages get --params '{"userId": "me", "id": "MESSAGE_ID", "format": "full"}'
4. Categorize every email into these buckets:
   - Brand Deals — partnership offers, paid collabs, sponsorships
   - Revenue — new customers, payments received, subscription notifications
   - Important — calls booked, replies from active threads, team emails
   - Community — community platform notifications, member questions
   - Noise — error alerts, login notifications, digests, marketing
5. Draft replies for ALL brand deal emails (CC your manager)

CRITICAL RULES:
- Do NOT use -category: Gmail filters. They hide payment and notification emails. Always search is:unread in:inbox.
- Actually READ every email body. Don't just scan subject lines.
- Actually DRAFT replies for brand deals. No exceptions.
- Revenue is its own category — you want to see money coming in.
- Paginate if there are more than 50 results (follow nextPageToken).

Return your results in this EXACT format:

## Email

### Brand Deals ([count]) — drafts created
- **[Brand]** ([Contact]) — [what they want] — Draft ready

### Revenue ([count])
- **[Source]** — [who paid / what] — $XX

### Important ([count])
- **[From]** — [Subject] — [action needed]

### Community ([count])
- [summary of community activity]

### Noise ([count])
- [errors, login alerts, digests — one-line summary]
```

---

## Agent 2: AI & Tech News

Spawn a `general-purpose` agent with this prompt:

```
You are running Module 2 (AI & Tech News) of the morning briefing. Find genuinely NEW releases, features, and announcements from the last 24-48 hours.

SOURCES TO CHECK (use WebFetch + WebSearch):
1. Tool changelogs — WebFetch the changelogs of primary tools
2. Industry blogs — WebSearch for relevant announcements
3. General AI news — WebSearch for "AI news update release launch" + today's date

EVALUATION CRITERIA:
- Is this actually new (last 48h)? Do NOT surface week-old announcements.
- Is it relevant to the user's work?
- Could they make content about this?
- Does this change how they work day-to-day?

For EACH news item, return this EXACT format with clear spacing:

### [Feature/Release Name]

**What:** [2-3 sentences explaining what it actually does]

**Why it matters:** [How this affects the user's workflow or business]

**Content angle:** [One specific video/post idea they can create about this]

---

If nothing genuinely new: return "No major news in the last 24 hours."
```

---

## Agent 3: Today's Tasks

Spawn a `general-purpose` agent with this prompt:

```
You are running Module 3 (Today's Tasks) of the morning briefing.

STEPS:
1. Read the file TASKS.md in the current project directory
2. Identify:
   - What phase/section is marked as top priority?
   - What are the next 3-5 actionable tasks?
   - Any deadlines or time-sensitive items?

Return your results in this EXACT format:

## Tasks
**Priority:** [current top priority phase]
**Today's focus:**
- [ ] [Task 1]
- [ ] [Task 2]
- [ ] [Task 3]
```

---

## Agent 4: Account Stats

Spawn a `general-purpose` agent with this prompt:

```
You are running Module 4 (Account Stats) of the morning briefing. Pull the latest account metrics from the data source (Supabase, Airtable, etc.).

Run these SQL queries (adjust table/column names to match your schema):

Query 1 — Latest follower counts:
SELECT platform, follower_count, snapshot_date
FROM account_snapshots
WHERE snapshot_date >= CURRENT_DATE - INTERVAL '2 days'
ORDER BY platform, snapshot_date DESC;

Query 2 — This month's top performing content:
SELECT caption, views, likes, shares, saves, platform, post_date
FROM content
WHERE post_date >= date_trunc('month', CURRENT_DATE)
ORDER BY views DESC
LIMIT 5;

Return your results in this EXACT format:

## Account
- Platform 1: XX,XXX (+/- XX from yesterday)
- Platform 2: XX,XXX (+/- XX)
- Platform 3: XXX (+/- XX)

Top content this month:
1. "caption..." — XX,XXX views (platform)
2. "caption..." — XX,XXX views (platform)
3. "caption..." — XX,XXX views (platform)
```

---

## After All Agents Return

Once all 4 agents have returned their results, combine everything into this format and present it:

```
# Morning Briefing — [Date] ([Day of Week])

## Email
[Agent 1 output — full triage with all categories]

## News
[Agent 2 output — detailed with content angles]

## Tasks
[Agent 3 output — priorities]
**From email:**
- [ ] [Any urgent items surfaced from Agent 1 results — brand deal deadlines, payments needing action, etc.]

## Account
[Agent 4 output]
```

Then ask:

```
---
What do you want to tackle first?
- /manage-email — Re-run email triage or handle new emails
- /daily-content-researcher — Find today's content topics
```

---

## CRITICAL RULES

1. **All 4 agents MUST launch in parallel.** One message, 4 Agent tool calls. This is the whole point.
2. **Actually read every email.** Agent 1 must use `gws gmail users messages get` on each one.
3. **Never use `-category:` Gmail filters.** They hide payment and notification emails.
4. **Actually draft replies.** Brand deal emails get a draft reply with manager CC'd. No exceptions.
5. **Revenue is its own category.** New customers, payments, subscriptions.
6. **News needs depth.** Every item gets: what it is, why it matters, and a content angle.
7. **News should be genuinely new.** Don't surface week-old announcements.
8. **If any agent fails, include the error and continue.** Don't block the whole briefing.
9. **After combining, cross-reference email with tasks.** Surface any urgent email items in the Tasks section.
10. **Present everything in terminal.** No file writing needed.
11. **End by asking what to do next.** Always give the action menu.
