# Indonesia Doomsday Clock

A one-page web tool that scores Indonesia's risk of state bankruptcy for every year from 1945 to today and shows it as a Doomsday Clock (doomsday = bankruptcy).

## Files
- `index.html` — the whole tool (model, data, charts). No build step.
- `news.json` — recent news stories that nudge the latest year's score.
- `live.json` — today's rupiah rate and IHSG level for the warning-signal cards, written by `scripts/fetch_markets.py` (free sources: ECB rate via Frankfurter, Yahoo Finance; no API key). `scripts/fetch_signals.py` adds the other signals (reserves, inflation, deficit, interest bill, foreign selling, rating, unrest, BI financing, bank runs) from the latest official figures reported in public news feeds, with the source headline and link for each.
- `scripts/fetch_news.py` — free daily news collector: reads public RSS feeds (Google News searches, Antara), classifies stories by keyword rules, keeps 90 days. Python standard library only, no API key.
- `.github/workflows/news.yml` — runs the collector every day at 06:00 WIB and commits `news.json` and `live.json`.

## Put it online with GitHub Pages
1. Create a repository and upload all files, keeping the folders (`.github/workflows/`, `scripts/`).
2. Settings → Pages → Source: "Deploy from a branch", branch `main`, folder `/ (root)`.
3. Settings → Actions → General → Workflow permissions: choose "Read and write permissions".
4. Actions tab → "Update news" → "Run workflow" once to test. After that it runs daily.

The site is at `https://<your-username>.github.io/<repo-name>/`.

## Notes
- Keyword classification is rough. Edit the word lists at the top of `scripts/fetch_news.py` to tune it, or delete wrong stories from `news.json`.
- Your weights and any data you paste under "Method and data" are saved in each visitor's own browser only.
