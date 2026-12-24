CREATE TABLE IF NOT EXISTS foods (
     id                  UUID PRIMARY KEY,
     name                VARCHAR(100) NOT NULL
         CHECK (length(trim(name)) > 0),
     storage_location    VARCHAR(20)  NOT NULL
         CHECK (storage_location IN ('freezer', 'chiller', 'pantry')),
     storage_date        DATE         NOT NULL,
     freshness_score     DECIMAL(4,3)
         CHECK (freshness_score >= 0 AND freshness_score <= 1),
     estimated_days_left INTEGER      NOT NULL
         CHECK (estimated_days_left >= 0),
     expiry_date         DATE         NOT NULL,
     created_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
     updated_at          TIMESTAMPTZ  NOT NULL DEFAULT now()
);

ALTER TABLE foods DROP CONSTRAINT IF EXISTS foods_storage_location_check;
UPDATE foods SET storage_location = 'pantry' WHERE storage_location = 'room';
ALTER TABLE foods ADD CONSTRAINT foods_storage_location_check
    CHECK (storage_location IN ('freezer', 'chiller', 'pantry'));

ALTER TABLE foods DROP CONSTRAINT IF EXISTS foods_freshness_min_check;
ALTER TABLE foods ADD CONSTRAINT foods_freshness_min_check
    CHECK (freshness_score >= 0.30) NOT VALID;


CREATE TABLE IF NOT EXISTS shelf_life_rules (
    food_name    VARCHAR(100) PRIMARY KEY,
    freezer_days INTEGER NOT NULL CHECK (freezer_days >= 0),
    chiller_days INTEGER NOT NULL CHECK (chiller_days >= 0),
    pantry_days  INTEGER NOT NULL CHECK (pantry_days >= 0)
);

DELETE FROM shelf_life_rules
WHERE food_name NOT IN ('apple', 'banana', 'beef', 'carrot', 'chicken',
                        'cucumber', 'mango', 'orange', 'potato', 'tomato');

INSERT INTO shelf_life_rules (food_name, freezer_days, chiller_days, pantry_days) VALUES
    ('apple',     240,   35, 21),
    ('banana',    75,  3,  3.5),
    ('beef', 240, 4,  0),
    ('carrot',    330, 17.5,  4),
    ('chicken',  240,  1.5,  0),
    ('cucumber',  0, 5, 3.5),
    ('mango', 210, 7,  4),
    ('orange',  330,  15.5,  10),
    ('potato',   330, 10.5, 45),
    ('tomato',    60,  6,  3)
ON CONFLICT (food_name) DO UPDATE SET
  freezer_days = EXCLUDED.freezer_days,
  chiller_days = EXCLUDED.chiller_days,
  pantry_days    = EXCLUDED.pantry_days;