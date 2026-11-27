# UstaadVoice — Voice-First Inventory, Billing & P&L for Indian Mechanics

A hands-free, Hinglish-first B2B/B2C garage management prototype built for independent roadside mechanics (*ustaads*) in India. Runs locally on **Windows, macOS, Linux, and Android (via browser/PWA)** using one-command Docker with **zero API keys required**.

## Key Features
- **Hands-Free Voice + End-of-Day Screen Mode:** Every action simultaneously announces results aloud (TTS) and renders them on a high-contrast dark dashboard.
- **Sellable Inventory vs. Working Shop Tools:** Automatically separates sellable stock (engine oils, small/big/tractor tires, spare parts) from non-sellable capital expenses (wrenches, jacks) and blocks accidental tool sales.
- **Real-Time Piece Profit & Loss Guard:** Compares customer billing prices against wholesale unit costs and alerts aloud the moment an item is billed at a loss.
- **Audio + Visual P&L Hub:** Instant Daily Profit, Monthly Profit, Single-Person Profit/Ledger (customer or vendor), and Piece Cost/Loss Audit.
- **Noise Guard, Duplicate Names & Saved Voice/Accent Profile:** Pauses writes under garage noise for price confirmation, disambiguates duplicate customer names, and saves custom Hinglish accent pronunciations persistently.

## Quick Start (One-Command Docker — No Secret Keys Needed)
```bash
git clone [https://github.com/rudrabiswas-cell/ustaadvoice.git](https://github.com/rudrabiswas-cell/ustaadvoice.git)
cd ustaadvoice
docker compose up --build
