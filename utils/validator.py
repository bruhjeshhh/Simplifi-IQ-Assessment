"""Validate incoming lead form data."""

import re


def validate_lead(data: dict) -> list[str]:
    errors = []

    if not data.get("name", "").strip():
        errors.append("Name is required.")

    email = data.get("email", "").strip()
    if not email:
        errors.append("Email is required.")
    elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        errors.append("Invalid email address.")

    if not data.get("company", "").strip():
        errors.append("Company name is required.")

    website = data.get("website", "").strip()
    if website and not re.match(r"^(https?://)?[\w\-]+(\.[\w\-]+)+", website):
        errors.append("Invalid website URL.")

    return errors
