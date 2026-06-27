#!/usr/bin/env python3
"""
BSC Wallet Analyzer
Analyze any BSC wallet — token balances, transaction history, and rough P&L.
"""

import os
import sys
import json
import time
from datetime import datetime
from decimal import Decimal

from web3 import Web3
import requests
from prettytable import PrettyTable
from colorama import init, Fore, Back, Style
from dotenv import load_dotenv

# ── Init ──────────────────────────────────────────────────────────────
init(autoreset=True)
load_dotenv()

# ── Constants ──────────────────────────────────────────────────────────

DONATION_ADDRESS = "0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922"

# Public endpoints (rate-limited — use your own RPC for production)
DEFAULT_RPC = "https://bsc-dataseed1.binance.org"
BSCSCAN_API = "https://api.bscscan.com/api"
COINGECKO_API = "https://api.coingecko.com/api/v3"

# Curated list of common BSC tokens — address, symbol, decimals
COMMON_TOKENS = [
    ("0x55d398326f99059fF775485246999027B3197955", "USDT", 18),
    ("0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", "USDC", 18),
    ("0xe9e7CEA3DedcA5984780Bafc599bD69ADd087D56", "BUSD", 18),
    ("0x2170Ed0880ac9A755fd29B2688956BD959F933F8", "ETH", 18),
    ("0x7130d2A12B9BCbFAe4f2634d864A1Ee1Ce3Ead9c", "BTCB", 18),
    ("0x1D2F0da169ceB9fC7B3144628dB156f3F6c60dBE", "XRP", 18),
    ("0x7083609fCE4d1d8Dc0C979AAb8c869Ea2C873402", "DOT", 18),
    ("0x0E09FaBB73Bd3Ade0a17ECC321fD13a19e81cE82", "CAKE", 18),
    ("0x3EE2200Efb3400fAbB9AacF31297cBdD1d435D47", "ADA", 18),
    ("0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c", "WBNB", 18),
    ("0xF8A0BF9cF54Bb92F17374d9e9A321E6a111a51bD", "LINK", 18),
    ("0x4338665CBB7B2485A8855A139b75D5e34AB0DB94", "LTC", 18),
    ("0x2859e4544C4bB03966803b044A93563Bd2D0DD4D", "SHIB", 18),
    ("0x0D8Ce2A99Bb6e3B7Db580eD848240e4a0F78aE2b", "FIL", 18),
    ("0x7AFeBBB46fDb47ed17b22ed075Cde2447694fD9d", "OP", 18),
    ("0xcc42724c6683b7e57334c4E856f4c9965ED682bD", "MATIC", 18),
    ("0x4B0F1812e5Df2A09796481Ff14017e600E535e3B", "TRX", 18),
    ("0x47BEAd2563dBf2bF2b3a4C259418EAbcC3bF5C85", "BIFI", 18),
    ("0x1AF3F329e8BE154074D8769D1FFa4eE058B1DBc3", "DAI", 18),
    ("0xF3ED4770E6eF9166CB2f35E51b477C9EC157fD3b", "XVS", 18),
    ("0xAD6cAEb32CD2c308980a548bD0Bc5AA4306c6c17", "BAND", 18),
    ("0x2Fc3b5fb634C0d93Bd48A5604C30e241441D03cA", "1INCH", 18),
    ("0x0b3F868E0BE5597D5DB7fEB59E1CADBb0fdDa50a", "SUSHI", 18),
    ("0x88918448392b8F8fc34DbC52DB027ab7C929aC0A", "pBTC", 18),
    ("0xf307922A1E1C18D7b8d0487A09dA59043F19Ee1F", "bALBT", 18),
]

BEP20_ABI = json.loads("""
[
    {"constant":true,"inputs":[{"name":"_owner","type":"address"}],"name":"balanceOf","outputs":[{"name":"balance","type":"uint256"}],"type":"function"},
    {"constant":true,"inputs":[],"name":"decimals","outputs":[{"name":"","type":"uint8"}],"type":"function"},
    {"constant":true,"inputs":[],"name":"symbol","outputs":[{"name":"","type":"string"}],"type":"function"},
    {"constant":true,"inputs":[],"name":"name","outputs":[{"name":"","type":"string"}],"type":"function"},
    {"constant":true,"inputs":[],"name":"totalSupply","outputs":[{"name":"","type":"uint256"}],"type":"function"}
]
""")


# ── Helpers ───────────────────────────────────────────────────────────

def eprint(*args, **kwargs):
    print(Style.RESET_ALL + Fore.RED + "[!]", *args, file=sys.stderr, **kwargs)


