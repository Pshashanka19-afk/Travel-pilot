"""User authentication and MongoDB-backed session management for TravelPilot."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from travelpilot.db.connection import (
    DatabaseOperationError,
    DuplicateRecordError,
    _sanitize_error,
    get_database,
)
from travelpilot.db.operations import _serialize_document
from travelpilot.models import UserCreateInput, utc_now

SESSION_TTL_DAYS = 7


class AuthenticationError(Exception):
    """Raised when login credentials or session tokens are invalid or expired."""


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    if not isinstance(password, str) or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    if not password or not stored_hash or not stored_hash.startswith("scrypt$"):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3:
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return hmac.compare_digest(actual, expected)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _create_session(user_id: str, database: Database[Any]) -> str:
    """Generate a new opaque bearer token and store its SHA-256 hash in `sessions`."""
    raw_token = secrets.token_urlsafe(32)
    now = utc_now()
    session_doc = {
        "token_hash": _hash_token(raw_token),
        "user_id": user_id,
        "revoked": False,
        "created_at": now,
        "expires_at": now + timedelta(days=SESSION_TTL_DAYS),
    }
    try:
        database["sessions"].insert_one(session_doc)
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to create auth session: {_sanitize_error(exc)}"
        ) from exc
    return raw_token


_MALE_NAMES = {
    "shashank", "shashanka", "arjun", "rohan", "rahul", "aditya", "karthik", "kartik",
    "vikram", "surya", "krishna", "ram", "shiva", "varun", "nikhil", "abhishek",
    "prashanth", "prashant", "siddharth", "sid", "amit", "ankit", "raj", "kiran",
    "harish", "harsha", "rakesh", "suresh", "ramesh", "mahesh", "ganesh", "dinesh",
    "vivek", "akash", "akshay", "pranav", "nitin", "nithin", "sachin", "manoj",
    "vijay", "ajay", "sanjay", "deepak", "tarun", "yash", "aman", "aryan", "ayush",
    "dev", "harsh", "ishaan", "kabir", "lakshman", "madhav", "manish", "mohit",
    "naveen", "neeraj", "om", "pankaj", "pavan", "prajwal", "raghav", "rajesh",
    "ranbir", "ravi", "rishabh", "rohit", "sahil", "samar", "sameer", "sandeep",
    "satish", "shivam", "shubham", "sumit", "sunil", "tejas", "tushar", "uday",
    "vaibhav", "venkat", "vinay", "vishal", "yogesh", "darshan", "chetan", "gautam",
    "praveen", "santhosh", "santosh", "srinivas", "subhash", "bharath", "bharat",
    "gokul", "vignesh", "lokesh", "naresh", "keshav", "govind", "hari", "arvind",
    "ashwin", "ashok", "balaji", "chandan", "chirag", "dhruv", "girish", "hemant",
    "jagdish", "jay", "kapil", "kaushik", "kishore", "kunal", "lalit", "madan",
    "mayank", "mohan", "mukesh", "narendra", "nitish", "parth", "pradeep", "prakash",
    "pramod", "pranay", "prateek", "pushkar", "rahul", "rajeev", "rajiv", "ramesh",
    "ranjit", "ratan", "ravindra", "ritik", "roshan", "sagar", "salman", "sanket",
    "sarthak", "shankar", "shashi", "shekhar", "shreyas", "srikanth", "subbu",
    "sudheer", "suhas", "sumant", "suraj", "swapnil", "tanmay", "umesh", "utkarsh",
    "vasanth", "veer", "vidit", "vikas", "vinod", "vipin", "virat", "vishnu", "yashwant",
    "john", "james", "robert", "michael", "william", "david", "richard", "joseph",
    "thomas", "charles", "daniel", "matthew", "anthony", "mark", "steven", "paul",
    "andrew", "joshua", "kevin", "brian", "george", "edward", "ronald", "timothy",
    "jason", "jeffrey", "ryan", "jacob", "gary", "nicholas", "eric", "jonathan",
    "stephen", "larry", "justin", "scott", "brandon", "benjamin", "samuel", "adam",
    "nathan", "zachary", "kyle", "noah", "liam", "ethan", "lucas", "mason", "logan",
    "oliver", "elijah", "alex", "alexander", "chris", "christopher", "sam", "aaron",
}

_FEMALE_NAMES = {
    "ananya", "priya", "sneha", "divya", "kavya", "aishwarya", "meera", "pooja",
    "neha", "riya", "aditi", "shreya", "nisha", "tanvi", "sanjana", "keerthi",
    "lakshmi", "swathi", "swati", "deepika", "anjali", "aarti", "akanksha", "amrita",
    "anita", "anu", "anushka", "aparna", "archana", "asha", "ashwini", "bhavana",
    "bhavya", "chaitra", "chandana", "deepti", "devika", "disha", "durga", "ekta",
    "garima", "gayatri", "geeta", "harini", "hema", "isha", "ishita", "jahnvi",
    "jaya", "jyoti", "kajal", "kalpana", "kamala", "kanchan", "kaveri", "kavita",
    "khushi", "komal", "kriti", "kritika", "lavanya", "madhu", "madhuri", "mahima",
    "malathi", "mamta", "manasa", "manisha", "maya", "megha", "meghana", "monika",
    "nandini", "navya", "nidhi", "nikita", "nirmala", "pallavi", "parvati", "pavithra",
    "payal", "prachi", "pragati", "pranjal", "pratibha", "preeti", "priyanka", "radha",
    "radhika", "rakhi", "ramya", "rashmi", "rekha", "renuka", "richa", "ritika",
    "roshni", "ruchi", "rupali", "sadhana", "sakshi", "saloni", "sandhya", "sangeeta",
    "sapna", "saranya", "sarika", "sarita", "seema", "shilpa", "shobha", "shraddha",
    "shravya", "shruti", "shweta", "simran", "sindhu", "smita", "sonal", "sonali",
    "sonam", "sonia", "soumya", "spoorthi", "srilakshmi", "sujata", "sumitra", "sunita",
    "supriya", "surabhi", "sushma", "tanya", "tara", "trisha", "uma", "usha",
    "vaishali", "vaishnavi", "vandana", "varsha", "vidya", "yamini", "yashaswini",
    "mary", "patricia", "jennifer", "linda", "elizabeth", "barbara", "susan",
    "jessica", "sarah", "karen", "lisa", "nancy", "betty", "margaret", "sandra",
    "ashley", "kimberly", "emily", "donna", "michelle", "carol", "amanda", "melissa",
    "deborah", "stephanie", "rebecca", "sharon", "laura", "cynthia", "kathleen",
    "amy", "angela", "shirley", "anna", "brenda", "pamela", "emma", "nicole",
    "helen", "samantha", "katherine", "christine", "debra", "rachel", "carolyn",
    "janet", "catherine", "maria", "heather", "diane", "olivia", "sophia", "ava",
    "isabella", "mia", "charlotte", "amelia", "harper", "evelyn", "abigail", "ella",
    "chloe", "grace", "zoe", "lily", "hannah", "aria", "natalie", "victoria", "scarlett",
}


def infer_gender_from_name(name: str | None, email: str | None = None) -> str:
    """Internally infer persona gender ('male', 'female', or 'neutral') from a user's name."""
    raw = (name or "").strip()
    if not raw and email:
        raw = email.split("@")[0].replace(".", " ").replace("_", " ").replace("-", " ")

    tokens = [re.sub(r"[^a-zA-Z]", "", tok).lower() for tok in raw.split()]
    tokens = [t for t in tokens if t and t not in {"mr", "mrs", "ms", "miss", "dr", "prof", "shri", "smt"}]
    if not tokens:
        return "neutral"

    # Skip single-letter initials like "P" in "P Shashanka"
    candidate = next((t for t in tokens if len(t) > 1), tokens[0])

    if candidate in _MALE_NAMES:
        return "male"
    if candidate in _FEMALE_NAMES:
        return "female"

    # Check if any token in multi-part name matches known lists
    for t in tokens:
        if t in _MALE_NAMES:
            return "male"
        if t in _FEMALE_NAMES:
            return "female"

    if candidate.endswith(("iya", "ika", "ita", "ini", "shri", "shree", "lakshmi", "devi", "kumari", "wati", "vati", "priya", "nisha")):
        return "female"
    if candidate.endswith(("esh", "ash", "ank", "raj", "deep", "veer", "jit", "jeet", "nath", "murthy", "swamy", "prasad")):
        return "male"
    return "neutral"


