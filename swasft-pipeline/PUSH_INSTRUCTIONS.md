# How to push this to GitHub — step by step

You only do this once. After that, every new Claude chat can pull your data
and code straight from the repo, and you never re-upload files again.

---

## Before you start

You need:
- A GitHub account (free) — sign up at https://github.com if you don't have one
- Git installed on your machine — check by running `git --version` in a
  terminal. If missing: https://git-scm.com/downloads

---

## Step 1 — Create an empty repo on GitHub

1. Go to https://github.com/new
2. Repository name: **swasft-pipeline**
3. Description: *Reproducible pipeline for SWASFT ambulance performance analysis (MSc dissertation, NHS England SW partnership)*
4. Set it to **Private** for now. (You can make it public later once you've
   confirmed only public NHS data is included. Private is the safe default
   while the project is live.)
5. **Do NOT** tick "Add a README", "Add .gitignore", or "Add a licence" —
   this repo already has them, and ticking those causes a conflict.
6. Click **Create repository**.

GitHub will show you a page with a URL like:
`https://github.com/YOUR-USERNAME/swasft-pipeline.git` — copy it.

---

## Step 2 — Unzip and open a terminal

1. Unzip `swasft-pipeline.zip` somewhere sensible, e.g. your Desktop.
2. Open a terminal **inside that folder**:
   - **Windows:** open the folder in File Explorer, type `cmd` in the address
     bar, press Enter.
   - **Mac:** right-click the folder → Services → New Terminal at Folder.

---

## Step 3 — Push (copy-paste these one block at a time)

```bash
git init
git add .
git commit -m "Initial commit: SWASFT pipeline, parser, first trend chart"
git branch -M main
```

Then connect it to your GitHub repo (paste YOUR url from Step 1):

```bash
git remote add origin https://github.com/YOUR-USERNAME/swasft-pipeline.git
git push -u origin main
```

The first push may ask you to sign in to GitHub — follow the browser prompt.

---

## Step 4 — Confirm it worked

Refresh your repo page on GitHub. You should see the README rendered, the
`swasft_pipeline/` folder, the data, and the chart.

---

## From now on (the payoff)

In any **new** Claude chat, you can just say:

> "Pull my SWASFT pipeline from github.com/YOUR-USERNAME/swasft-pipeline"

and I can fetch the code and any **public** data directly — no uploading.

⚠ One caveat: if the repo is **Private**, I can't fetch it automatically
(I can only reach public URLs). Two options:
- Keep it private and re-upload just the occasional file when needed, **or**
- Once you've confirmed it contains only public NHS AQI data, make it public
  (Settings → General → Danger Zone → Change visibility). Then I can pull
  everything, every time.

For the **internal SWASFT administrative data** when it arrives: that stays
out of the repo entirely (the `.gitignore` already blocks `data/internal/`).
Upload that to a chat directly when we need it.

---

## Updating the repo later (each time we build something new)

```bash
git add .
git commit -m "describe what changed"
git push
```

That's it.
