"""
Quick smoke test for Week 4 scoring engine.

Run from project root:
    venv/Scripts/python scripts/run_tea_shop_test.py [tea_shop|pharmacy|bakery]
"""
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.scoring import calculate_location_score


def main(business_type: str = "tea_shop") -> None:
    # Coimbatore — same point used in the Week 4 walkthrough
    result = calculate_location_score(11.0168, 76.9558, business_type=business_type)

    print("Business type:", result["business_type"])
    print("Score:", result["score"], "/ 100")
    print("Recommendation:", result["recommendation"])
    print("Competitors:", result["competitor_count"])
    print("Anchors nearby:", result["anchor_count"])
    print()
    print("Evidence:")
    for e in result["evidence"]:
        print(f"  [{e['impact']:+.0f}] {e['reason']}")


if __name__ == "__main__":
    bt = sys.argv[1] if len(sys.argv) > 1 else "tea_shop"
    main(bt)
