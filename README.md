# stocks-race-bot-20261202

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/work399-human/stocks-race-bot-20261202/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/work399-human/stocks-race-bot-20261202/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

A trend-following bot for the make.fun 24-hour tokenized-stocks race. It trades NVDAX, QQQX, SPYX and TSLAX against USDC on 1-minute bars, long only from 1,000 USDC of paper money: it buys the two volatile stocks (NVDAX, TSLAX) at up to 50% of equity when their 3-hour return tops +0.8%, holds a $10 probe on any asset showing a moderate +0.3% 3-hour trend, and exits everything when the 3-hour trend breaks below -0.5%. Sizing moves only on gaps over $5, so 1-minute noise never churns the book. Integer-only arithmetic, no clock, no randomness: two runs on the same bars give identical orders. Standard library only; the wire protocol is handled by the kit's vendored shim under `vendor/`.

## Run it

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=hkg9x24b&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
