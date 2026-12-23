"""From raw portal rows to `businesses` rows (#32), on synthetic rows."""

from collections import Counter
from datetime import date

import pytest

from chicago_data_mcp.address import Street, StreetAddress, parse_address, parse_street, street_readings
from data.build import BUSINESS_COLUMNS, business_row, read_licences
from data.categories import NOT_WALK_IN, categorise

COFFEE = "Preparation and Sale of Coffee and/or Drinks"
DINING = "Sale of Food Prepared Onsite With Dining Area"
SNACKS = "Retail Sales of General Merchandise and Non-Perishable Food"
HAIR = "Hair Services"
SNAPSHOT = date(2026, 12, 21)


def portal_row(**changes: str) -> dict[str, str]:
    return {
        "license_id": "1",
        "account_number": "100",
        "site_number": "1",
        "legal_name": "SYNTHETIC LLC",
        "doing_business_as_name": "SYNTHETIC",
        "address": "1520 N MILWAUKEE AVE  1ST",
        "city": "CHICAGO",
        "community_area": "24",
        "license_code": "1006",
        "license_description": "Retail Food Establishment",
        "business_activity": COFFEE,
        "application_type": "ISSUE",
        "license_start_date": "2022-01-01T00:00:00.000",
        "expiration_date": "2023-12-31T00:00:00.000",
        "date_issued": "2022-01-05T00:00:00.000",
        "license_status": "AAI",
        "license_status_change_date": "",
        "latitude": "41.91",
        "longitude": "-87.67",
        **changes,
    }


def business(*rows: dict[str, str]) -> dict:
    dropped = Counter()
    return dict(zip(BUSINESS_COLUMNS, business_row(list(read_licences(rows, dropped)), SNAPSHOT, dropped), strict=True))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1520 N MILWAUKEE AVE  1ST 101", StreetAddress(1520, Street("MILWAUKEE", "N", "AVE"))),
        ("1020  MILWAUKEE AVE 2ND 227", StreetAddress(1020, Street("MILWAUKEE", None, "AVE"))),
        ("3400 N BROADWAY  1ST", StreetAddress(3400, Street("BROADWAY", "N"))),
        ("2300 N ST LOUIS AVE", StreetAddress(2300, Street("ST LOUIS", "N", "AVE"))),
        ("10600 S AVENUE L", StreetAddress(10600, Street("AVENUE L", "S"))),
        ("1500 W NORTH AVE", StreetAddress(1500, Street("NORTH", "W", "AVE"))),
        ("7100 S SOUTH SHORE DR", StreetAddress(7100, Street("SOUTH SHORE", "S", "DR"))),
        ("CITYWIDE", None),
    ],
)
def test_a_licence_address_is_reduced_to_its_number_and_street(text, expected):
    assert parse_address(text) == expected


@pytest.mark.parametrize("text", ["N Milwaukee Ave", "north milwaukee avenue", "N. Milwaukee Ave., Chicago"])
def test_the_ways_a_user_writes_a_street_give_one_street(text):
    assert parse_street(text) == Street("MILWAUKEE", "N", "AVE")


@pytest.mark.parametrize(
    ("text", "readings"),
    [
        ("North Ave", [Street("NORTH", None, "AVE")]),
        ("North Avenue, Chicago", [Street("NORTH", None, "AVE")]),
        ("South Shore Dr", [Street("SHORE", "S", "DR"), Street("SOUTH SHORE", None, "DR")]),
        ("S South Shore Dr", [Street("SOUTH SHORE", "S", "DR")]),
    ],
)
def test_a_street_named_with_a_direction_word_is_read_both_ways_when_it_could_be_either(text, readings):
    assert street_readings(text) == readings


@pytest.mark.parametrize(
    ("licences", "category"),
    [
        ([("Retail Food", f"{DINING} | {COFFEE}")], "cafes"),
        ([("Tavern", "")], "restaurants"),
        ([("Limited", f"{HAIR} | {SNACKS}")], "personal_care"),
        ([("Limited", SNACKS)], "convenience"),
        ([("Mobile Food License", COFFEE)], NOT_WALK_IN),
        ([("Limited", "Hair Services (Home Based Business)")], NOT_WALK_IN),
        ([("Limited", "")], None),
    ],
)
def test_the_category_follows_the_precedence_and_exclusion_rules(licences, category):
    assert categorise(licences) == category


def test_a_first_issue_is_the_opening_and_keeps_the_day_it_was_recorded():
    row = business(portal_row())

    assert (row["business_id"], row["category"]) == ("100-1", "cafes")
    assert (row["opening_date"], row["opening_recorded_on"]) == (date(2022, 1, 1), date(2022, 1, 5))
    assert (row["street_number"], row["street_name"]) == (1520, "MILWAUKEE")


@pytest.mark.parametrize("first_record", ["RENEW", "C_LOC"])
def test_a_business_whose_first_record_is_not_an_issue_has_no_opening(first_record):
    row = business(
        portal_row(application_type=first_record),
        portal_row(license_id="2", license_start_date="2023-01-01T00:00:00.000"),
    )

    assert row["opening_date"] is None


def test_a_business_older_than_recorded_activities_takes_the_first_category_that_is_known():
    row = business(
        portal_row(business_activity=""),
        portal_row(license_id="2", application_type="RENEW", license_start_date="2023-01-01T00:00:00.000"),
    )

    assert row["category"] == "cafes"


def test_the_address_is_the_one_first_recorded_so_a_later_record_cannot_move_the_business():
    row = business(
        portal_row(),
        portal_row(license_id="2", application_type="RENEW", license_start_date="2024-01-01T00:00:00.000",
                   date_issued="2024-01-05T00:00:00.000", address="1530 N MILWAUKEE AVE"),
    )  # fmt: skip

    assert (row["address"], row["street_number"]) == ("1520 N MILWAUKEE AVE 1ST", 1520)


def test_a_revoked_licence_ends_on_the_day_it_was_revoked():
    row = business(portal_row(license_status="REV", license_status_change_date="2022-06-01T00:00:00.000"))

    assert row["ended_recorded_on"] == date(2022, 6, 1)


def test_rows_that_cannot_be_dated_or_are_outside_chicago_are_dropped_and_counted():
    dropped = Counter()
    rows = [
        portal_row(city="EVANSTON"),
        portal_row(date_issued=""),
        portal_row(expiration_date="2021-01-01T00:00:00.000"),
    ]

    assert list(read_licences(rows, dropped)) == []
    assert dropped.total() == 3
