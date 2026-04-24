# MCP Install: Apify

## What You'll Walk Away With

Claude Code connected to Apify — the world's largest marketplace of web scrapers. You'll be able to scrape any website, extract data from social media, pull competitor info, and grab structured data from anywhere on the internet.

---

## What This Connection Lets Claude Do

- **Scrape social media profiles** — "Scrape the last 50 posts from this Instagram account." Claude finds the right Apify scraper and runs it.
- **Extract data from any website** — "Pull all the product listings from this competitor's website." Claude picks the best actor and returns structured data.
- **Research competitors at scale** — "Get the top 100 TikTok videos about fitness coaching." Claude runs the scraper and organizes the results.
- **Monitor websites for changes** — "Check if this page has been updated since last week." Claude fetches and compares.

**Real examples:**
- A gym owner scrapes competitor gyms' Google reviews to find what people complain about — then uses that in ad copy
- A real estate agent pulls all Zillow listings in a zip code to analyze pricing trends
- An ecommerce store owner scrapes Amazon product reviews for their niche to find gaps in the market
- A coach scrapes their competitor's social media to see what content gets the most engagement

---

## How to Install It

Open Claude Code and say:

```
Install the Apify MCP server. Here's my config:
```

Then paste the contents of `config.json` (attached to this lesson) with your Apify token filled in.

Claude will install and register the server automatically.

**To get your Apify token:**
1. Go to [console.apify.com](https://console.apify.com) and create a free account
2. Click your profile icon (top right) → **Settings**
3. Scroll to **API Token** and copy it
4. The free plan gives you $5/month of credits — enough for hundreds of small scrapes

---

## How to Verify It Works

After installing, ask Claude:

```
Search Apify for an Instagram scraper.
```

If Claude finds actors (scrapers) and shows you options, you're connected. If it errors, check the Stuck? section below.

---

## Key Takeaway

Apify MCP gives Claude access to thousands of pre-built web scrapers. Instead of writing code to scrape websites yourself, Claude picks the right tool from the marketplace and runs it. This powers the `/competitor-analyst`, `/scrape-ads`, and `/daily-content-researcher` skills.

---

## Stuck?

**"Invalid token" or "authentication failed"**
Make sure you copied the full API token from Apify Settings. It's a long string — don't accidentally cut it short.

**"Actor not found"**
Apify has thousands of actors. If Claude can't find one for your use case, try asking it to search with different keywords. Example: "search for a Facebook page scraper" instead of "scrape Facebook."

**"Out of credits"**
The free tier gives $5/month. If you run large scrapes (10,000+ results), you'll burn through credits fast. Start small — most scrapes of 50-100 items cost fractions of a cent.

**"Actor timed out"**
Large scrapes can take minutes. If Claude says the actor is still running, wait a bit and ask it to check the results again.

---

## Download

**One file included with this lesson:**

1. **`config.json`** — The MCP server configuration
   Add to your project's `.mcp.json` or `~/.claude.json` (global)
