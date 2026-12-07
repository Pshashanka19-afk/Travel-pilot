"""Curated starter guidance for major Indian destinations.

City-level foods and transit systems are suggestions, not live availability.
Live route times, fares, operating hours, and restaurant rankings are never inferred here.
"""
from __future__ import annotations

import re
from typing import Any


_CITY_GUIDES: list[dict[str, Any]] = [
    {"city": "Bengaluru", "aliases": ["bengaluru", "bangalore"], "foods": ["Benne dose", "Bisi bele bath", "Filter coffee"], "transit": ["Namma Metro", "BMTC city buses"]},
    {"city": "Mysuru", "aliases": ["mysuru", "mysore"], "foods": ["Mysore pak", "Mysore masala dosa", "Filter coffee"], "transit": ["Mysuru city buses", "Auto-rickshaws"]},
    {"city": "Chennai", "aliases": ["chennai", "madras"], "foods": ["Idli and dosa", "Filter coffee", "Sundal"], "transit": ["Chennai Metro", "MTC city buses", "Suburban rail"]},
    {"city": "Hyderabad", "aliases": ["hyderabad", "secunderabad"], "foods": ["Hyderabadi biryani", "Irani chai", "Osmania biscuits", "Haleem (seasonal)"], "transit": ["Hyderabad Metro", "TGSRTC city buses"]},
    {"city": "Mumbai", "aliases": ["mumbai", "bombay"], "foods": ["Vada pav", "Pav bhaji", "Bhel puri"], "transit": ["Mumbai local trains", "Mumbai Metro", "BEST buses"]},
    {"city": "Delhi", "aliases": ["delhi", "new delhi"], "foods": ["Chole bhature", "Parathas", "Chaat"], "transit": ["Delhi Metro", "DTC and cluster buses"]},
    {"city": "Kolkata", "aliases": ["kolkata", "calcutta"], "foods": ["Kathi rolls", "Mishti doi", "Roshogolla"], "transit": ["Kolkata Metro", "Trams", "City buses"]},
    {"city": "Jaipur", "aliases": ["jaipur"], "foods": ["Dal baati churma", "Ghewar (seasonal)", "Pyaaz kachori"], "transit": ["Jaipur Metro", "City buses", "Auto-rickshaws"]},
    {"city": "Pune", "aliases": ["pune"], "foods": ["Misal pav", "Bhakarwadi", "Mastani"], "transit": ["Pune Metro", "PMPML city buses"]},
    {"city": "Ahmedabad", "aliases": ["ahmedabad", "amdavad"], "foods": ["Gujarati thali", "Khaman", "Fafda-jalebi"], "transit": ["Ahmedabad Metro", "AMTS and BRTS buses"]},
    {"city": "Kochi", "aliases": ["kochi", "cochin"], "foods": ["Appam with stew", "Puttu and kadala", "Kerala seafood"], "transit": ["Kochi Metro", "Kochi Water Metro", "City buses"]},
    {"city": "Varanasi", "aliases": ["varanasi", "banaras", "kashi"], "foods": ["Kachori sabzi", "Banarasi paan", "Malaiyyo (seasonal)"], "transit": ["City buses", "E-rickshaws", "Auto-rickshaws"]},
    {"city": "Lucknow", "aliases": ["lucknow"], "foods": ["Awadhi kebabs", "Nihari-kulcha", "Basket chaat"], "transit": ["Lucknow Metro", "City buses"]},
    {"city": "Agra", "aliases": ["agra"], "foods": ["Petha", "Bedai-kachori", "Mughlai dishes"], "transit": ["City buses", "Auto-rickshaws"]},
    {"city": "Amritsar", "aliases": ["amritsar"], "foods": ["Amritsari kulcha", "Chole", "Lassi"], "transit": ["City buses", "Auto-rickshaws"]},
    {"city": "Surat", "aliases": ["surat"], "foods": ["Locho", "Surti ghari", "Undhiyu (seasonal)"], "transit": ["City buses", "BRTS"]},
    {"city": "Nagpur", "aliases": ["nagpur"], "foods": ["Tarri poha", "Saoji dishes", "Orange specialties"], "transit": ["Nagpur Metro", "City buses"]},
    {"city": "Panaji", "aliases": ["panaji", "panjim", "goa"], "foods": ["Goan fish curry rice", "Bebinca", "Xacuti"], "transit": ["Kadamba buses", "Ferries in selected corridors"]},
]


def get_india_city_guide(destination: str) -> dict[str, Any] | None:
    """Return curated suggestions only when a known Indian city is identified."""
    text = " ".join(destination.casefold().replace(",", " ").split())
    for item in _CITY_GUIDES:
        for alias in item["aliases"]:
            if re.search(rf"\b{re.escape(alias)}\b", text):
                return {"city": item["city"], "foods": list(item["foods"]),
                        "transit": list(item["transit"]), "source": "Laya curated city guide",
                        "data_status": "curated"}
    return None
