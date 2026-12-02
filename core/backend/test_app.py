import unittest

from app import status


class StatusTest(unittest.TestCase):
    def test_status(self):
        self.assertEqual(status(), "ok")


if __name__ == "__main__":
    unittest.main()