def normalize_gender(gender: str | None) -> str:
    """Normalize user gender/persona preference into 'male', 'female', or 'neutral'."""
    val = (gender or "").strip().lower()
    if val in {"male", "man", "guy", "boy", "m", "he", "bro"}:
        return "male"
    if val in {"female", "woman", "girl", "f", "she", "beauty"}:
        return "female"
    return "neutral"


def register_user(
    *,
    name: str,
    email: str,
    password: str,
    gender: str = "neutral",
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Create a new authenticated user account and issue a session token."""
    clean_name = name.strip() if isinstance(name, str) else ""
    if not clean_name:
        raise ValueError("Name is required.")
    clean_gender = normalize_gender(gender)
    if clean_gender == "neutral":
        clean_gender = infer_gender_from_name(clean_name, email)

    # Validate email through UserCreateInput
    probe = UserCreateInput(user_id="probe", name=clean_name, email=email)
    if not probe.email:
        raise ValueError("A valid email address is required.")
    clean_email = probe.email

    pwd_hash = hash_password(password)
    database = db if db is not None else get_database()

    try:
        existing = database["users"].find_one({"email": clean_email})
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to check existing user: {_sanitize_error(exc)}"
        ) from exc

    if existing is not None and existing.get("password_hash"):
        raise DuplicateRecordError(
            "An account with this email already exists. Please sign in instead."
        )

    now = utc_now()
    if existing is not None:
        user_id = str(existing["user_id"])
        try:
            updated = database["users"].find_one_and_update(
                {"user_id": user_id},
                {
                    "$set": {
                        "name": clean_name,
                        "email": clean_email,
                        "gender": clean_gender,
                        "password_hash": pwd_hash,
                        "updated_at": now,
                    }
                },
                return_document=ReturnDocument.AFTER,
            )
            user_doc = updated or {**existing, "name": clean_name, "email": clean_email, "gender": clean_gender}
        except PyMongoError as exc:
            raise DatabaseOperationError(
                f"Failed to update user account: {_sanitize_error(exc)}"
            ) from exc
    else:
        prefix = re.sub(r"[^a-z0-9_]+", "_", clean_email.split("@")[0]).strip("_")[:20] or "traveler"
        user_id = f"{prefix}_{secrets.token_hex(3)}"
        user_doc = {
            "user_id": user_id,
            "name": clean_name,
            "email": clean_email,
            "gender": clean_gender,
            "password_hash": pwd_hash,
            "created_at": now,
            "updated_at": now,
        }
        try:
            database["users"].insert_one(dict(user_doc))
        except DuplicateKeyError:
            user_id = f"{prefix}_{secrets.token_hex(5)}"
            user_doc["user_id"] = user_id
            database["users"].insert_one(dict(user_doc))
        except PyMongoError as exc:
            raise DatabaseOperationError(
                f"Failed to register user: {_sanitize_error(exc)}"
            ) from exc

    token = _create_session(user_id, database)
    safe_user = _serialize_document(user_doc) or {
        "user_id": user_id,
        "name": clean_name,
        "email": clean_email,
        "gender": clean_gender,
    }
    return {"user": safe_user, "token": token}


def login_user(
    *,
    identifier: str,
    password: str,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Authenticate an existing user by email or user_id and issue a session token."""
    clean_id = identifier.strip() if isinstance(identifier, str) else ""
    if not clean_id or not password:
        raise AuthenticationError("Email and password are required.")

    database = db if db is not None else get_database()
    try:
        user_doc = database["users"].find_one({"email": clean_id.lower()})
        if user_doc is None:
            user_doc = database["users"].find_one({"user_id": clean_id})
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to look up user: {_sanitize_error(exc)}"
        ) from exc

    if user_doc is None or not verify_password(password, str(user_doc.get("password_hash") or "")):
        raise AuthenticationError("Invalid email/user ID or password.")

    user_id = str(user_doc["user_id"])
    token = _create_session(user_id, database)
    safe_user = _serialize_document(user_doc) or {"user_id": user_id}
    if not safe_user.get("gender") or safe_user.get("gender") == "neutral":
        safe_user["gender"] = infer_gender_from_name(safe_user.get("name"), safe_user.get("email"))
    return {"user": safe_user, "token": token}


