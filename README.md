# El Al Flight Monitor

Checks every 10 minutes whether El Al economy seats are available on:
- TLV → BER, 16 Aug 2026
- BER → TLV, 20 Aug 2026

Sends a Telegram alert as soon as at least one offer appears for either route.

## Setup

### 1. Amadeus API credentials
1. Register at https://developers.amadeus.com (free).
2. Create a Self-Service app → copy the API Key and API Secret.
3. Start with `AMADEUS_ENV=test` to verify the flow. Switch to `production` once it works — production needs a billing setup but has the real GDS inventory. **Note:** the `test` environment uses a limited sandbox dataset and may not return real El Al availability; use it for plumbing only.

### 2. Push to GitHub
```bash
cd <this folder>
git init
git add .
git commit -m "initial"
git remote add origin git@github.com:<you>/elal-monitor.git
git push -u origin main
```

### 3. Deploy on Render
- New → Blueprint → point at the repo. Render will read `render.yaml`.
- Fill in the four secret env vars in the dashboard:
  - `AMADEUS_API_KEY`, `AMADEUS_API_SECRET`
  - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- The cron runs `*/10 * * * *` (every 10 min).

### 4. Local test
```bash
pip install -r requirements.txt
export AMADEUS_API_KEY=...
export AMADEUS_API_SECRET=...
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_CHAT_ID=...
export AMADEUS_ENV=production
python check_flights.py
```

## Notes
- The script sends a Telegram message **every cycle** the seat is available. Stop the cron once you book, or add state via Render KV Store if you only want the first notification.
- Amadeus Flight Offers Search returns only offers with bookable seats — an empty result means no availability.
- `numberOfBookableSeats` is included in the alert so you see how many seats are left.
