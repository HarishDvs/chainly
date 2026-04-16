# CPPE Project — Website Automation Context

## Source
Based on YouTube video: https://www.youtube.com/watch?v=TZUTe7s11-I
Creator: Jack Roberts — sold tech startup (60k+ customers), runs AI automation business.

---

## Project Goal
Build an automated pipeline that takes a business URL as input and outputs a fully deployed, SEO-optimized, animated website — with minimal manual steps.

---

## The 5-Step Methodology (from video)

### Step 1 — Brand Extraction
- Tool: **Firecrawl** (firecrawl.dev) — scrape → markdown → branding
- Extracts: colors, logos, fonts, copy tone from any business website
- Has API — can be automated in Python

### Step 2 — Asset Generation (Images + Video)
- Use a prompt-builder skill/prompt to generate image prompts from brand data
- **Image gen:** Ideogram 2 / Kling 2 (transcript said "Nana Banana 2" — auto-caption garble)
  - Generate: hero image (assembled) + exploded version
  - Settings: 2K+, 16:9, clean white background, 4 iterations
- **Video gen:** Kling 3.0 / Hailuo — animate start frame → end frame (7 seconds)
  - Can be done via API instead of UI

### Step 3 — Website Build (Claude Code in IDE)
- IDE: Cursor / VS Code ("Anti-Gravity" in video)
- Skills used:
  - `asset-generation` — prompt builder for images
  - `scroll-stop-prompter` — interactive site build wizard
  - `3D website builder` — main builder skill
- Output: animated, mobile-responsive MVP HTML/CSS/JS site

### Step 4 — HTML Reference Technique
- Download competitor/client's existing HTML (via HTML extractor tool)
- Feed to Claude: replicate structure + inject new assets + add scroll animation
- Result: feels familiar to client, but enhanced

### Step 5 — Deploy + SEO + Analytics
- **GitHub + Vercel** connected via MCP (Model Context Protocol)
- Claude creates repo → pushes code → deploys → returns live URL
- **SEO skill:** generates About, Testimonials, Team pages with matching design
  - Adds: meta tags, OG tags, Twitter cards, JSON-LD, canonical URLs, internal linking
  - Produces HTML audit report with score + action plan
- **Analytics:** Vercel analytics snippet pasted into Claude → added to site automatically
- **Domain:** assigned directly in Vercel dashboard

---

## Key Prompts

### Website from HTML reference
```
I've just downloaded the HTML from the original website. I would like to use 
that HTML to recreate it with the new copy and the scroll stopping animation 
included within it, please.
```

### GitHub + Vercel MCP setup
```
I would like you to do two things: connect to GitHub so you can create and 
publish repos, and connect to Vercel.
```

### Deploy
```
Create me a GitHub repo, publish it, and create a brand new website on Vercel.
```

### Multi-page SEO
```
Look at my current site and understand the existing design language. Ask me 
which pages I want to create. For each page, match the existing design exactly. 
Add full SEO optimization. Include structured data. Make it fully responsive 
and update navigation across all pages. After creating all pages, run a full 
SEO audit giving me a report showing what's optimized and any ranking improvements.
```

### Push update live
```
Push the new version live for me please.
```

### Analytics
```
I would like the analytics on my website in Vercel please.
[paste Vercel analytics snippet]
```

---

## Tool Cost Breakdown

| Tool | Cost | Notes |
|------|------|-------|
| Claude Code | Have it | Core builder |
| GitHub | Free | Just need account |
| Vercel | Free (hobby) | Generous free tier |
| Firecrawl | Free tier | Limited crawls, has paid API |
| Image gen (Ideogram/Kling) | Paid/credits | Can use API |
| Video gen (Kling/Hailuo) | Paid/credits | Optional, skip for MVP |

---

## Business Model (MONEY Framework)
- **M**ap — find boring niches (moving companies, plumbers, dentists, etc.)
- **O**btain — scrape/enrich leads (names, emails)
- **N**ail — build beautiful websites (this pipeline)
- **E**xecute — give away free (automated at scale)
- **Y**ield — sell recurring services (SEO, hosting, updates)

---

## Automation Plan (To Build)
A Python pipeline that accepts a business URL and:
1. Calls Firecrawl API → extracts brand data
2. Calls image gen API → creates hero + exploded assets
3. Calls video gen API → creates scroll-stop animation
4. Feeds everything to Claude → builds full HTML site (with HTML reference technique)
5. Pushes to GitHub → deploys to Vercel via API
6. Runs SEO audit → returns report + live URL

### APIs Needed
- [ ] Firecrawl API key
- [ ] Image generation API key (Ideogram / Replicate / Kling)
- [ ] Video generation API key (optional for MVP)
- [ ] GitHub Personal Access Token
- [ ] Vercel API Token
- [ ] Anthropic API key (for Claude)
