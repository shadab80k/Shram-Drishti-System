"""Synthetic Indian establishment data: names, sectors, districts, employees.

No real PII: all generated deterministically from name pools. Values like
Aadhaar-style IDs are intentionally fake-format and masked downstream anyway.
"""

FIRST_NAMES = [
    "Amit", "Priya", "Rajesh", "Sunita", "Vikram", "Anita", "Suresh", "Kavita",
    "Ramesh", "Meena", "Arjun", "Deepa", "Sanjay", "Lakshmi", "Vijay", "Pooja",
    "Anil", "Rekha", "Mahesh", "Nisha", "Dinesh", "Sneha", "Gopal", "Asha",
    "Kiran", "Ravi", "Neha", "Prakash", "Divya", "Manoj",
]

LAST_NAMES = [
    "Kumar", "Sharma", "Patel", "Singh", "Reddy", "Nair", "Das", "Gupta",
    "Mehta", "Joshi", "Rao", "Verma", "Iyer", "Chowdhury", "Bose", "Pillai",
]

COMPANY_PREFIX = [
    "Sri", "Shree", "New", "Bharat", "Om", "Krishna", "Ganesh", "Hind",
    "Metro", "Sunrise", "Prime", "Supreme", "Royal", "National",
]

COMPANY_CORE = [
    "Textiles", "Engineering", "Agro", "Chemicals", "Construction", "Steel",
    "Polymers", "Electronics", "Food Processing", "Packaging", "Leather",
    "Auto Components", "Pharma", "Garments", "Logistics",
]

COMPANY_SUFFIX = ["Pvt Ltd", "Industries", "Works", "Enterprises", "Ltd", "& Sons"]

SECTORS = [
    "textiles", "engineering", "construction", "chemicals", "food processing",
    "garments", "electronics", "logistics", "auto components", "pharma",
]

DISTRICTS = [
    ("Surat", "Gujarat"), ("Coimbatore", "Tamil Nadu"), ("Ludhiana", "Punjab"),
    ("Indore", "Madhya Pradesh"), ("Kanpur", "Uttar Pradesh"), ("Kolhapur", "Maharashtra"),
    ("Vijayawada", "Andhra Pradesh"), ("Mysuru", "Karnataka"), ("Jaipur", "Rajasthan"),
    ("Patna", "Bihar"), ("Kolkata", "West Bengal"), ("Hyderabad", "Telangana"),
]

WAGE_PERIODS = ["2025-Q1-M1", "2025-Q1-M2", "2025-Q1-M3"]
WAGE_PERIOD_LABELS = {
    "2025-Q1-M1": "January 2025",
    "2025-Q1-M2": "February 2025",
    "2025-Q1-M3": "March 2025",
}
PERIOD_QUARTER = {
    "2025-Q1-M1": "2025-Q1",
    "2025-Q1-M2": "2025-Q1",
    "2025-Q1-M3": "2025-Q1",
}

# Tamil/English mixed first-name style is avoided; all ASCII for OCR reliability.


def employee_code(i: int) -> str:
    return f"E{i:03d}"


def make_establishment_name(rng, i: int) -> str:
    prefix = COMPANY_PREFIX[rng.randint(0, len(COMPANY_PREFIX) - 1)]
    core = COMPANY_CORE[rng.randint(0, len(COMPANY_CORE) - 1)]
    suffix = COMPANY_SUFFIX[rng.randint(0, len(COMPANY_SUFFIX) - 1)]
    return f"{prefix} {core} {suffix}"


def make_employee_name(rng) -> str:
    first = FIRST_NAMES[rng.randint(0, len(FIRST_NAMES) - 1)]
    last = LAST_NAMES[rng.randint(0, len(LAST_NAMES) - 1)]
    return f"{first} {last}"
