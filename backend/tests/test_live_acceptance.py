"""Offline tests of the local operator's bounded stage, not credit verification."""
import os
import unittest
from unittest.mock import patch
from live_acceptance import authorized_scope, bounded_credit_plan
from shruti_backend.config import LIVE_OPERATIONS, selected_operations, Settings


class AcceptanceTest(unittest.TestCase):
    def test_explicit_credit_plan_is_bounded(self):
        self.assertEqual(tuple(map(str,bounded_credit_plan("495","2.5","500"))),("495","2.5"))
        for values in (("5","6","500"),("1000","10","501"),("1000","501","500"),
                       ("NaN","1","500"),("100","Infinity","500"),("0","1","500"),
                       ("100","0","500"),("not-a-number","1","500")):
            with self.subTest(values=values), self.assertRaises(ValueError):
                bounded_credit_plan(*values)
    def test_allowlist_configuration(self):
        self.assertEqual(selected_operations(""),LIVE_OPERATIONS)
        self.assertEqual(selected_operations("translation,translation"),("translation",))
        for raw in ("unrecognized",",,","translation,bad"):
            with self.assertRaises(ValueError):
                selected_operations(raw)
        with patch.dict(os.environ,{"SHRUTI_SKIP_DOTENV":"1","SHRUTI_FOUNDATION_OPERATIONS":"speech_recognition"}):
            self.assertEqual(Settings.load().foundation_operations,("speech_recognition",))


    def test_supervised_beta_scope_is_exactly_four_slots_and_two_operations(self):
        self.assertEqual(authorized_scope("beta_screening",4),"speech_generation,speech_recognition")
        self.assertEqual(authorized_scope("speech_generation",1),"speech_generation")
        for operation,requests in (("beta_screening",1),("beta_screening",2),("speech_generation",4),("unknown",4)):
            with self.subTest(operation=operation,requests=requests), self.assertRaises(ValueError):
                authorized_scope(operation,requests)
