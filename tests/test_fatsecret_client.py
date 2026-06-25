import unittest

from app.fatsecret_client import choose_serving


class ChooseServingTests(unittest.TestCase):
    def test_one_does_not_match_boneless_and_grams_are_logged_as_grams(self):
        food = {
            "food_id": "4881229",
            "food_type": "Generic",
            "servings": {
                "serving": [
                    {
                        "serving_id": "grams",
                        "serving_description": "100 g",
                        "measurement_description": "g",
                        "metric_serving_amount": "100",
                        "metric_serving_unit": "g",
                        "number_of_units": "100",
                    },
                    {
                        "serving_id": "ounces",
                        "serving_description": "1 oz boneless, cooked, skinless",
                        "measurement_description": "oz, boneless, cooked, skinless",
                        "metric_serving_amount": "28",
                        "metric_serving_unit": "g",
                        "number_of_units": "1",
                    },
                ]
            },
        }

        serving, units, reason = choose_serving(
            food,
            grams=150,
            portion_hint="one palm-sized piece",
        )

        self.assertEqual(serving["serving_id"], "grams")
        self.assertAlmostEqual(units, 150)
        self.assertEqual(reason, "scaled from 100 g serving")

    def test_matching_cup_is_scaled_to_supplied_grams(self):
        food = {
            "food_id": "4501",
            "food_type": "Generic",
            "servings": {
                "serving": [
                    {
                        "serving_id": "cup",
                        "serving_description": "1 cup cooked",
                        "measurement_description": "cup, cooked",
                        "metric_serving_amount": "158",
                        "metric_serving_unit": "g",
                        "number_of_units": "1",
                    },
                    {
                        "serving_id": "grams",
                        "serving_description": "100 g",
                        "measurement_description": "g",
                        "metric_serving_amount": "100",
                        "metric_serving_unit": "g",
                        "number_of_units": "100",
                    },
                ]
            },
        }

        serving, units, reason = choose_serving(
            food,
            grams=180,
            portion_hint="about 1 cup",
        )

        self.assertEqual(serving["serving_id"], "cup")
        self.assertAlmostEqual(units, 180 / 158)
        self.assertEqual(reason, "matched portion_hint; scaled from 158 g")


if __name__ == "__main__":
    unittest.main()