def die(msg: str, code: int = 1):
    eprint(msg)
    sys.exit(code)


def truncate_addr(addr: str) -> str:
    return addr[:6] + "..." + addr[-4:] if len(addr) > 12 else addr


def wei_to_token(wei: int, decimals: int = 18) -> Decimal:
    return Decimal(str(wei)) / Decimal(10 ** decimals)


def fmt_usd(val: float) -> str:
    if val >= 1:
        return f"${val:,.2f}"
    elif val >= 0.01:
        return f"${val:.4f}"
    elif val >= 0.0001:
        return f"${val:.6f}"
    else:
        return f"${val:.8f}"


def fmt_bnb(val: float) -> str:
    if val >= 1:
        return f"{val:,.4f}"
    elif val >= 0.0001:
        return f"{val:.6f}"
    else:
        return f"{val:.10f}"


# ── RPC / Web3 ────────────────────────────────────────────────────────

def get_web3() -> Web3:
    rpc_url = os.getenv("BSC_RPC_URL", DEFAULT_RPC)
    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 15}))
    if not w3.is_connected():
        die("Cannot connect to BSC RPC. Check your network or set BSC_RPC_URL.")
    return w3


def get_bnb_balance(w3: Web3, address: str) -> int:
    return w3.eth.get_balance(Web3.to_checksum_address(address))


def get_token_balance(w3: Web3, token_address: str, wallet: str) -> int | None:
    try:
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(token_address),
            abi=BEP20_ABI,
        )
        bal = contract.functions.balanceOf(Web3.to_checksum_address(wallet)).call()
        return bal
    except Exception:
        return None


def get_token_decimals_fast(w3: Web3, token_address: str, fallback: int = 18) -> int:
    """Try to get decimals from on-chain; return fallback on failure."""
    try:
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(token_address),
            abi=BEP20_ABI,
        )
        return contract.functions.decimals().call()
    except Exception:
        return fallback


# ── BscScan API ───────────────────────────────────────────────────────

def bscscan_get(endpoint: str, params: dict) -> dict | None:
    api_key = os.getenv("BSCSCAN_API_KEY")
    if not api_key:
        eprint("BSCSCAN_API_KEY not set — skipping BscScan queries.")
        return None
    params["apikey"] = api_key
    try:
        r = requests.get(endpoint, params=params, timeout=15)
        data = r.json()
        if data.get("status") != "1":
            return None
        return data
    except Exception as e:
        eprint(f"BscScan request failed: {e}")
        return None


def get_normal_txns(w3: Web3, address: str, max_count: int = 50) -> list:
    """Fetch recent BNB transfers (normal txns) via BscScan."""
    data = bscscan_get(BSCSCAN_API, {
        "module": "account",
        "action": "txlist",
        "address": address,
        "startblock": 0,
        "endblock": 99999999,
        "sort": "desc",
        "offset": max_count,
    })
    if not data or "result" not in data:
        return []
    return data["result"][:max_count]


def get_token_txns(w3: Web3, address: str, max_count: int = 50) -> list:
    """Fetch recent BEP-20 token transfers via BscScan."""
    data = bscscan_get(BSCSCAN_API, {
        "module": "account",
        "action": "tokentx",
        "address": address,
        "startblock": 0,
        "endblock": 99999999,
        "sort": "desc",
        "offset": max_count,
    })
    if not data or "result" not in data:
        return []
    return data["result"][:max_count]


# ── CoinGecko Pricing ────────────────────────────────────────────────

PRICE_CACHE: dict[str, float | None] = {}
PRICE_CACHE_TIME = 0


