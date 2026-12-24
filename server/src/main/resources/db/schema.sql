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

ALTER TABLE foods
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now();

ALTER TABLE foods DROP CONSTRAINT IF EXISTS foods_storage_location_check;
UPDATE foods SET storage_location = 'pantry' WHERE storage_location = 'room';
ALTER TABLE foods ADD CONSTRAINT foods_storage_location_check
    CHECK (storage_location IN ('freezer', 'chiller', 'pantry'));

ALTER TABLE foods DROP CONSTRAINT IF EXISTS foods_freshness_min_check;
ALTER TABLE foods ADD CONSTRAINT foods_freshness_min_check
    CHECK (freshness_score >= 0.30) NOT VALID;

ALTER TABLE foods DROP CONSTRAINT IF EXISTS foods_name_allowed_check;
ALTER TABLE foods ADD CONSTRAINT foods_name_allowed_check
    CHECK (freshness_score IS NULL OR name IN ('Apple', 'Banana', 'Beef', 'Carrot', 'Chicken',
                    'Cucumber', 'Mango', 'Orange', 'Potato', 'Tomato')) NOT VALID;

CREATE TABLE IF NOT EXISTS shelf_life_rules (
    food_name    VARCHAR(100) PRIMARY KEY,
    freezer_days INTEGER NOT NULL CHECK (freezer_days >= 0),
    chiller_days INTEGER NOT NULL CHECK (chiller_days >= 0),
    pantry_days  INTEGER NOT NULL CHECK (pantry_days >= 0)
);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'shelf_life_rules'
          AND column_name = 'room_days'
    ) THEN
        ALTER TABLE shelf_life_rules RENAME COLUMN room_days TO pantry_days;
    END IF;
END $$;

DELETE FROM shelf_life_rules
WHERE food_name NOT IN ('apple', 'banana', 'beef', 'carrot', 'chicken',
                        'cucumber', 'mango', 'orange', 'potato', 'tomato');

-- Baseline values follow ml/data/labels.json (half-day values floored for food safety).
INSERT INTO shelf_life_rules (food_name, freezer_days, chiller_days, pantry_days) VALUES
    ('apple',    240, 35, 21),
    ('banana',    75,  3,  3),
    ('beef',     240,  4,  0),
    ('carrot',   330, 17,  4),
    ('chicken',  270,  1,  0),
    ('cucumber',   0,  5,  3),
    ('mango',    210,  7,  4),
    ('orange',   330, 15, 10),
    ('potato',   330, 10, 45),
    ('tomato',    60,  6,  3)
ON CONFLICT (food_name) DO UPDATE SET
    freezer_days = EXCLUDED.freezer_days,
    chiller_days = EXCLUDED.chiller_days,
    pantry_days  = EXCLUDED.pantry_days;

CREATE TABLE IF NOT EXISTS users (
    id            UUID         PRIMARY KEY,
    name          VARCHAR(100) NOT NULL CHECK (length(trim(name)) > 0),
    email         VARCHAR(255) NOT NULL CHECK (length(trim(email)) > 0),
    password_hash TEXT         NOT NULL,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower ON users (lower(email));