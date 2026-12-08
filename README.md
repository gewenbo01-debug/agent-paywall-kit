# Agent Paywall Kit (`x402` + EVM USDC Verifier)

Zero-dependency Python HTTP 402 (`x402`) paywall & on-chain USDC receipt verifier for AI Agents, paid APIs, and digital downloads.

## Features
- **0% platform fee**: Direct wallet-to-wallet settlement on **Base**, **Arbitrum**, and **Polygon** (`USDC`).
- **Zero external dependencies**: Pure Python standard library (`urllib`, `sqlite3`, `json`).
- **Replay-attack protection**: SQLite ledger ensures every `tx_hash` can only unlock a resource once.

## Quickstart
```python
from paywall import UsdcPaywall

pw = UsdcPaywall(recipient="0x240C74A953Fc04Fe8cD713c68b53e94d9b449F8C", db_path="payments.db")
challenge = pw.build_402_challenge(amount_usdc=5.0, resource="pro-bundle", chain="base")
result = pw.verify_payment(tx_hash="0x...", min_amount_usdc=5.0, resource="pro-bundle", chain="base")
```

## Pro Setup & Consulting
Need custom x402 / multi-rail payment integration for your AI Agent or SaaS?
- Payment & Consulting Portal: https://psyverse.fun/payment
- ENS: `gewenbo.eth`
