import unittest

from app.main import MealItem, NutritionEstimate, custom_food_preview, custom_serving_size


class CustomFoodModeTests(unittest.TestCase):
    def test_custom_serving_size_prefers_portion_then_grams(self):
        self.assertEqual(
            custom_serving_size(MealItem(name="rice", portion="about 1 cup", grams=180)),
            "about 1 cup",
        )
        self.assertEqual(custom_serving_size(MealItem(name="rice", grams=180)), "180 g")
        self.assertEqual(custom_serving_size(MealItem(name="rice")), "1 serving")

    def test_custom_food_preview_requires_nutrition(self):
        missing = custom_food_preview(MealItem(name="bowl"))["missing_required_fields"]
        self.assertEqual(missing, ["nutrition"])

        preview = custom_food_preview(
            MealItem(
                name="bowl",
                nutrition=NutritionEstimate(calories=500, fat=20, carbohydrate=55, protein=25),
            )
        )
        self.assertTrue(preview["will_create_custom_food"])
        self.assertEqual(preview["missing_required_fields"], [])


if __name__ == "__main__":
    unittest.main()
