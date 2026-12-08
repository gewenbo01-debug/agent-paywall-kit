import unittest
from paywall import DEFAULT_CHAINS, TRANSFER_TOPIC, UsdcPaywall


class TestUsdcPaywall(unittest.TestCase):
    def setUp(self):
        self.recipient = "0x240C74A953Fc04Fe8cD713c68b53e94d9b449F8C"
        self.payer = "0x1111111111111111111111111111111111111111"
        self.tx_hash = "0x" + ("ab" * 32)

    def _mock_receipt(self, amount_raw: int, to_addr: str | None = None, status: str = "0x1", token: str | None = None):
        target = (to_addr or self.recipient).lower().replace("0x", "")
        payer_pad = "0x" + ("0" * 24) + self.payer.replace("0x", "")
        to_pad = "0x" + ("0" * 24) + target
        return {
            "status": status,
            "logs": [
                {
                    "address": token or DEFAULT_CHAINS["base"]["usdc"],
                    "topics": [TRANSFER_TOPIC, payer_pad, to_pad],
                    "data": hex(amount_raw),
                }
            ],
        }

    def test_valid_payment_and_replay_blocked(self):
        pw = UsdcPaywall(
            recipient=self.recipient,
            rpc_fetcher=lambda _rpc, _tx: self._mock_receipt(5_000_000),  # 5 USDC
        )
        res = pw.verify_payment(self.tx_hash, min_amount_usdc=5.0, resource="pro-api", chain="base")
        self.assertTrue(res.ok)
        self.assertEqual(res.amount_usdc, 5.0)
        self.assertEqual(res.payer, self.payer)

        # Replay attempt with same tx_hash must fail
        replay = pw.verify_payment(self.tx_hash, min_amount_usdc=5.0, resource="other", chain="base")
        self.assertFalse(replay.ok)
        self.assertIn("already redeemed", replay.reason)

    def test_underpayment_rejected(self):
        pw = UsdcPaywall(
            recipient=self.recipient,
            rpc_fetcher=lambda _rpc, _tx: self._mock_receipt(1_000_000),  # 1 USDC
        )
        res = pw.verify_payment(self.tx_hash, min_amount_usdc=5.0, chain="base")
        self.assertFalse(res.ok)
        self.assertIn("Insufficient", res.reason)

    def test_wrong_recipient_rejected(self):
        pw = UsdcPaywall(
            recipient=self.recipient,
            rpc_fetcher=lambda _rpc, _tx: self._mock_receipt(5_000_000, to_addr="0x2222222222222222222222222222222222222222"),
        )
        res = pw.verify_payment(self.tx_hash, min_amount_usdc=5.0, chain="base")
        self.assertFalse(res.ok)

    def test_402_challenge_payload(self):
        pw = UsdcPaywall(recipient=self.recipient)
        c = pw.build_402_challenge(9.9, "api/v1/report", chain="base")
        self.assertEqual(c["status"], 402)
        self.assertEqual(c["chainId"], 8453)
        self.assertEqual(c["recipient"], self.recipient.lower())


if __name__ == "__main__":
    unittest.main()
