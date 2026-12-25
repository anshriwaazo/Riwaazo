"""Unit test: is_noise() must ACCEPT hotels, banks and large companies with event signals,
and must REJECT only competing event-management companies and government notices.

Run: PYTHONPATH=. python test_is_noise.py
"""

import sys

from research.qualifier import Qualifier

CONFIG = {
    "company_profile": {
        "cities": ["Lucknow"],
        "hub_locations": ["Gomti Nagar", "Vibhuti Khand", "Hazratganj", "Shaheed Path", "Indira Nagar"],
        "excluded_sectors": [
            "event planner", "event management", "wedding planner",
            "government", "govt", "ministry", "tender notice", "sarkari",
        ],
    },
    "search_limits": {"max_age_days": 45},
}

# (label, title, text, expected_is_noise)
CASES = [
    # --- must PASS (is_noise == False) ---
    ("hotel with event signal",
     "Taj Hotel Lucknow",
     "Taj Hotel Lucknow hosts a 400-guest corporate annual day for a Gomti Nagar IT firm",
     False),
    ("bank with event signal",
     "HDFC Bank Lucknow",
     "HDFC Bank Vibhuti Khand branch celebrates team annual day with 120 employees",
     False),
    ("large company with event signal",
     "Tata Consultancy Services Lucknow",
     "TCS Lucknow (5000+ employees) inaugurates new office at Shaheed Path and plans offsite",
     False),
    ("finance firm with event signal",
     "Bajaj Finance Lucknow",
     "Bajaj Finance Hazratganj office organizes team outing for 80 staff",
     False),
    # --- must be REJECTED (is_noise == True) ---
    ("competing event management company",
     "Lucknow Events & Weddings",
     "Lucknow event management company planning corporate launches",
     True),
    ("government notice",
     "Government of UP Tender Notice",
     "UP government tender notice for Lucknow office decoration",
     True),
]

q = Qualifier(CONFIG)

failures = 0
print("=" * 78)
print("is_noise() TEST RESULTS")
print("=" * 78)
for label, title, text, expected in CASES:
    actual = q.is_noise(text, title)
    status = "PASS" if actual == expected else "FAIL"
    if actual != expected:
        failures += 1
    print(f"[{status}] {label:38s} is_noise={actual!s:5s} (expected {expected})")

print("=" * 78)
if failures:
    print(f"RESULT: {failures} test(s) FAILED")
    sys.exit(1)
print("RESULT: ALL TESTS PASSED")
