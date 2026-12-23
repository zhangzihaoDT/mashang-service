import unittest

from operators.vin_decoder import decode_vin


class DecoderTest(unittest.TestCase):
    def test_ls9(self):
        self.assertEqual(decode_vin(" lsjeh43c6tz123456 "), {
            "manufacturer": "LSJ", "series": "LS9", "power_type": "增程",
            "seat_count": 6, "vin_year": 2026, "assembly_plant": "郑州",
            "production_sequence": 123456, "checksum_valid": True,
            "estimated_production_date": None, "battery_kwh": None,
            "drive_type": None, "product_version": None,
        })

    def test_leading_zero(self):
        row = decode_vin("LSJEL4094VS000001")
        self.assertEqual([row[k] for k in ("series", "power_type", "seat_count",
                         "vin_year", "assembly_plant", "production_sequence")],
                         ["LS8", "纯电", 5, 2027, "上海临港", 1])

    def test_invalid(self):
        for vin in (None, "", "LSJEH43C7TZ123456", "LSJEH43C6TZ12345I"):
            row = decode_vin(vin)
            self.assertFalse(row.pop("checksum_valid"))
            self.assertTrue(all(x is None for x in row.values()))

    def test_unknown_fields(self):
        row = decode_vin("LSJEL4UU2UU000001")
        self.assertTrue(row["checksum_valid"])
        self.assertEqual(row["series"], "LS8")
        for key in ("power_type", "seat_count", "vin_year", "assembly_plant"):
            self.assertIsNone(row[key])
