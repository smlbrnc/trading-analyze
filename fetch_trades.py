#!/usr/bin/env python3
"""Terminalden trade indirme — npm gerektirmez."""

import argparse
import json
import sys
import time
from datetime import datetime, timezone

from lib.polymarket import fetch_wallet_trades

DEFAULT_WALLET = "0xe0229e10a858860218b6132f4234602c47bd6603"


def main():
    parser = argparse.ArgumentParser(description="Polymarket trade JSON indirici")
    parser.add_argument("wallet", nargs="?", default=DEFAULT_WALLET, help="Cüzdan adresi")
    parser.add_argument("--hours", type=float, default=5.5, help="Kaç saat geriye git (örn: 5.5)")
    parser.add_argument("--slug", help="Market slug filtresi")
    parser.add_argument("--side", choices=["BUY", "SELL"], help="İşlem yönü")
    parser.add_argument("-o", "--output", help="Çıktı dosyası")
    args = parser.parse_args()

    end_time = int(time.time())
    start_time = end_time - int(args.hours * 3600)
    output = args.output or f"trades_{args.wallet[:8]}_{int(time.time())}.json"

    print(f"\nCüzdan: {args.wallet}")
    print(f"Aralık: son {args.hours} saat")
    if args.slug:
        print(f"Slug:   {args.slug}")
    print()

    filters = {
        "startTime": start_time,
        "endTime": end_time,
        "marketSlug": args.slug,
        "side": args.side,
    }

    trades = fetch_wallet_trades(args.wallet, filters)
    print(f"Toplam: {len(trades)} trade")

    payload = {
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "wallet": args.wallet.strip().lower(),
        "filters": filters,
        "totalCount": len(trades),
        "trades": trades,
    }

    with open(output, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"Kaydedildi: {output}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Hata: {e}", file=sys.stderr)
        sys.exit(1)
