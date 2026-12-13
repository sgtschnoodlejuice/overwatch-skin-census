# Overwatch Skin Census

How many skins does each Overwatch hero have, what would it cost to buy them all, and how long would you have to watch esports streams to earn the free ones?

This project scrapes the [Overwatch Fandom wiki](https://overwatch.fandom.com/wiki/Heroes_skins) into a clean, one-row-per-skin dataset (4,941 skins) and explores it in an interactive dashboard.

**[View the live dashboard →](https://sgtschnoodlejuice.github.io/overwatch-skin-census/)**

![Dashboard screenshot](assets/dashboard.png)

## Key findings

Data as of 13 December 2026. Dollar figures use the cheapest-per-unit bundles unless noted.

- **1,877 hero skins across 52 heroes**, an average of 36 per hero. Legendary is the most common rarity, at 59% of all skins (1,103).
- **Mercy has the most skins (76)** and the most expensive set: about **$740** to buy every priced Mercy skin.
- **Newer heroes get skins much faster.** Heroes released since Overwatch 2 launched average **6.9 paid skins per year**, against **4.0** for the 2016 launch roster.
- **Buying every priced hero skin would cost about $11,700** with the Premium Battle Pass, or about $12,500 with the Ultimate bundle.
- **Battle Pass skins are cheap per skin.** The 152 premium-track skins cost about $220 in total when each pass's price is split across its skins.
- **Overwatch League team skins dwarf the regular catalog.** There are 3,017 League token skins, costing 383,300 tokens (about $17,700). Earning those tokens by watching streams, at 3 tokens per hour, would take about **127,800 hours**, or roughly 14.6 years of nonstop viewing.
- **The 92 Twitch Drop skins** (Overwatch Champions Series team skins and other drops) take about **184 hours** of watching to earn, with a range of 92–276 hours.

## What the dashboard does

- **Two skin sets:** switch every chart and table between hero skins and Overwatch League token skins.
- **Filters and pricing:** filter by role (Tank, Damage, Support). Price skins at any coin, Mythic Prism or League token bundle, and price Battle Pass skins at the Premium or Ultimate price.
- **Charts:** cost per hero, cost at each bundle size, Premium vs Ultimate Battle Pass, how skins are unlocked, rarity mix, skins per year by hero era, a release-date scatter plot, stacked rarity bars per hero, and Twitch Drop watch time with low, typical and high estimates.
- **Table:** sortable, covering every hero.
- **Layout:** works on phones and follows the system light/dark theme.

## How it works

```
pipeline/build_dataset.py   Fetches the wiki through the MediaWiki API and parses it into data/skins.csv
pipeline/release_dates.json Hero release dates (from the wiki's Heroes page)
data/skins.csv              One row per skin: hero, role, rarity, collection, currency, price, Battle Pass season/track
data/prices.csv             Coin, prism and token bundle prices, Battle Pass prices, watch-time rates
docs/index.html             The dashboard (D3.js, no build step), served by GitHub Pages
docs/dash-runtime.js        Small runtime: loads the CSVs, recomputes derived tables on every filter change, redraws charts
```

### The tricky parts

- **Wiki tables are built from templates, not HTML tables.** Each hero's skin table is a sequence of `{{CTS}}` header and `{{CPB}}` picture templates with column spans. A skin's rarity and price come from whichever header sits above its column, so the parser tracks column positions to assign each skin to the right header.
- **Battle Pass skins have no individual price.** The pipeline parses every season's tier list (23 passes) to find each skin's season and whether it was on the free or premium track. A premium skin's price is the pass price divided by the number of premium skins that season.
- **Overwatch League skins are generated per hero by a template** (20 teams × home/away × two game eras), so they're counted from the rendered pages.

### Run it yourself

Requires Python 3.10+ and no third-party packages.

```bash
python pipeline/build_dataset.py            # fetch the wiki, rebuild data/ and copy it to docs/data/
python pipeline/build_dataset.py --cached   # rebuild from the cached raw pages in data/raw/
python -m http.server --directory docs 8000 # open http://localhost:8000
```

### Monthly refresh

A [GitHub Actions workflow](.github/workflows/refresh-data.yml) re-scrapes the wiki at 09:00 UTC on the 1st of every month. It commits the new data, and GitHub Pages republishes the dashboard with it. The "as of" date on the page comes from `data/meta.json`, so it always matches the data. To run it now, use **Actions → Refresh data → Run workflow**.

The pipeline refuses to write output if it parses fewer than 1,000 skins, which protects the dataset if the wiki's layout changes. When a new hero gets a skin list, the run raises a warning until their release date is added to `pipeline/release_dates.json`. Until then that hero is left out.

## Assumptions and limits

- **This is not revenue.** Blizzard doesn't publish skin sales, so the figures are what it would *cost* to buy each skin, not what each hero has earned.
- **Prices** are the US prices the wiki lists. Coin costs use the chosen bundle's price per coin and ignore leftover coins. Mythic skins are priced at their 50-prism base level.
- **The Ultimate Battle Pass Bundle is priced at $39.99.** The wiki doesn't list it; the price was supplied separately.
- **Twitch Drop watch times** use the wiki's general "1–3 hours per drop", not exact figures per drop.
- **Left out of cost:** skins bought with Credits (earned free in-game), unpriced event and collaboration rewards, and unavailable skins. D.Mon and Doctrine had no skin lists on the wiki yet.

## Credits

Data comes from the [Overwatch Fandom wiki](https://overwatch.fandom.com), licensed [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). The derived dataset in `data/` is shared under the same license. The code is MIT licensed.

This is an unofficial fan project, not affiliated with or endorsed by Blizzard Entertainment. Overwatch is a trademark of Blizzard Entertainment, Inc.

Built with AI assistance (Claude, by Anthropic) for the scraping, analysis and dashboard code.
