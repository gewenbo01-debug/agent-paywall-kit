#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agent Paywall Kit: Zero-dependency HTTP 402 & EVM USDC Payment Verifier.
Verifies on-chain ERC-20 Transfer logs (Base, Arbitrum, Polygon) with SQLite replay protection.
"""

import json
import sqlite3
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

# ERC-20 Transfer(address indexed from, address indexed to, uint256 value)
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

DEFAULT_CHAINS = {
    "base": {
        "chain_id": 8453,
        "rpc": "https://mainnet.base.org",
        "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "decimals": 6,
    },
    "arbitrum": {
        "chain_id": 42161,
        "rpc": "https://arb1.arbitrum.io/rpc",
        "usdc": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
        "decimals": 6,
    },
    "polygon": {
        "chain_id": 137,
        "rpc": "https://polygon-bor-rpc.publicnode.com",
        "usdc": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359",
        "decimals": 6,
    },
}


@dataclass
class VerifyResult:
    ok: bool
    reason: str
    amount_usdc: float = 0.0
    payer: str = ""
    tx_hash: str = ""


def _default_rpc_fetch(rpc_url: str, tx_hash: str) -> Optional[dict]:
    payload = {
        "jsonrpc": "2.0",
        "method": "eth_getTransactionReceipt",
        "params": [tx_hash],
        "id": 1,
    }
    req = urllib.request.Request(
        rpc_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8")).get("result")


class UsdcPaywall:
    """Verifies on-chain USDC payments and prevents tx_hash replay via SQLite."""

    def __init__(
        self,
        recipient: str = "0x240C74A953Fc04Fe8cD713c68b53e94d9b449F8C",
        db_path: str | Path = ":memory:",
        rpc_fetcher: Optional[Callable[[str, str], Optional[dict]]] = None,
    ):
        self.recipient = recipient.lower()
        self.rpc_fetcher = rpc_fetcher or _default_rpc_fetch
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS redeemed_txs (
                tx_hash TEXT PRIMARY KEY,
                chain TEXT NOT NULL,
                payer TEXT NOT NULL,
                amount_raw INTEGER NOT NULL,
                resource TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.conn.commit()

    def build_402_challenge(self, amount_usdc: float, resource: str, chain: str = "base") -> dict:
        conf = DEFAULT_CHAINS[chain.lower()]
        return {
            "status": 402,
            "error": "Payment Required",
            "protocol": "x402-evm-usdc-v1",
            "chain": chain.lower(),
            "chainId": conf["chain_id"],
            "token": "USDC",
            "tokenContract": conf["usdc"],
            "recipient": self.recipient,
            "amountUsdc": amount_usdc,
            "resource": resource,
            "paymentPortal": "https://psyverse.fun/payment",
        }

    def verify_payment(
        self,
        tx_hash: str,
        min_amount_usdc: float,
        resource: str = "default",
        chain: str = "base",
    ) -> VerifyResult:
        chain_key = chain.lower()
        if chain_key not in DEFAULT_CHAINS:
            return VerifyResult(False, f"Unsupported chain: {chain}")

        tx_norm = tx_hash.strip().lower()
        if not tx_norm.startswith("0x") or len(tx_norm) != 66:
            return VerifyResult(False, "Invalid tx_hash format")

        existing = self.conn.execute(
            "SELECT resource FROM redeemed_txs WHERE tx_hash = ?", (tx_norm,)
        ).fetchone()
        if existing:
            return VerifyResult(False, f"tx_hash already redeemed for {existing[0]}", tx_hash=tx_norm)

        conf = DEFAULT_CHAINS[chain_key]
        receipt = self.rpc_fetcher(conf["rpc"], tx_norm)
        if not receipt:
            return VerifyResult(False, "Transaction receipt not found or pending", tx_hash=tx_norm)
        if receipt.get("status") != "0x1":
            return VerifyResult(False, "Transaction failed on-chain", tx_hash=tx_norm)

        min_raw = int(round(min_amount_usdc * (10 ** conf["decimals"])))
        target_to_topic = "0x" + ("0" * 24) + self.recipient.replace("0x", "")

        matched_raw = 0
        matched_payer = ""
        for log in receipt.get("logs", []):
            if (log.get("address") or "").lower() != conf["usdc"]:
                continue
            topics = [t.lower() for t in (log.get("topics") or [])]
            if len(topics) >= 3 and topics[0] == TRANSFER_TOPIC and topics[2] == target_to_topic:
                amount_raw = int(log.get("data", "0x0"), 16)
                matched_raw += amount_raw
                matched_payer = "0x" + topics[1][-40:]

        if matched_raw < min_raw:
            got = matched_raw / (10 ** conf["decimals"])
            return VerifyResult(
                False,
                f"Insufficient USDC transfer: got {got:.6f}, need {min_amount_usdc:.6f}",
                amount_usdc=got,
                payer=matched_payer,
                tx_hash=tx_norm,
            )

        self.conn.execute(
            "INSERT INTO redeemed_txs (tx_hash, chain, payer, amount_raw, resource) VALUES (?, ?, ?, ?, ?)",
            (tx_norm, chain_key, matched_payer, matched_raw, resource),
        )
        self.conn.commit()
        return VerifyResult(
            True,
            "Verified",
            amount_usdc=matched_raw / (10 ** conf["decimals"]),
            payer=matched_payer,
            tx_hash=tx_norm,
        )
