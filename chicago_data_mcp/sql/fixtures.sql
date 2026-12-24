-- Small, hand-built synthetic fixture (#28 Testing Decisions). Never real portal data,
-- except the official Community Area names.

-- All 77 official Community Areas, so that a name can tie or come close as it does with the real list.
INSERT INTO community_areas (id, name) VALUES
    (1, 'Rogers Park'),
    (2, 'West Ridge'),
    (3, 'Uptown'),
    (4, 'Lincoln Square'),
    (5, 'North Center'),
    (6, 'Lake View'),
    (7, 'Lincoln Park'),
    (8, 'Near North Side'),
    (9, 'Edison Park'),
    (10, 'Norwood Park'),
    (11, 'Jefferson Park'),
    (12, 'Forest Glen'),
    (13, 'North Park'),
    (14, 'Albany Park'),
    (15, 'Portage Park'),
    (16, 'Irving Park'),
    (17, 'Dunning'),
    (18, 'Montclare'),
    (19, 'Belmont Cragin'),
    (20, 'Hermosa'),
    (21, 'Avondale'),
    (22, 'Logan Square'),
    (23, 'Humboldt Park'),
    (24, 'West Town'),
    (25, 'Austin'),
    (26, 'West Garfield Park'),
    (27, 'East Garfield Park'),
    (28, 'Near West Side'),
    (29, 'North Lawndale'),
    (30, 'South Lawndale'),
    (31, 'Lower West Side'),
    (32, 'Loop'),
    (33, 'Near South Side'),
    (34, 'Armour Square'),
    (35, 'Douglas'),
    (36, 'Oakland'),
    (37, 'Fuller Park'),
    (38, 'Grand Boulevard'),
    (39, 'Kenwood'),
    (40, 'Washington Park'),
    (41, 'Hyde Park'),
    (42, 'Woodlawn'),
    (43, 'South Shore'),
    (44, 'Chatham'),
    (45, 'Avalon Park'),
    (46, 'South Chicago'),
    (47, 'Burnside'),
    (48, 'Calumet Heights'),
    (49, 'Roseland'),
    (50, 'Pullman'),
    (51, 'South Deering'),
    (52, 'East Side'),
    (53, 'West Pullman'),
    (54, 'Riverdale'),
    (55, 'Hegewisch'),
    (56, 'Garfield Ridge'),
    (57, 'Archer Heights'),
    (58, 'Brighton Park'),
    (59, 'Mckinley Park'),
    (60, 'Bridgeport'),
    (61, 'New City'),
    (62, 'West Elsdon'),
    (63, 'Gage Park'),
    (64, 'Clearing'),
    (65, 'West Lawn'),
    (66, 'Chicago Lawn'),
    (67, 'West Englewood'),
    (68, 'Englewood'),
    (69, 'Greater Grand Crossing'),
    (70, 'Ashburn'),
    (71, 'Auburn Gresham'),
    (72, 'Beverly'),
    (73, 'Washington Heights'),
    (74, 'Mount Greenwood'),
    (75, 'Morgan Park'),
    (76, 'Ohare'),
    (77, 'Edgewater');

-- The one Chicago tract our recorded Census Geocoder responses resolve to (#28 geocoder fake).
INSERT INTO tract_community_area (tract_geoid, community_area_id) VALUES
    ('17031221400', 22),
    -- A Tract whose rideshare figure the city masks (the masked-Tract edge case).
    ('17031230100', 23);

INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on)
VALUES
    -- An unambiguous match within its Community Area.
    ('biz-joes-phones', 'Joseph Verdi LLC', 'Joe''s Phones', 'phones', '2200 N Milwaukee Ave', '8f2664ca106ad82', 22, '2019-01-01', NULL),
    -- Close enough in name to Joe's Phones to make a bare "Joe's Phone" query ambiguous.
    ('biz-joes-phone-repair', 'JPR Inc', 'Joe''s Phone Repair', 'phones', '2210 N Milwaukee Ave', '8f2664ca104515b', 22, '2020-01-01', NULL),
    -- The newest recording, so the latest data date is the day after (2026-01-02): invisible on
    -- its own recording date, visible on the latest data date (ADR 0001).
    ('biz-future-cafe', 'Future Holdings LLC', 'Future Cafe', 'cafes', '1200 N Western Ave', '8f2664cae54a656', 23, '2026-01-01', NULL),
    -- Recorded on 2025-07-01: invisible on that as_of, visible from the next day.
    ('biz-humboldt-bakery', 'Humboldt Bakery LLC', 'Humboldt Bakery', 'restaurants', '1300 N California Ave', '8f2664cae54a700', 23, '2025-07-01', NULL),
    -- Its licence is cancelled on 2025-12-01, after the early test as_of, so it must still read 'active'
    -- then and on 2025-12-01 itself, and 'ended' from the next day.
    ('biz-logan-diner', 'Logan Diner Inc', 'Logan Diner', 'restaurants', '2400 N Milwaukee Ave', '8f2664ca1c9e95e', 22, '2015-01-01', '2025-12-01'),
    -- Unambiguous alone, but name-ambiguous with Bright Lights Cafe below unless filtered by Community Area.
    ('biz-bright-light-cafe', 'Bright Light Cafe LLC', 'Bright Light Cafe', 'cafes', '3400 N Broadway', '8f2664c16310c1b', 6, '2018-01-01', NULL),
    ('biz-bright-lights-cafe', 'Bright Lights Inc', 'Bright Lights Cafe', 'cafes', '2000 N Halsted St', '8f2664c13c1b92c', 7, '2018-01-01', NULL),
    -- Two sites trading under the exact same name (a small chain): an identical-score tie, so a
    -- name search with no Community Area filter is always ambiguous, regardless of the threshold.
    ('biz-starbrew-1', 'Starbrew Coffee Corp', 'Starbrew Coffee', 'cafes', '800 W Chicago Ave', '8f2664cad465558', 24, '2017-01-01', NULL),
    ('biz-starbrew-2', 'Starbrew Coffee Corp', 'Starbrew Coffee', 'cafes', '1200 W Madison St', '8f2664c1a4dbdb6', 28, '2017-01-01', NULL),
    -- In no Walk-in Category: still a Business find_business must return.
    ('biz-lakeview-bank', 'Lakeview Savings Bank', 'Lakeview Savings Bank', 'banks', '3201 N Ashland Ave', '8f2664c16310d00', 6, '2010-01-01', NULL),
    -- The as-of edge cases below (#28 Testing Decisions), read through stub_as_of.sql's functions.
    ('biz-wicker-tacos', 'Wicker Tacos LLC', 'Wicker Tacos', 'restaurants', '1500 N Damen Ave', '8f2664cac1136cd', 22, '2022-01-01', NULL),
    ('biz-kedzie-noodles', 'Kedzie Noodles LLC', 'Kedzie Noodles', 'restaurants', '2600 N Kedzie Ave', '8f2664ca1c83341', 22, '2023-07-01', NULL),
    ('biz-armitage-grill', 'Armitage Grill LLC', 'Armitage Grill', 'restaurants', '2800 W Armitage Ave', '8f2664ca176c019', 22, '2021-01-01', NULL),
    ('biz-damen-deli', 'Damen Deli LLC', 'Damen Deli', 'restaurants', '2300 N Damen Ave', '8f2664ca176c01a', 22, '2021-01-01', NULL),
    ('biz-fullerton-pizza', 'Fullerton Pizza LLC', 'Fullerton Pizza', 'restaurants', '2500 W Fullerton Ave', '8f2664ca1c83342', 22, '2023-07-01', NULL);

INSERT INTO stub_licence_terms (business_id, status, term_start, term_end, recorded_on) VALUES
    -- A plain Survival: an unbroken second term recorded long ago.
    ('biz-logan-diner', 'issued', '2015-01-01', '2016-12-31', '2015-01-01'),
    ('biz-logan-diner', 'issued', '2017-01-01', '2018-12-31', '2017-01-01'),
    -- A C_LOC long after its first term: a later move, not a Relocation of this Opening.
    ('biz-logan-diner', 'C_LOC', NULL, NULL, '2020-03-01'),
    -- Recorded after 2025-06-30: invisible on that as_of.
    ('biz-humboldt-bakery', 'issued', '2025-07-01', '2027-06-30', '2025-07-01'),
    -- A backdated renewal recorded on 2025-08-01: "not renewed" as of 2025-06-30, a Survival from 2025-08-02.
    ('biz-wicker-tacos', 'issued', '2022-01-01', '2023-12-31', '2022-01-01'),
    ('biz-wicker-tacos', 'issued', '2024-01-01', '2025-12-31', '2025-08-01'),
    -- First term ends 2025-01-31, so its 12-month wait runs until 2026-01-31: not yet a Lookalike.
    ('biz-kedzie-noodles', 'issued', '2023-07-01', '2025-01-31', '2023-07-01'),
    -- A C_LOC Relocation, followed by a renewal that would otherwise make it a Survival.
    ('biz-armitage-grill', 'issued', '2021-01-01', '2022-12-31', '2021-01-01'),
    ('biz-armitage-grill', 'C_LOC', NULL, NULL, '2022-06-01'),
    ('biz-armitage-grill', 'issued', '2023-01-01', '2024-12-31', '2023-01-01'),
    -- A C_LOC Relocation never renewed: it must not read as a Closure either.
    ('biz-damen-deli', 'issued', '2021-01-01', '2022-12-31', '2021-01-01'),
    ('biz-damen-deli', 'C_LOC', NULL, NULL, '2022-05-01'),
    -- Renewed, but its 12-month wait runs until 2026-01-31: the wait holds for survivors too (ADR 0001).
    ('biz-fullerton-pizza', 'issued', '2023-07-01', '2025-01-31', '2023-07-01'),
    ('biz-fullerton-pizza', 'issued', '2025-02-01', '2027-01-31', '2025-01-15');

INSERT INTO stub_rideshare_tract (tract_geoid, trips_per_km2_month) VALUES
    ('17031221400', 120.5),
    ('17031230100', NULL);

INSERT INTO stub_rideshare_community_area (community_area_id, trips_per_km2_month) VALUES
    (22, 95.0),
    (23, 80.0);

-- One stretch of Division Street for street_history (#55), counted as of 2025-06-30.
INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on,
     street_number, street_direction, street_name, street_suffix, opening_date, opening_recorded_on)
VALUES
    ('501-1', 'Late Papers LLC', 'Quill Espresso', 'cafes', '1901 W DIVISION ST', '8f2664cac1136ce', 24, '2021-03-01', NULL, 1901, 'W', 'DIVISION', 'ST', '2021-03-01', '2021-03-01'),
    ('502-1', 'Never Renewed LLC', 'Ember Grillhouse', 'restaurants', '1910 W DIVISION ST 1ST', '8f2664cac1136ce', 24, '2022-05-01', '2024-04-30', 1910, 'W', 'DIVISION', 'ST', '2022-05-01', '2022-05-01'),
    ('503-1', 'Came Back LLC', 'Walnut Tavern', 'restaurants', '1920 W DIVISION ST', '8f2664cac1136ce', 24, '2019-01-01', NULL, 1920, 'W', 'DIVISION', 'ST', '2019-01-01', '2019-01-01'),
    ('504-1', 'Moved Away LLC', 'Velvet Hem', 'clothing', '1930 W DIVISION ST', '8f2664cac1136ce', 24, '2021-01-01', '2022-12-31', 1930, 'W', 'DIVISION', 'ST', '2021-01-01', '2021-01-01'),
    ('505-1', 'Revoked LLC', 'Zephyr Roasters', 'cafes', '1940 W DIVISION ST', '8f2664cac1136ce', 24, '2023-01-01', '2024-03-15', 1940, 'W', 'DIVISION', 'ST', '2023-01-01', '2023-01-01'),
    ('506-1', 'Office LLC', 'Ledger Accounting', 'other', '1950 W DIVISION ST 4TH', '8f2664cac1136ce', 24, '2022-01-01', NULL, 1950, 'W', 'DIVISION', 'ST', '2022-01-01', '2022-01-01'),
    ('507-1', 'Just Expired LLC', 'Cobalt Nails', 'personal_care', '1960 W DIVISION ST', '8f2664cac1136ce', 24, '2023-06-01', '2025-05-31', 1960, 'W', 'DIVISION', 'ST', '2023-06-01', '2023-06-01'),
    ('508-1', 'Other Half LLC', 'Pebble Pho', 'restaurants', '1970 E DIVISION ST', '8f2664cac1136ce', 24, '2024-01-01', NULL, 1970, 'E', 'DIVISION', 'ST', '2024-01-01', '2024-01-01');

INSERT INTO licences
    (licence_id, business_id, account_number, licence_code, application_type, term_start, term_end, recorded_on, ended_on)
VALUES
    -- Its last renewal is backdated: recorded on 2025-08-01, five months after the term it continues.
    ('L1', '501-1', '501', '1010', 'ISSUE', '2021-03-01', '2023-02-28', '2021-03-01', NULL),
    ('L2', '501-1', '501', '1010', 'RENEW', '2023-03-01', '2025-02-28', '2023-02-20', NULL),
    ('L3', '501-1', '501', '1010', 'RENEW', '2025-03-01', '2027-02-28', '2025-08-01', NULL),
    ('L4', '502-1', '502', '1010', 'ISSUE', '2022-05-01', '2024-04-30', '2022-05-01', NULL),
    -- Unlicensed for 17 months, then back: a Lapse in 2020, not an Exit.
    ('L5', '503-1', '503', '1010', 'ISSUE', '2019-01-01', '2020-12-31', '2019-01-01', NULL),
    ('L6', '503-1', '503', '1010', 'RENEW', '2022-06-01', '2026-05-31', '2022-06-01', NULL),
    -- A Relocation to site 2, which is not on this street.
    ('L7', '504-1', '504', '1010', 'ISSUE', '2021-01-01', '2022-12-31', '2021-01-01', NULL),
    ('L8', '504-2', '504', '1010', 'C_LOC', '2022-11-01', '2024-10-31', '2022-10-20', NULL),
    -- Revoked in the middle of its term.
    ('L9', '505-1', '505', '1010', 'ISSUE', '2023-01-01', '2024-12-31', '2023-01-01', '2024-03-15'),
    ('L10', '506-1', '506', '1010', 'ISSUE', '2022-01-01', '2026-12-31', '2022-01-01', NULL),
    -- Expired 30 days before 2025-06-30: still inside the wait for a late renewal.
    ('L11', '507-1', '507', '1010', 'ISSUE', '2023-06-01', '2025-05-31', '2023-06-01', NULL),
    ('L12', '508-1', '508', '1010', 'ISSUE', '2024-01-01', '2025-12-31', '2024-01-01', NULL);

-- 21 Exits on one stretch of Augusta Boulevard, one more than street_history lists.
INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on,
     street_number, street_direction, street_name, street_suffix, opening_date, opening_recorded_on)
SELECT '6' || lpad(n::text, 2, '0') || '-1', 'Qx ' || n, 'Qx ' || n, 'cafes', (2000 + n) || ' W AUGUSTA BLVD', '8f2664cac1136ce', 24,
    '2022-01-01', '2023-12-31', 2000 + n, 'W', 'AUGUSTA', 'BLVD', '2022-01-01', '2022-01-01'
FROM generate_series(1, 21) AS n;

INSERT INTO licences
    (licence_id, business_id, account_number, licence_code, application_type, term_start, term_end, recorded_on, ended_on)
SELECT 'A' || n, '6' || lpad(n::text, 2, '0') || '-1', '6' || lpad(n::text, 2, '0'), '1010', 'ISSUE',
    '2022-01-01', '2023-12-31', '2022-01-01', NULL
FROM generate_series(1, 21) AS n;

-- For find_business (#52). One long licence for each Business above that has none.
INSERT INTO licences
    (licence_id, business_id, account_number, licence_code, application_type, term_start, term_end, recorded_on, ended_on)
SELECT 'F-' || business_id, business_id, business_id, '1010', 'ISSUE', recorded_on, '2027-12-31', recorded_on, ended_recorded_on
FROM businesses
WHERE business_id LIKE 'biz-%';

INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on)
VALUES
    -- Shares one word with Starbrew Coffee: over the similarity threshold, but far behind an exact match.
    ('701-1', 'Starbrew Supply Inc', 'Starbrew Supply', 'other', '4100 W Grand Ave', '8f2664cad465558', 23, '2017-01-01', NULL);

-- A chain of 7 sites with one name. Only the last one is still licensed.
INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on)
SELECT '702-' || n, 'Nimbus Bagels LLC', 'Nimbus Bagels', 'cafes', (100 * n) || ' N State St', '8f2664cad465558', 24,
    '2018-01-01', CASE WHEN n < 7 THEN DATE '2019-12-31' END
