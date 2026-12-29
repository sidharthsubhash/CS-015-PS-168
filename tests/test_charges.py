import unittest

from port_scheduler.charges import settle


class ChargesTests(unittest.TestCase):
    def test_BR17_overstay_is_charged_at_double(self):
        account = settle("V1", 1000, 0, 600, 960, 600, 600)
        self.assertEqual(account.berth_hire, 450 * 1000 * 16)
        self.assertEqual(account.overstay, 450 * 1000 * 2)

    def test_BR20_laytime_equal(self):
        self.assertEqual(settle("V", 1, 0, 601, 601, 601, 600).demurrage, 41667)
        self.assertEqual(settle("V", 1, 0, 540, 540, 540, 600).despatch, 1_250_000)
        equal = settle("V", 1, 0, 600, 600, 600, 600)
        self.assertEqual((equal.demurrage, equal.despatch), (0, 0))

    def test_BR21_wait_24h_3h_tide(self):
        account = settle(
            "V", 1000, 0, 60, 60, 60, 60, wait_minutes=1440, tide_blocked_minutes=180
        )
        self.assertEqual(account.rebate, 0)

    def test_BR16_hire_is_charged_per_started_hour(self):
        account = settle("V", 1000, 0, 61, 61, 61, 600)
        self.assertEqual(account.berth_hire, 450 * 1000 * 2)
