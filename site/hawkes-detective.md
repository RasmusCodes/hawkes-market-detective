---
title: "Hawkes Market Detective: do market events trigger more events?"
subtitle: Self-exciting point processes built from scratch and tested out of sample on seven days of Nasdaq order-book data, 35 years of daily semiconductor moves, two decades of SEC filings and live crypto trade feeds, with a research terminal that simulates and estimates them in your browser.
date: 2026-12-03
draft: false
featured: false
toc: false
tags: [market microstructure, point processes, contagion, forecasting, python, javascript]
category: Market simulators and trading research
status: done
period: Dec 2026
stack: [Python, NumPy, SciPy, JavaScript, TypeScript, React]
highlights:
  - {label: "Trade series where clustering beats Poisson out of sample", value: "23 of 23 symbols, on all 7 days"}
  - {label: "Share of trades triggered by earlier trades", value: "about 0.44, within ~0.3 ms"}
  - {label: "Daily large moves: same-day co-moves vs lagged links", value: "6.9x chance vs 1 of 182"}
  - {label: "Tradable edge after costs", value: "None found"}
links:
  - {label: "Code on GitHub", url: "https://github.com/RasmusCodes/hawkes-market-detective"}
  - {label: "Research report", url: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/docs/RESEARCH_REPORT.md"}
  - {label: "Pre-registration", url: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/docs/PREREGISTRATION.md"}
  - {label: "Addendum: six more days", url: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/docs/PREREGISTRATION_ADDENDUM_1.md"}
  - {label: "Tutorial (10 chapters)", url: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/docs/tutorial/README.md"}
  - {label: "Live data architecture", url: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/docs/LIVE.md"}
  - {label: "Terminal, full screen", url: "/apps/hawkes-detective/"}
cover: /media/hawkes-detective/cover.png
cover_alt: The intensity of a simulated Hawkes process spiking after each event and decaying back to its baseline, with events coloured by the cluster they belong to and arcs joining each event to the one that triggered it.
---

Markets are full of events that seem to arrive in bursts: trades, quote changes, large price moves, filings, bankruptcies. A Hawkes process is the standard model for that idea: every event raises the probability of the next one for a while. I implemented the statistics from scratch (likelihood, estimation, simulation, goodness of fit, networks of mutually exciting series) and checked it against the `tick` library, then asked five questions about real data. The questions, splits and decision rules were committed before any model touched real data, and six more trading days were added later under an addendum written before those days were opened. A live layer runs the same model on exchange feeds as trades arrive.

The terminal below runs in your browser. Simulate a Hawkes process and watch its family tree form, fit it by maximum likelihood and EM on the spot, then look at what the models found in Nasdaq trades, daily semiconductor moves, SEC filings and a recorded live session. Everything on the Simulator, Estimation and Math tabs is computed live by a TypeScript port of the Python engine that is checked against Python's numbers.

<div id="hmd-app" class="hmd-breakout"></div>
<link rel="stylesheet" href="/apps/hawkes-detective/app/hmd.css?v=369685ec5d">
<script type="module" src="/apps/hawkes-detective/app/hmd.js?v=369685ec5d"></script>

## What I found

**Trades and quote changes cluster, strongly and at millisecond speed.** On a full day of Nasdaq order-book messages (30 December 2019), a model fitted on the morning beat a Poisson model with the same intraday activity profile in the afternoon for all 23 symbols, for trades and for quote changes. About 44% of trades were triggered by earlier trades, typically within a third of a millisecond; kernels with longer memory (several time scales, or a power law) fit better still. Six more days from 2019-2020, tested under rules fixed before they were opened, gave the same answer for every symbol on every day, and excitation measured on one sample day still improved the fit weeks or months later.

| Question | Answer |
|---|---|
| Does clustering beat a Poisson model out of sample? | Intraday yes: 23 of 23 trade and 23 of 23 quote series, and 138 of 138 of each on the six later days; daily moves scaled by recent volatility, no (0 of 14) |
| Are the parameters stable? | They drift within the day and from day to day, but clustering stays in every half-hour and on every day |
| Does intensity predict volatility bursts? | Not better than a simple volatility model |
| Directional or merely correlated? | Daily: correlated. Milliseconds: ETF trades lead their large constituents, on most of the seven days |
| Does it survive out of sample? | On another exchange (Nasdaq BX) and from one sample day to the next, yes; in fresh 2025-26 daily data, no |

**At daily frequency the semiconductor complex moves together, not in sequence.** Large daily moves of 12 chip stocks, a survivorship-free sector index and the market co-occur on the same day 6.9 times more often than chance, but only one of 182 lagged links survives multiple-testing correction, and a model with cross-links forecasts worse out of sample than one without. An NVDA shock does not ripple through suppliers and competitors over the following days; it hits them the same day. Its main supplier, TSMC, added later as a robustness check, shows no daily link either.

**At millisecond speed, ETFs lead.** Trading in SMH and QQQ excites trading in NVDA more than the reverse, and QQQ leads SPY, with the asymmetry and a placebo test separating real lead-lag from shared busyness. The three links held on at least five of the six later days, with a placebo of 1,000 shifts instead of 20, and NVDA turned out to lead AMD on five of them, as did TSMC's US-listed shares in the later robustness check. The effects are small: one SMH trade triggers about 0.02 NVDA trades.

**Calendars and repeat filers masquerade as contagion.** Earnings releases look strongly self-exciting until the reporting calendar is modelled. Bankruptcy filings cluster because the same company files again (plan confirmation, emergence); counting each company once, cross-firm and cross-sector excitation disappears.

**No trading edge.** The model calls the direction of the next quote move correctly half the time, and the taker strategy loses after paying the spread on every symbol-day where it traded (128 of 128 over the seven days). Event-intensity alerts flag busy periods, but no better than a volatility filter.

**Live, the clustering holds and the alerts do not help.** Over two hours of Coinbase and Kraken trades, a model refitted every 15 minutes and scored only on data it had not seen beat the Poisson model in all 21 five-minute blocks on each of the three streams. Its excitation fades within about 5 milliseconds, so an intensity alert typically lasts a second, and the five minutes after an alert are no busier than usual.

## Data and its limits

The intraday results rest on seven sample trading days from 2019-2020 (the original questions on one quiet, holiday-season day) and on Nasdaq's own order book rather than the consolidated tape. The live result is one exploratory two-hour session. Daily returns come from CRSP (through WRDS) to 2024 and Yahoo Finance for 2025-26; the named stocks are today's large semiconductor companies, while the sector index includes firms that were later acquired or delisted. A later robustness check repeated the daily test on every S&P 500 member at the end of 2012, including the 114 that were later delisted or merged, with the same answer: after multiple-testing correction, self-excitation beat a Poisson model out of sample for none of them (one apparent exception came from a stock with no large move in the last training year, whose Poisson rate was zero). Four such checks were added after the main results were known and are labelled as not pre-registered. Without a WRDS licence, the daily studies also run on Yahoo prices alone and reach the same conclusions. Exchange and vendor data are not redistributed: the terminal ships fitted parameters, test statistics and aggregates only, plus open SEC data.

## How it's built

A Python package (point-process engine, estimators, simulators, diagnostics, network and causality tests, a streaming Nasdaq ITCH reader and a live layer) with 112 tests, including frozen comparisons with the `tick` library and checks against SciPy, statsmodels and scikit-learn; 47 machine-readable experiment records with data provenance; a ten-chapter tutorial deriving every algorithm; and a React and TypeScript terminal with its own engine, checked against values computed in Python.

The live layer keeps the model's state in a few numbers per stream, so each trade updates the intensity in constant time. It refits the model in the background every 15 minutes, scores every five-minute block only with parameters fitted before it began, and records trades, fits and alerts in a local SQLite store, with a small web API on top. A separate daily job applies a model frozen on 2000-2012 to the latest semiconductor closes. Both are exploratory monitors, not trading signals.