FROM generate_series(1, 7) AS n;

INSERT INTO licences
    (licence_id, business_id, account_number, licence_code, application_type, term_start, term_end, recorded_on, ended_on)
SELECT 'N' || n, '702-' || n, '702', '1010', 'ISSUE', '2018-01-01', CASE WHEN n < 7 THEN DATE '2019-12-31' ELSE '2027-12-31' END,
    '2018-01-01', NULL
FROM generate_series(1, 7) AS n;

-- Two Businesses whose account also has a C_LOC at another site.
INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on)
VALUES
    ('703-1', 'Backdated Relocation LLC', 'Juniper Yarns', 'other', '4200 W Grand Ave', '8f2664cad465558', 23, '2024-01-01', NULL),
    ('704-1', 'Second Site LLC', 'Marigold Framing', 'other', '4300 W Grand Ave', '8f2664cad465558', 23, '2024-01-01', NULL);

INSERT INTO licences
    (licence_id, business_id, account_number, licence_code, application_type, term_start, term_end, recorded_on, ended_on)
VALUES
    -- A Relocation that starts on 2025-03-01 but is recorded only on 2025-05-01.
    ('R1', '703-1', '703', '1010', 'ISSUE', '2024-01-01', '2025-12-31', '2024-01-01', NULL),
    ('R2', '703-2', '703', '1010', 'C_LOC', '2025-03-01', '2027-02-28', '2025-05-01', NULL),
    -- The C_LOC is for another licence code, so the licence at this site did not relocate.
    ('R3', '704-1', '704', '1010', 'ISSUE', '2024-01-01', '2025-12-31', '2024-01-01', NULL),
    ('R4', '704-2', '704', '1475', 'C_LOC', '2025-03-01', '2027-02-28', '2025-02-20', NULL);
