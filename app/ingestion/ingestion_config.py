"""Ingestion configuration for POI categories and business type rules."""

# Amenity tags to fetch from OSM
AMENITY_TAGS = [
    "school", "university", "college", "kindergarten",  # education
    "hospital", "clinic", "pharmacy", "doctors",  # healthcare
    "restaurant", "cafe", "bar", "fast_food",  # food_drink
    "bank", "atm",  # finance
    "bus_station",  # transport
]

# Shop tags to fetch from OSM
SHOP_TAGS = [
    "supermarket", "mall", "convenience", "bakery",  # retail
]

# Map amenity/shop values to categories
CATEGORY_MAPPING = {
    # Education
    "school": "education",
    "university": "education",
    "college": "education",
    "kindergarten": "education",
    # Healthcare
    "hospital": "healthcare",
    "clinic": "healthcare",
    "pharmacy": "healthcare",
    "doctors": "healthcare",
    # Food & Drink
    "restaurant": "food_drink",
    "cafe": "food_drink",
    "bar": "food_drink",
    "fast_food": "food_drink",
    # Finance
    "bank": "finance",
    "atm": "finance",
    # Retail
    "supermarket": "retail",
    "mall": "retail",
    "convenience": "retail",
    "bakery": "retail",
    # Transport
    "bus_station": "transport",
    "station": "transport",
}


def get_all_amenity_tags() -> list:
    return AMENITY_TAGS


def get_all_shop_tags() -> list:
    return SHOP_TAGS


def get_category_for_amenity(value: str) -> str:
    return CATEGORY_MAPPING.get(value, "other")


# Business type scoring weights
BUSINESS_TYPE_WEIGHTS = {
    "residential": {
        "education": 0.25,
        "healthcare": 0.20,
        "transport": 0.20,
        "retail": 0.15,
        "parks_recreation": 0.10,
        "food_drink": 0.05,
        "finance": 0.05,
    },
    "commercial": {
        "transport": 0.30,
        "retail": 0.25,
        "food_drink": 0.20,
        "finance": 0.15,
        "healthcare": 0.05,
        "education": 0.03,
        "parks_recreation": 0.02,
    },
}

DEFAULT_RADIUS_METERS = 1000


# Business-vertical scoring rules. Each vertical maps to:
#   - subcategory:   the OSM subcategory used to count competitors
#                    ('cafe' for tea_shop — OSM doesn't have a tea_shop tag;
#                    we treat tea rooms / cafes as the competitor set)
#   - preferred_nearby: subcategories whose presence boosts the score
#                       (colleges drive tea-shop demand; bus_stations drive
#                       pharmacy demand; etc.)
#   - max_acceptable_competitors_in_500m: soft saturation cap
#   - min_competitor_distance_m: hard spacing rule
BUSINESS_TYPES = {
    "tea_shop": {
        "subcategory": "cafe",
        "preferred_nearby": ["college", "university", "bus_station", "station", "school"],
        "max_acceptable_competitors_in_500m": 4,
        "min_competitor_distance_m": 150,
    },
    "pharmacy": {
        "subcategory": "pharmacy",
        "preferred_nearby": ["bus_station", "station", "hospital", "clinic", "college"],
        "max_acceptable_competitors_in_500m": 2,
        "min_competitor_distance_m": 300,
    },
    "bakery": {
        "subcategory": "bakery",
        "preferred_nearby": ["school", "college", "bus_station", "station", "supermarket"],
        "max_acceptable_competitors_in_500m": 3,
        "min_competitor_distance_m": 200,
    },
}


def get_business_types() -> list:
    """Return the list of supported business-vertical names."""
    return list(BUSINESS_TYPES.keys())