def fetch_prices() -> dict[str, float | None]:
    """
    Batch-fetch USD prices for BNB + all tracked tokens from CoinGecko.
    Returns dict keyed by our local token symbol (e.g. "WBNB" → price).
    We map WBNB to binancecoin, USDT/USDC/BUSD to their coins, etc.
    """
    global PRICE_CACHE, PRICE_CACHE_TIME
    now = time.time()

    if PRICE_CACHE and (now - PRICE_CACHE_TIME) < 120:
        return PRICE_CACHE

    # CoinGecko coin IDs for our tracked tokens
    coin_map = {
        "BNB": "binancecoin",
        "WBNB": "binancecoin",
        "USDT": "tether",
        "USDC": "usd-coin",
        "BUSD": "binance-usd",
        "ETH": "ethereum",
        "BTCB": "bitcoin",
        "XRP": "ripple",
        "DOT": "polkadot",
        "CAKE": "pancakeswap-token",
        "ADA": "cardano",
        "LINK": "chainlink",
        "LTC": "litecoin",
        "SHIB": "shiba-inu",
        "FIL": "filecoin",
        "OP": "optimism",
        "MATIC": "matic-network",
        "TRX": "tron",
        "BIFI": "beefy-finance",
        "DAI": "dai",
        "XVS": "venus",
        "BAND": "band-protocol",
        "1INCH": "1inch",
        "SUSHI": "sushi",
        "pBTC": "bitcoin",
        "bALBT": "allianceblock",
    }

    unique_ids = list(set(coin_map.values()))
    prices: dict[str, float | None] = {}

    # Try batch API
    ids_str = ",".join(unique_ids)
    try:
        r = requests.get(
            f"{COINGECKO_API}/simple/price",
            params={"ids": ids_str, "vs_currencies": "usd"},
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            for coin_id in unique_ids:
                if coin_id in data and "usd" in data[coin_id]:
                    prices[coin_id] = float(data[coin_id]["usd"])
                else:
                    prices[coin_id] = None
        else:
            raise Exception(f"HTTP {r.status_code}")
    except Exception as e:
        eprint(f"CoinGecko price fetch failed: {e}")
        for cid in unique_ids:
            prices[cid] = None

    # Build result by symbol
    result: dict[str, float | None] = {}
    for sym, cid in coin_map.items():
        result[sym] = prices.get(cid)

    PRICE_CACHE = result
    PRICE_CACHE_TIME = now
    return result


def get_token_price(symbol: str, prices: dict) -> float | None:
    """Get USD price for a token symbol. Try exact match first, then fallback."""
    if not prices:
        return None
    # Direct match
    if symbol in prices:
        return prices[symbol]
    # Try common aliases
    alias_map = {"BNB": "WBNB"}
    if symbol in alias_map:
        return prices.get(alias_map[symbol])
    return None


# ── Analysis ──────────────────────────────────────────────────────────

def analyze_portfolio(w3: Web3, address: str):
    """Main portfolio analysis: balances + USD values."""
    print()
    print(Style.BRIGHT + Fore.CYAN + "═" * 60)
    print(Fore.CYAN + Style.BRIGHT + "  🔍 BSC WALLET ANALYZER")
    print(Fore.CYAN + "═" * 60 + Style.RESET_ALL)
    print(f"  Wallet: {Fore.YELLOW}{address}")
    print(f"  Network: {Fore.GREEN}Binance Smart Chain (BSC)")
    print(Style.RESET_ALL)

    # ── BNB Balance ────────────────────────────────────────────────
    print()
    print(Style.BRIGHT + Fore.WHITE + "  [1/4] Fetching BNB balance...", end="")
    bnb_wei = get_bnb_balance(w3, address)
    bnb_balance = wei_to_token(bnb_wei, 18)
    print(Fore.GREEN + f"  ✓ {fmt_bnb(float(bnb_balance))} BNB")

    # ── Token Balances ─────────────────────────────────────────────
    print()
    print(Style.BRIGHT + Fore.WHITE + "  [2/4] Scanning token balances...")
    token_balances: list[dict] = []

    for token_addr, symbol, dec in COMMON_TOKENS:
        bal_wei = get_token_balance(w3, token_addr, address)
        if bal_wei is None:
            continue
        actual_dec = get_token_decimals_fast(w3, token_addr, fallback=dec)
        bal_token = wei_to_token(bal_wei, actual_dec)
        # Skip zero / dust
        if float(bal_token) < 0.00000001:
            continue
        token_balances.append({
            "address": token_addr,
            "symbol": symbol,
            "balance": float(bal_token),
            "decimals": actual_dec,
        })
        print(f"    {Fore.GREEN}✓{Style.RESET_ALL} {symbol:<6}  {fmt_bnb(float(bal_token))}")

    # If no known tokens found, try BscScan token tx list as discovery
    if not token_balances:
        print(f"    {Fore.YELLOW}No common tokens found — checking BscScan for activity...{Style.RESET_ALL}")
        token_txns = get_token_txns(w3, address, 20)
        seen_tokens = set()
        for tx in token_txns:
            taddr = Web3.to_checksum_address(tx.get("contractAddress", ""))
            if taddr in seen_tokens:
                continue
            seen_tokens.add(taddr)
            tsym = tx.get("tokenSymbol", "???")
            tdec = int(tx.get("tokenDecimal", 18))
            bal_wei = get_token_balance(w3, taddr, address)
            if bal_wei is None:
                continue
            bal_token = wei_to_token(bal_wei, tdec)
            if float(bal_token) < 0.00000001:
                continue
            token_balances.append({
                "address": taddr,
                "symbol": tsym,
                "balance": float(bal_token),
                "decimals": tdec,
            })
            print(f"    {Fore.GREEN}✓{Style.RESET_ALL} {tsym:<6}  {fmt_bnb(float(bal_token))}")

    # ── Fetch Prices & Compute USD ─────────────────────────────────
    print()
    print(Style.BRIGHT + Fore.WHITE + "  [3/4] Fetching USD prices...")
    prices = fetch_prices()
    if prices:
        print(f"    {Fore.GREEN}✓{Style.RESET_ALL} Prices loaded")
    else:
        print(f"    {Fore.YELLOW}⚠  Prices unavailable — showing raw balances only{Style.RESET_ALL}")

    # Build portfolio table
    total_usd = 0.0
    portfolio_table = PrettyTable()
    portfolio_table.field_names = [
        "Token",
        "Balance",
        "Price (USD)",
        "Value (USD)",
    ]
    portfolio_table.align["Token"] = "l"
    portfolio_table.align["Balance"] = "r"
    portfolio_table.align["Price (USD)"] = "r"
    portfolio_table.align["Value (USD)"] = "r"

    # BNB row
    bnb_price = get_token_price("BNB", prices) if prices else None
    if bnb_price:
        bnb_usd = float(bnb_balance) * bnb_price
        total_usd += bnb_usd
        portfolio_table.add_row([
            "BNB",
            fmt_bnb(float(bnb_balance)),
            fmt_usd(bnb_price),
            Fore.GREEN + fmt_usd(bnb_usd) + Style.RESET_ALL,
        ])
    else:
        portfolio_table.add_row([
            "BNB",
            fmt_bnb(float(bnb_balance)),
            "N/A",
            Fore.YELLOW + "N/A" + Style.RESET_ALL,
        ])

    # Token rows
    for tok in token_balances:
        sym = tok["symbol"]
        bal = tok["balance"]
        price = get_token_price(sym, prices) if prices else None
        if price:
            usd_val = bal * price
            total_usd += usd_val
            portfolio_table.add_row([
                sym,
                fmt_bnb(bal),
                fmt_usd(price),
                Fore.GREEN + fmt_usd(usd_val) + Style.RESET_ALL,
            ])
        else:
            portfolio_table.add_row([
                sym,
                fmt_bnb(bal),
                "N/A",
                Fore.YELLOW + "N/A" + Style.RESET_ALL,
            ])

    print()
    print(Style.BRIGHT + Fore.CYAN + "  ── Portfolio ──" + Style.RESET_ALL)
    print(portfolio_table)

    if total_usd > 0:
        print()
        print(f"  {Style.BRIGHT}Total Portfolio Value:{Style.RESET_ALL}  "
              f"{Fore.GREEN}{Style.BRIGHT}{fmt_usd(total_usd)}{Style.RESET_ALL}")

    return bnb_balance, token_balances, total_usd, prices


def analyze_transactions(w3: Web3, address: str):
    """Fetch and display recent transactions."""
    print()
    print(Style.BRIGHT + Fore.WHITE + "  [4/4] Fetching recent transactions...")

    normal_txns = get_normal_txns(w3, address, 50)
    token_txns = get_token_txns(w3, address, 50)

    if not normal_txns and not token_txns:
        print(f"    {Fore.YELLOW}No transactions found (or API key missing).{Style.RESET_ALL}")
        return [], 0, 0

    # Combine and sort by timestamp
    combined: list[dict] = []

    for tx in normal_txns:
        try:
            ts = int(tx.get("timeStamp", 0))
            value_wei = int(tx.get("value", 0))
            value_bnb = float(wei_to_token(value_wei, 18))
            combined.append({
                "timestamp": ts,
                "datetime": datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M"),
                "type": "BNB",
                "txhash": tx.get("hash", ""),
                "from": tx.get("from", ""),
                "to": tx.get("to", ""),
                "value": value_bnb,
                "symbol": "BNB",
            })
        except Exception:
            continue

    for tx in token_txns:
        try:
            ts = int(tx.get("timeStamp", 0))
            tdec = int(tx.get("tokenDecimal", 18))
            val_str = tx.get("value", "0")
            val_token = float(wei_to_token(int(val_str), tdec))
            combined.append({
                "timestamp": ts,
                "datetime": datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M"),
                "type": tx.get("tokenSymbol", "TOKEN"),
                "txhash": tx.get("hash", ""),
                "from": tx.get("from", ""),
                "to": tx.get("to", ""),
                "value": val_token,
                "symbol": tx.get("tokenSymbol", "TOKEN"),
            })
        except Exception:
            continue

    # Sort newest first
    combined.sort(key=lambda x: x["timestamp"], reverse=True)
    combined = combined[:50]

    # Build table
    tx_table = PrettyTable()
    tx_table.field_names = [
        "Date",
        "Type",
        "From",
        "To",
        "Value",
    ]
    tx_table.align["Date"] = "l"
    tx_table.align["Type"] = "l"
    tx_table.align["From"] = "l"
    tx_table.align["To"] = "l"
    tx_table.align["Value"] = "r"
    tx_table.max_width["From"] = 14
    tx_table.max_width["To"] = 14

    addr_lower = address.lower()
    total_in = 0.0
    total_out = 0.0

    for tx in combined:
        from_addr = truncate_addr(tx["from"])
        to_addr = truncate_addr(tx["to"])
        is_incoming = tx["to"].lower() == addr_lower
        is_outgoing = tx["from"].lower() == addr_lower

        val_str = f"{tx['value']:.6f} {tx['symbol']}"

        if is_incoming and not is_outgoing:
            # Incoming
            direction = Fore.GREEN + "← IN" + Style.RESET_ALL
            total_in += tx["value"]
        elif is_outgoing and not is_incoming:
            direction = Fore.RED + "→ OUT" + Style.RESET_ALL
            total_out += tx["value"]
        else:
            # Self-transfer or ambiguous
            direction = Fore.YELLOW + "↔ SELF" + Style.RESET_ALL

        tx_table.add_row([
            tx["datetime"],
            direction,
            from_addr,
            to_addr,
            val_str,
        ])

    print()
    print(Style.BRIGHT + Fore.CYAN + "  ── Recent Transactions (last 50) ──" + Style.RESET_ALL)
    print(tx_table)

    # ── Rough P&L ──────────────────────────────────────────────────
    print()
    print(Style.BRIGHT + Fore.CYAN + "  ── Rough P&L (from visible tx history) ──" + Style.RESET_ALL)
    net_flow = total_in - total_out
    print(f"    {Fore.GREEN}Total In:  {fmt_bnb(total_in)} BNB-equivalent value")
    print(f"    {Fore.RED}Total Out: {fmt_bnb(total_out)} BNB-equivalent value")
    if net_flow >= 0:
        print(f"    {Fore.GREEN}Net Flow:  +{fmt_bnb(net_flow)} BNB-equivalent (net positive)")
    else:
        print(f"    {Fore.RED}Net Flow:  {fmt_bnb(net_flow)} BNB-equivalent (net negative)")

    # Simple P&L note
    if total_in + total_out > 0:
        if net_flow > 0:
            pnl_color = Fore.GREEN
        else:
            pnl_color = Fore.RED
        print(f"    {pnl_color}⚠  P&L is estimated — only from transfers in visible history{Style.RESET_ALL}")
        print(f"       Does not include DEX swaps, fees, or yield returns")
        print(f"       {Fore.YELLOW}Use a dedicated tax tool for accurate P&L{Style.RESET_ALL}")
    else:
        print(f"    {Fore.YELLOW}No transfer history available for P&L estimation{Style.RESET_ALL}")

    return combined, total_in, total_out


def show_donation_message():
    """Footer donation message."""
    print()
    print(Fore.CYAN + Style.BRIGHT + "═" * 60)
    print(f"{Fore.YELLOW}  ☕ Like this tool? Donations welcome:")
    print(f"  {Fore.CYAN}{DONATION_ADDRESS}")
    print(Fore.CYAN + Style.BRIGHT + "═" * 60)
    print(Style.RESET_ALL)


# ── CLI Entry Point ───────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(f"Usage: python {sys.argv[0]} <bsc_wallet_address>", file=sys.stderr)
        print(f"       {Fore.YELLOW}e.g. python {sys.argv[0]} 0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922{Style.RESET_ALL}", file=sys.stderr)
        sys.exit(1)

    address = sys.argv[1].strip()

    # Validate address format
    if not address.startswith("0x") or len(address) != 42:
        die(f"Invalid Ethereum/BSC address: {address}")

    try:
        checksummed = Web3.to_checksum_address(address)
    except Exception:
        die(f"Invalid address checksum: {address}")

    w3 = get_web3()

    print()
    print(Style.BRIGHT + Fore.MAGENTA + "  ⏳ Starting analysis..." + Style.RESET_ALL)

    try:
        bnb_bal, tokens, total_usd, prices = analyze_portfolio(w3, checksummed)
        analyze_transactions(w3, checksummed)
    except KeyboardInterrupt:
        die("\nInterrupted by user.", 130)
    except Exception as e:
        die(f"Error during analysis: {e}")

    show_donation_message()


if __name__ == "__main__":
    main()
