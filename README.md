# 2s5s10s 6s regression model

Interactive page for the EUR 2s5s10s 6s fly (2 × 5y − 2y − 10y, in bp) regressed on 1y1y 6s, the 1y1y/2y1y/3y1y forward fly (5-day average) and US 2s5s10s, in levels and daily changes, over 3-month and 6-month windows. Figures are a snapshot as of 24 Dec 2026.

The page is a single self-contained `index.html` (d3 loads from cdnjs). It has five tabs:

- **Regression model:** the move split by component (between any two dates, with zoom, one axis per line or normalised), equation, fit, residuals and diagnostics.
- **Signal backtest** (`#backtest`): trades the levels residual at ±kσ, receive above and pay below. It uses the in-sample fit, so the results look better than a live strategy would. A walk-forward check is quoted under the headline.
- **Momentum** (`#momentum`): the fly with its 15, 30, 60 and 120-day simple moving averages, with the crosses of one pair marked. The lengths are `LEN` in `index.html`.
- **Macro** (`#macro`): CPI, PMI and GDP next to 2s5s10s or 1y1y (`scripts/macro.py`). The script also prints a test of extra factors against random series.
- **Leg driving** (`#legs`): which leg, 2s5s or 5s10s, moved the fly over any selected period, and whether it was a bull or bear steepening or flattening. It covers EUR, USD, GBP and JPY, with 10s30s, 1y1y, bond yields and futures. The curves are quoted Bloomberg indexes, listed under the graph. This tab is always dark.

1y1y ESTR is not used anywhere. The update script skips it if it is in the file.

## Launch it

- **Locally:** open `index.html` in a browser.
- **GitHub Pages:** Settings → Pages → Source: *Deploy from a branch* → `main`, `/ (root)` → Save. On a free GitHub plan the repo must be public.

## Change the model

Edit `MODEL` in `scripts/update_model.py` and rerun the script. The "Forward fly" switch shows the same model with the raw fly instead of its 5-day average. The page, equation and backtest follow.

## Test other models

These print their results and do not change the page:

- `python scripts/compare_specs.py data.xlsx`: every specification over the last 6 months.
- `python scripts/long_test.py data.xlsx`: the models in `MODELS`, priced each day with a rolling 6-month fit over the whole file.

## Update the data

Export the series as date/value column pairs, with the names in row 2: `2s5s10s 6s` (bp), `1y1y 6s` (%), `1y1y/2y1y/3y1y 6s` (bp), `2y1y/3y1y/4y1y 6s` (bp), `ECB pricing` (bp), `2s5s10s us` (bp), `EUR006M Index` (%), `1y 6s` (% or bp), `1y1y/2y1y` and `1y1y/3y1y` (bp), `2s5s10s spline` (German curve, bp). Each column is matched on its own dates, and US holidays are dropped. Include at least 9 months of history, and 2.5 years for a reliable grade. Then run:

```
pip install -r requirements.txt
python scripts/update_model.py data.xlsx index.html
```

To refresh the Macro tab too, add `--macro macro.xlsx`. The columns it needs are listed in `scripts/macro.py`. Without it, that tab keeps its previous figures.

To refresh the carry in the backtest's Cumulative P&L graph, add `--carry carry.xlsx`: a workbook with a `Forwards` sheet, dates in the first column and a `3m fwd` column (bp). The method is described in `scripts/carry.py`. Without it, days after the last figure use that last figure.

This refits both windows and rewrites the `DATA`, `DATA_ALT`, `HISTORY`, `MOMENTUM` and `CHECKS` blocks and the dates on the page. Change the date at the top of this file by hand.

The Leg driving tab is not refreshed by this script. Its figures are the `LEGS` block, a snapshot to 23 Dec 2026.

Add new ECB decision dates to `MEETINGS` in `scripts/update_model.py`. They draw the meeting lines on the component chart and set the days on which the ECB series jumps, which affects only the "roll-adjusted" comparison rows, not the model.

Keep the Bloomberg file out of the repo (`.gitignore` blocks .xlsx and .csv).
