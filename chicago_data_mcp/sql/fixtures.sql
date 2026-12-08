-- Small, hand-built synthetic fixture (#28 Testing Decisions). Never real portal data.

INSERT INTO community_areas (id, name) VALUES
    (1, 'Rogers Park'),
    (6, 'Lake View'),
    (7, 'Lincoln Park'),
    (21, 'Avondale'),
    (22, 'Logan Square'),
    (23, 'Humboldt Park'),
    (24, 'West Town'),
    (28, 'Near West Side');

-- The one tract our fake Census responses resolve to (#28 geocoder fake).
INSERT INTO tract_community_area (tract_geoid, community_area_id) VALUES
    ('17031211700', 22);

INSERT INTO businesses
    (business_id, legal_name, trading_name, category, address, location_h3, community_area_id, recorded_on, ended_recorded_on)
VALUES
    -- An unambiguous match within its Community Area.
    ('biz-joes-phones', 'Joseph Verdi LLC', 'Joe''s Phones', 'phones', '2200 N Milwaukee Ave', '8f2664ca1c98342', 22, '2019-01-01', NULL),
    -- Close enough in name to Joe's Phones to make a bare "Joe's Phone" query ambiguous.
    ('biz-joes-phone-repair', 'JPR Inc', 'Joe''s Phone Repair', 'phones', '2210 N Milwaukee Ave', '8f2664ca1c9d85e', 22, '2020-01-01', NULL),
    -- Recorded after every as_of used in tests: must never appear (ADR 0001).
    ('biz-future-cafe', 'Future Holdings LLC', 'Future Cafe', 'cafes', '1200 N Western Ave', '8f2664cae54a656', 23, '2026-01-01', NULL),
    -- Its ending is recorded only after the early test as_of, so it must still read 'active' then,
    -- and 'ended' once as_of passes the recording date (the backdated-ending edge case).
    ('biz-logan-diner', 'Logan Diner Inc', 'Logan Diner', 'restaurants', '2400 N Milwaukee Ave', '8f2664ca1c9e95e', 22, '2015-01-01', '2025-12-01'),
    -- Unambiguous alone, but name-ambiguous with Bright Lights Cafe below unless filtered by Community Area.
    ('biz-bright-light-cafe', 'Bright Light Cafe LLC', 'Bright Light Cafe', 'cafes', '3400 N Broadway', '8f2664c16310c1b', 6, '2018-01-01', NULL),
    ('biz-bright-lights-cafe', 'Bright Lights Inc', 'Bright Lights Cafe', 'cafes', '2000 N Halsted St', '8f2664c13c1b92c', 7, '2018-01-01', NULL),
    -- Two sites trading under the exact same name (a small chain): an identical-score tie, so a
    -- name search with no Community Area filter is always ambiguous, regardless of the threshold.
    ('biz-starbrew-1', 'Starbrew Coffee Corp', 'Starbrew Coffee', 'cafes', '800 W Chicago Ave', '8f2664cad465558', 24, '2017-01-01', NULL),
    ('biz-starbrew-2', 'Starbrew Coffee Corp', 'Starbrew Coffee', 'cafes', '1200 W Madison St', '8f2664c1a4dbdb6', 28, '2017-01-01', NULL);