def _parse_dt(val: Any) -> datetime | None:
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if isinstance(val, str):
        try:
            parsed = datetime.fromisoformat(val)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def get_user_from_token(
    raw_token: str,
    *,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Validate a bearer token and return the authenticated user document."""
    token = raw_token.strip() if isinstance(raw_token, str) else ""
    if not token:
        raise AuthenticationError("Missing authentication token.")

    database = db if db is not None else get_database()
    token_hash = _hash_token(token)
    try:
        session = database["sessions"].find_one({"token_hash": token_hash})
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to verify session: {_sanitize_error(exc)}"
        ) from exc

    if session is None or session.get("revoked"):
        raise AuthenticationError("Session is invalid or signed out. Please sign in again.")

    expires_at = _parse_dt(session.get("expires_at"))
    if expires_at is not None and expires_at <= utc_now():
        raise AuthenticationError("Session expired. Please sign in again.")

    user_id = str(session.get("user_id") or "")
    try:
        user_doc = database["users"].find_one({"user_id": user_id})
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to load authenticated user: {_sanitize_error(exc)}"
        ) from exc

    if user_doc is None:
        raise AuthenticationError("User account not found.")

    safe_user = _serialize_document(user_doc) or {"user_id": user_id}
    if not safe_user.get("gender") or safe_user.get("gender") == "neutral":
        safe_user["gender"] = infer_gender_from_name(safe_user.get("name"), safe_user.get("email"))
    return safe_user


def update_user_profile(
    user_id: str,
    *,
    name: str | None = None,
    gender: str | None = None,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Update authenticated user's display name or AI guide gender persona."""
    updates: dict[str, Any] = {"updated_at": utc_now()}
    if name is not None and name.strip():
        updates["name"] = name.strip()
    if gender is not None:
        updates["gender"] = normalize_gender(gender)

    database = db if db is not None else get_database()
    try:
        updated = database["users"].find_one_and_update(
            {"user_id": user_id},
            {"$set": updates},
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to update profile: {_sanitize_error(exc)}"
        ) from exc

    if updated is None:
        raise AuthenticationError("User account not found.")
    return _serialize_document(updated) or {"user_id": user_id, **updates}


def revoke_token(raw_token: str, *, db: Database[Any] | None = None) -> None:
    """Revoke an active bearer session token."""
    token = raw_token.strip() if isinstance(raw_token, str) else ""
    if not token:
        return
    database = db if db is not None else get_database()
    try:
        database["sessions"].find_one_and_update(
            {"token_hash": _hash_token(token)},
            {"$set": {"revoked": True, "revoked_at": utc_now()}},
        )
    except PyMongoError as exc:
        raise DatabaseOperationError(
            f"Failed to revoke session: {_sanitize_error(exc)}"
        ) from exc
