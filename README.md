# BSC Wallet Analyzer

Analyze any BSC wallet — token balances, transaction history, and rough profit/loss estimates.

## Features

- **BNB Balance** — Fetch native BNB balance via Web3 RPC
- **BEP-20 Token Balances** — Scan for common tokens and show balances with USD approximations
- **Portfolio Value** — Total USD value estimate across all detected assets
- **Recent Transactions** — Last 50 transactions via BscScan API
- **Profit/Loss** — Rough P&L estimation based on transfers
- **Colorful CLI** — Rich terminal output with formatted tables

## Requirements

- Python 3.8+
- A BscScan API key (free tier works)
- A BSC RPC endpoint (public or private)

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
python bot/analyzer.py <wallet_address>
```

### Environment Variables

| Variable | Description | Required |
|---|---|---|
| `BSCSCAN_API_KEY` | Your BscScan API key | Yes |
| `BSC_RPC_URL` | BSC RPC endpoint (optional, defaults to public) | No |

Set them in a `.env` file or export them:

```bash
export BSCSCAN_API_KEY=your_key_here
python bot/analyzer.py 0x...
```

## Example

```bash
$ python bot/analyzer.py 0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922
```

## Donate

If this tool helped you, donations are welcome:

```
0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922
```

## Disclaimer

- USD prices are approximate (coingecko/CMC price feeds)
- P&L is a rough estimate based on net transfer volume
- Always verify with official explorers
