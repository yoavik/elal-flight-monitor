#!/usr/bin/env python3
"""
El Al flight availability monitor.

Checks Amadeus Flight Offers Search for two specific El Al flights in economy class:
  1. TLV -> BER on 2026-08-16
  2. BER -> TLV on 2026-08-20

If at least one offer is returned for either route, sends a Telegram alert.

Required environment variables:
  AMADEUS_API_KEY      - Amadeus Self-Service API key
  AMADEUS_API_SECRET   - Amadeus Self-Service API secret
  TELEGRAM_BOT_TOKEN   - Telegram bot token
  TELEGRAM_CHAT_ID     - Telegram chat id to notify

Optional:
  AMADEUS_ENV          - "test" (default) or "production"
"""

import os
import sys
import json
import logging
from typing import Optional

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("flight-monitor")

AMADEUS_ENV = os.getenv("AMADEUS_ENV", "test").lower()
AMADEUS_HOST = (
    "https://api.amadeus.com" if AMADEUS_ENV == "production"
    else "https://test.api.amadeus.com"
)

FLIGHTS = [
    {
        "label": "TLV -> BER (16 Aug 2026)",
        "origin": "TLV",
        "destination": "BER",
        "date": "2026-08-16",
    },
    {
        "label": "BER -> TLV (20 Aug 2026)",
        "origin": "BER",
        "destination": "TLV",
        "date": "2026-08-20",
    },
]


def require_env(name: str) -> str:
    val = os.getenv(name)
    if not val:
        log.error("Missing env var: %s", name)
        sys.exit(1)
    return val


def get_amadeus_token(api_key: str, api_secret: str) -> str:
    """OAuth2 client credentials flow."""
    resp = requests.post(
        f"{AMADEUS_HOST}/v1/security/oauth2/token",
        data={
            "grant_type": "client_credentials",
            "client_id": api_key,
            "client_secret": api_secret,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def search_flight(token: str, origin: str, destination: str, date: str) -> list:
    """Search El Al, economy, non-stop preferred, max 5 offers."""
    params = {
        "originLocationCode": origin,
        "destinationLocationCode": destination,
        "departureDate": date,
        "adults": 1,
        "travelClass": "ECONOMY",
        "includedAirlineCodes": "LY",  # El Al
        "currencyCode": "USD",
        "max": 5,
    }
    resp = requests.get(
        f"{AMADEUS_HOST}/v2/shopping/flight-offers",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    if resp.status_code != 200:
        log.warning(
            "Amadeus search failed %s %s: %s",
            origin, destination, resp.text[:300],
        )
        return []
    data = resp.json().get("data", [])
    # Defensive: ensure every returned offer is actually operated by LY.
    filtered = []
    for offer in data:
        carriers = set()
        for itin in offer.get("itineraries", []):
            for seg in itin.get("segments", []):
                if seg.get("carrierCode"):
                    carriers.add(seg["carrierCode"])
                if seg.get("operating", {}).get("carrierCode"):
                    carriers.add(seg["operating"]["carrierCode"])
        if carriers == {"LY"}:
            filtered.append(offer)
    return filtered


def summarize_offer(offer: dict) -> str:
    price = offer.get("price", {}).get("grandTotal", "?")
    currency = offer.get("price", {}).get("currency", "")
    seats = offer.get("numberOfBookableSeats", "?")
    segs = []
    for itin in offer.get("itineraries", []):
        for seg in itin.get("segments", []):
            dep = seg.get("departure", {})
            arr = seg.get("arrival", {})
            segs.append(
                f"{seg.get('carrierCode','?')}{seg.get('number','?')} "
                f"{dep.get('iataCode','?')} {dep.get('at','?')} -> "
                f"{arr.get('iataCode','?')} {arr.get('at','?')}"
            )
    return f"{currency} {price} | seats: {seats}\n" + "\n".join(segs)


def send_telegram(bot_token: str, chat_id: str, text: str) -> None:
    resp = requests.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=20,
    )
    if resp.status_code != 200:
        log.error("Telegram send failed: %s", resp.text[:300])
        resp.raise_for_status()


def main() -> int:
    api_key = require_env("AMADEUS_API_KEY")
    api_secret = require_env("AMADEUS_API_SECRET")
    bot_token = require_env("TELEGRAM_BOT_TOKEN")
    chat_id = require_env("TELEGRAM_CHAT_ID")

    try:
        token = get_amadeus_token(api_key, api_secret)
    except Exception as e:
        log.exception("Failed to get Amadeus token")
        # Notify on persistent infra failures so we know monitoring is down.
        try:
            send_telegram(
                bot_token, chat_id,
                f"⚠️ Flight monitor: Amadeus auth failed: {e}",
            )
        except Exception:
            pass
        return 1

    any_found = False
    messages = []
    for flight in FLIGHTS:
        log.info("Checking %s", flight["label"])
        try:
            offers = search_flight(
                token, flight["origin"], flight["destination"], flight["date"],
            )
        except Exception:
            log.exception("Search failed for %s", flight["label"])
            continue

        if not offers:
            log.info("No El Al economy offers for %s", flight["label"])
            continue

        any_found = True
        body = [f"✈️ <b>{flight['label']}</b> - {len(offers)} offer(s):"]
        for offer in offers[:3]:
            body.append("<pre>" + summarize_offer(offer) + "</pre>")
        messages.append("\n".join(body))

    if any_found:
        text = "✅ El Al seat(s) available!\n\n" + "\n\n".join(messages)
        send_telegram(bot_token, chat_id, text)
        log.info("Alert sent to Telegram")
    else:
        log.info("No El Al economy seats on either flight this cycle")

    return 0


if __name__ == "__main__":
    sys.exit(main())
