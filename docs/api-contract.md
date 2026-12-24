# FOOD MANAGEMENT SYSTEM: API CONTRACT 1.2.0

- **Status:** Sprint 3 implementation baseline (food status thresholds approved by the Product Owner)
- **Version:** 1.2.0
- **Architecture:** Kotlin Android (Jetpack Compose) → Ktor Backend → Python FastAPI ML Service
- **Database:** PostgreSQL
- **API testing:** Postman

---

## Table of Contents

1. [System Architecture](#1-system-architecture)
2. [API General Standards](#2-api-general-standards)
3. [External API Contract: Android to Ktor](#3-external-api-contract-android-to-ktor)
4. [Internal API Contract: Ktor to Python FastAPI](#4-internal-api-contract-ktor-to-python-fastapi)
5. [Database Contract: PostgreSQL](#5-database-contract-postgresql)
6. [Standard Error Handling](#6-standard-error-handling)
7. [Validation Rules](#7-validation-rules)
8. [Integration Testing Requirements](#8-integration-testing-requirements)
9. [Postman Testing Requirements](#9-postman-testing-requirements)
10. [Development Workflow](#10-development-workflow)
11. [Items Requiring Team Confirmation](#11-items-requiring-team-confirmation)
12. [Revision History](#12-revision-history)

---

# 1. System Architecture

## 1.1 Technology Stack

| Component | Technology | Responsibility |
| :-- | :-- | :-- |
| Mobile Application | Kotlin + Jetpack Compose | User interface and API communication |
| Main Backend | Ktor (Kotlin) | REST API, business logic, validation, orchestration |
| ML Service | Python + FastAPI | Image classification and shelf-life estimation |
| Database | PostgreSQL | Food data storage |
| API Testing | Postman | Endpoint and integration testing |

## 1.2 Architecture Flow

```text
Android Application
(Kotlin + Jetpack Compose)
          |
          | HTTP / REST API
          v
Ktor Backend
- API routing
- Request validation
- Business logic
- ML service integration
- Database management
       /          \
      / HTTP       \ Database connection
     v              v
Python FastAPI   PostgreSQL
- Image            - Food data
  classification   - Food attributes
- Shelf-life
  estimation
```

## 1.3 Communication Rules

1. Android communicates only with the Ktor Backend.
2. Android must not access the Python ML Service directly.
3. Ktor forwards image files from Android to Python.
4. Python is responsible for generating prediction results.
5. Ktor forwards prediction results to Android.
6. Ktor is the only component responsible for communication with PostgreSQL.
7. Python ML Service does not access PostgreSQL directly.

## 1.4 Application Flow

1. User takes or selects a food image.
2. Android sends the image to Ktor.
3. Ktor forwards the image to FastAPI.
4. FastAPI returns three storage recommendations.
5. Ktor validates and forwards all recommendations to Android.
6. User chooses one storage location: Freezer, Chiller, or Pantry.
7. Android sends the selected location and its corresponding `estimated_days_left` to Ktor.
8. Ktor validates the request and saves the selected food data to PostgreSQL.
9. The saved food appears in Food Catalog.

Packaged food or manual input (US-01) skips steps 2–5: the user enters the data manually and Android sends it to Ktor without `freshness_score` (see Section 3.3).

### Flow A: Image Prediction

```text
User takes food image
        |
        v
Android Application
        | POST image
        v
Ktor Backend
        | Forward image
        v
Python FastAPI
        | ML prediction
        v
Ktor Backend
        | Prediction response
        v
Android Application
        |
        v
Display three storage recommendations
```

### Flow B: Save Food

```text
User selects storage location
        |
        v
Android Application
        | POST selected food data
        v
Ktor Backend
        | Validate and process
        v
PostgreSQL
        | Save successful
        v
Ktor Backend
        | 201 Created
        v
Android Application
        |
        v
Refresh Food Catalog
```

---

# 2. API General Standards

## 2.1 Base URL

| Service | Development Base URL |
| :-- | :-- |
| Ktor Backend | `http://localhost:8080` |
| Python FastAPI | `http://localhost:8000` |

Notes:

- These ports are development defaults and must match the actual local configuration.
- Android Emulator accesses the host computer through `10.0.2.2`.
- Android Emulator uses `http://10.0.2.2:8080` to access Ktor running on the host.
- Ktor uses the Python service address appropriate to its runtime environment.
- Do not use `localhost` from Android Emulator to access a service running on the host computer.

## 2.2 API Versioning

- Public API endpoints use the prefix `/api/v1`.
- Internal ML endpoints use the prefix `/internal/v1`.
- The health endpoint `GET /health` is an explicit exception retained as defined in this contract.

## 2.3 HTTP Methods

| Method | Usage |
| :-- | :-- |
| GET | Retrieve data |
| POST | Create data or execute prediction |
| PATCH | Partially update data |
| DELETE | Delete data |

## 2.4 Data Format

1. API responses use JSON.
2. JSON requests use `Content-Type: application/json`.
3. Image uploads use `multipart/form-data`.
4. Field names use `snake_case`.
5. Dates use `YYYY-MM-DD`.
6. Timestamps use ISO 8601 with UTC timezone, for example `2026-11-04T10:00:00Z`.
7. Numeric values are sent as JSON numbers, not strings.
8. Boolean values use `true` or `false`.
9. Optional fields may use `null` only when allowed by the relevant schema.

## 2.5 Image Upload Rules

| Attribute | Standard |
| :-- | :-- |
| Field name | `image` |
| Content type | `multipart/form-data` |
| Allowed formats | JPG, JPEG, PNG |
| Maximum size | 5 MB |
| Required | Yes |

## 2.6 Timeout Configuration

| Configuration | Value |
| :-- | --: |
| Connection timeout | 5 seconds |
| Request timeout | 30 seconds |
| Maximum image size | 5 MB |

The timeout values above apply to the Ktor-to-Python ML Service communication. They must be configured in the actual Ktor HTTP client and are verified during integration testing.

---

# 3. External API Contract: Android to Ktor

These are public endpoints called by the Android application.

## 3.1 Health Check

**Method:** `GET`  
**Endpoint:** `/health`  
**Purpose:** Check whether the Ktor Backend is active.

**Success response: `200 OK`**

```json
{
  "status": "ok",
  "service": "food-management-backend"
}
```

## 3.2 Predict Food Image

**Method:** `POST`  
**Endpoint:** `/api/v1/prediction/predict-image`  
**Purpose:** Send a food image to obtain prediction results from the Python ML Service.

### Request

- Content-Type: `multipart/form-data`
- Field: `image`
- Required: Yes

Example:

```text
POST /api/v1/prediction/predict-image

form-data:
image = tomato.jpg
```

Ktor forwards the image file to Python FastAPI.

### Success response: `200 OK`

```json
{
  "detected_food": "Tomato",
  "confidence": 0.88,
  "freshness_score": 0.85,
  "storage_recommendations": [
    {
      "storage_location": "freezer",
      "estimated_days_left": 30
    },
    {
      "storage_location": "chiller",
      "estimated_days_left": 7
    },
    {
      "storage_location": "pantry",
      "estimated_days_left": 3
    }
  ]
}
```

### Response fields

| Field | Type | Description |
| :-- | :-- | :-- |
| `detected_food` | String | Detected food name |
| `confidence` | Float | Model confidence score, range 0–1 |
| `freshness_score` | Float | Estimated freshness score, range 0–1 |
| `storage_recommendations` | Array | Three storage recommendations |
| `storage_recommendations[].storage_location` | String | Storage location: `freezer`, `chiller`, or `pantry` |
| `storage_recommendations[].estimated_days_left` | Integer | Estimated remaining storage days for that location, range 0–3650 |

### Rules

1. The prediction is produced by the ML service (image classification and shelf-life estimation).
2. The response schema is the contract between the ML service and Ktor. Model updates must keep this schema compatible.
3. Prediction does not save food data to PostgreSQL.
4. Food persistence is performed through `POST /api/v1/foods`.
5. Android may use `detected_food` as the initial food name. The user may correct it, but only to one of the 10 supported food classes (see Section 7.2).
6. The response must contain exactly three recommendations: `freezer`, `chiller`, and `pantry`.
7. `detected_food` is always one of the 10 supported food classes, written in its official spelling.
8. Prediction never rejects spoiled food. Spoiled food is rejected when saving (see Section 3.3).
9. Client behavior when `freshness_score` is below 0.30: Android shows the spoiled-food warning first and disables the Save button, even when `confidence` is also low.
10. Client behavior when `confidence` is below 0.60 and `freshness_score` is 0.30 or higher: Android shows the manual correction fallback (selector of the 10 supported food classes and the three storage locations) and a retake-photo option.

## 3.3 Create Food

**Method:** `POST`  
**Endpoint:** `/api/v1/foods`  
**Purpose:** Save the food data confirmed by the user.

The prediction response provides three recommendations. The user selects exactly one location. Android must send the selected location together with the `estimated_days_left` belonging to that same recommendation.

Example: if the user chooses Chiller, the request is:

### Request

```json
{
  "name": "Tomato",
  "storage_location": "chiller",
  "storage_date": "2026-11-04",
  "freshness_score": 0.85,
  "estimated_days_left": 7
}
```

### Success response: `201 Created`

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "name": "Tomato",
  "storage_location": "chiller",
  "storage_date": "2026-11-04",
  "freshness_score": 0.85,
  "estimated_days_left": 7,
  "expiry_date": "2026-11-11",
  "days_left": 7,
  "status": "fresh"
}
```

### Request example: packaged food or manual input (without `freshness_score`)

```json
{
  "name": "Susu UHT",
  "storage_location": "chiller",
  "storage_date": "2026-11-04",
  "estimated_days_left": 5
}
```

The response is `201 Created` with the same shape as above, with `"freshness_score": null`.

### Rules

1. `name`, `storage_location`, `storage_date`, and `estimated_days_left` are required. `freshness_score` is optional.
2. There are two input paths. Fresh ingredients identified by AI send a `freshness_score` from the prediction response. Packaged food or manual input (US-01) omits `freshness_score` (or sends `null`). The remaining rules depend on the path.
3. When `freshness_score` is present, it must be between 0 and 1. A value below 0.30 means the food is spoiled and the request is rejected with `422 VALIDATION_ERROR`.
4. `storage_location` accepts only `freezer`, `chiller`, or `pantry`.
5. When `freshness_score` is present (fresh ingredient from AI), `name` must be one of the 10 supported food classes (case-insensitive). It is stored in its official spelling.
6. When `freshness_score` is absent or `null` (packaged food or manual input), `name` may be free text of 1–100 characters. The 10-class restriction does not apply.
7. `estimated_days_left` must correspond to the location selected by the user.
8. Only the user's selected location and its estimate are saved. The other two recommendations are not saved as separate food records.
9. Backend calculates `expiry_date` using `storage_date` and `estimated_days_left`.
10. The response includes the created record and its generated ID.
11. `status` follows the food status rules in Section 5.3.

## 3.4 Get All Foods

**Method:** `GET`  
**Endpoint:** `/api/v1/foods`  
**Purpose:** Retrieve all food records for Food Catalog.

### Optional query parameters

| Parameter | Type | Description |
| :-- | :-- | :-- |
| `status` | String | Filter by food status: `expired`, `critical`, `expiring_soon`, or `fresh` (see Section 5.3) |
| `storage_location` | String | Filter by storage location |
| `page` | Integer | Page number |
| `limit` | Integer | Number of records per page |

Example:

```text
GET /api/v1/foods?status=expiring_soon&storage_location=chiller&page=1&limit=20
```

### Success response: `200 OK`

```json
{
  "data": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "name": "Tomato",
      "storage_location": "chiller",
      "storage_date": "2026-11-01",
      "freshness_score": 0.85,
      "estimated_days_left": 5,
      "expiry_date": "2026-11-06",
      "days_left": 5,
      "status": "expiring_soon",
      "created_at": "2026-11-01T10:00:00Z",
      "updated_at": "2026-11-01T10:00:00Z"
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_items": 1,
    "total_pages": 1
  }
}
```

### Empty response: `200 OK`

```json
{
  "data": [],
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_items": 0,
    "total_pages": 0
  }
}
```

## 3.5 Get Food by ID

**Method:** `GET`  
**Endpoint:** `/api/v1/foods/{id}`  
**Purpose:** Retrieve a food record by its ID.

Example:

```text
GET /api/v1/foods/550e8400-e29b-41d4-a716-446655440000
```

### Success response: `200 OK`

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "name": "Tomato",
  "storage_location": "chiller",
  "storage_date": "2026-11-01",
  "freshness_score": 0.85,
  "estimated_days_left": 5,
  "expiry_date": "2026-11-06",
  "days_left": 5,
  "status": "expiring_soon",
  "created_at": "2026-11-01T10:00:00Z",
  "updated_at": "2026-11-01T10:00:00Z"
}
```

If the ID is valid but the food record does not exist, return `404 Not Found`.

## 3.6 Update Food

**Method:** `PATCH`  
**Endpoint:** `/api/v1/foods/{id}`  
**Purpose:** Partially update a food record.

### Request example

Example: the user corrects a misdetected food name (for example from Potato to Tomato).

```json
{
  "name": "Tomato"
}
```

### Rules

1. Only fields included in the request are updated.
2. Fields omitted from the request retain their previous values.
3. Fields designated as non-editable cannot be changed through this request.
4. If a change affects the expiry date, the backend recalculates the relevant derived values.
5. If `storage_location` changes, `estimated_days_left` must also be provided for the newly selected location.
6. Backend recalculates `expiry_date`, `days_left`, and `status` after a relevant update.
7. Backend must not silently retain an estimate that is known to belong to a different storage location.
8. If `name` is changed on a record that has a `freshness_score` (fresh ingredient from AI), the new name must be one of the 10 supported food classes (case-insensitive). It is stored in its official spelling.
9. If `name` is changed on a record without `freshness_score` (packaged food or manual input), the new name may be free text of 1–100 characters.

**Important request rule:** When changing `storage_location`, Android must send the matching `estimated_days_left` in the same PATCH request. The backend validates the field values and stores the pair supplied by the client. The API contract does not define a mechanism for independently proving that the estimate came from a previous prediction response.

### Request example: changing location

```json
{
  "storage_location": "freezer",
  "estimated_days_left": 30
}
```

### Success response: `200 OK`

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "name": "Tomato",
  "storage_location": "freezer",
  "storage_date": "2026-11-01",
  "freshness_score": 0.85,
  "estimated_days_left": 30,
  "expiry_date": "2026-12-01",
  "days_left": 30,
  "status": "fresh",
  "created_at": "2026-11-01T10:00:00Z",
  "updated_at": "2026-11-01T10:30:00Z"
}
```

## 3.7 Delete Food

**Method:** `DELETE`  
**Endpoint:** `/api/v1/foods/{id}`  
**Purpose:** Delete a food record.

### Success response: `204 No Content`

There is no response body when deletion succeeds.

If the ID is valid but the food record does not exist, return `404 Not Found`.

---

# 4. Internal API Contract: Ktor to Python FastAPI

This section defines internal communication between Ktor Backend and Python ML Service. These endpoints are not called directly by Android.

## 4.1 Health Check

**Method:** `GET`  
**Endpoint:** `/internal/v1/health`  
**Purpose:** Check whether Python ML Service is active.

### Success response: `200 OK`

```json
{
  "status": "ok",
  "service": "food-ml-service"
}
```

## 4.2 Prediction

**Method:** `POST`  
**Endpoint:** `/internal/v1/predictions/predict-image`  
**Purpose:** Receive an image from Ktor and return a prediction containing food identification, freshness score, and storage estimates for Freezer, Chiller, and Pantry.

### Request

- Content-Type: `multipart/form-data`
- Field: `image`
- Required: Yes

### Success response: `200 OK`

```json
{
  "detected_food": "Tomato",
  "confidence": 0.88,
  "freshness_score": 0.85,
  "storage_recommendations": [
    {
      "storage_location": "freezer",
      "estimated_days_left": 30
    },
    {
      "storage_location": "chiller",
      "estimated_days_left": 7
    },
    {
      "storage_location": "pantry",
      "estimated_days_left": 3
    }
  ]
}
```

### Prediction response validation

Ktor must validate the Python response:

1. `storage_recommendations` contains exactly three items.
2. All three locations are present: `freezer`, `chiller`, and `pantry`.
3. No location is duplicated or missing.
4. Each item contains `storage_location` and `estimated_days_left`.
5. `estimated_days_left` is an integer between 0 and 3650.
6. `detected_food` is one of the 10 supported food classes.
7. `confidence` and `freshness_score` are between 0 and 1.
8. If the FastAPI response does not match the schema, Ktor returns `502 ML_SERVICE_BAD_RESPONSE` to Android.

### Ktor responsibilities

- Receive image requests from Android.
- Validate the uploaded file.
- Forward the file to Python.
- Read the Python response.
- Validate the response structure and all three storage recommendations.
- Map internal errors to the public error format.
- Forward the prediction response to Android.
- Not select a storage location on behalf of the user.
- Accept the user's selected location through Create Food and persist it to PostgreSQL.

### Python responsibilities

- Receive images from Ktor.
- Validate image format.
- Identify the food type and estimate its freshness.
- Generate three storage estimates, one per storage location.
- Return a response matching the prediction schema.
- Not save food records to PostgreSQL.

## 4.3 Prediction Rules

1. Python runs the trained ML models for food classification and shelf-life estimation.
2. Each prediction returns exactly these locations, each with `storage_location` and `estimated_days_left`:
   - `freezer`
   - `chiller`
   - `pantry`
3. `estimated_days_left` may differ for each storage location. It is an integer between 0 and 3650 and respects the safety limits defined per food in the ML label metadata (`ml/data/labels.json`). For example, Beef and Chicken in `pantry` are `0` days, and Cucumber in `freezer` is `0` days.
4. The same input must produce a consistent and reproducible result for testing.
5. QA keeps reference images for all 10 supported food classes in fresh and rotten conditions for regression testing.
6. All three recommendations are returned in one prediction response.
7. Python does not decide the user's final storage choice. The choice is made in the Android application.

Model updates may change the internal implementation without changing the public Android-to-Ktor contract, as long as the prediction response schema remains compatible.

---

# 5. Database Contract: PostgreSQL

## 5.1 Food Table

**Table name:** `foods`

| Column | Type | Nullable | Description |
| :-- | :-- | :--: | :-- |
| `id` | UUID | No | Primary key |
| `name` | VARCHAR(100) | No | Food name |
| `storage_location` | VARCHAR(20) | No | Selected storage location |
| `storage_date` | DATE | No | Date storage starts |
| `freshness_score` | DECIMAL(4,3) | Yes | Freshness score, range 0.30–1 for new rows; `null` for packaged or manually entered food |
| `estimated_days_left` | INTEGER | No | Estimated remaining storage days at prediction/confirmation |
| `expiry_date` | DATE | No | Predicted expiry date |
| `created_at` | TIMESTAMP WITH TIME ZONE | No | Creation time |
| `updated_at` | TIMESTAMP WITH TIME ZONE | No | Last update time |

`days_left` and `status` are calculated by the backend when data is read, so they are not stored as database columns. If the team decides to store them, the backend must ensure their values are kept up to date.

## 5.2 Database Constraints

1. `id` must be unique and serve as the primary key.
2. `name` must not be empty.
3. `storage_location` accepts only:
   - `freezer`
   - `chiller`
   - `pantry`
4. When present, `freshness_score` must be between 0 and 1, and at least 0.30 for new rows (spoiled food is not stored). It may be `null` for packaged or manually entered food.
5. `estimated_days_left` must not be negative.
6. `created_at` and `updated_at` are managed by the backend.
7. Data deletion must be consistent with the DELETE API response.
8. Legacy records using `room` are migrated to `pantry` on server startup, and `shelf_life_rules.room_days` is renamed to `pantry_days`.

## 5.3 Food Status Rules

Status mapping approved by the Product Owner (Sprint Planning 3) and implemented in the backend:

| Condition | Status | Badge color |
| :-- | :-- | :-- |
| `days_left <= 0` | `expired` | Red |
| `1 <= days_left <= 2` | `critical` | Red |
| `3 <= days_left <= 5` | `expiring_soon` | Yellow |
| `days_left > 5` | `fresh` | Green |

Notes:

- `days_left` is calculated from the current date in the `Asia/Jakarta` timezone and `expiry_date`.
- The red tier is `days_left <= 2`. `expired` separates items that are already past their expiry date from items that are about to expire (`critical`).
- The Android Eat Me First list is sorted by the smallest `days_left` first and uses the same tiers for its badge colors.

---

# 6. Standard Error Handling

All error responses from Ktor to Android use a consistent format.

## 6.1 Error Response Format

```json
{
  "error": {
    "code": "ML_SERVICE_UNAVAILABLE",
    "message": "Prediction service is currently unavailable"
  }
}
```

| Field | Type | Description |
| :-- | :-- | :-- |
| `code` | String | Error code |
| `message` | String | Error message safe for the client to display or process |

## 6.2 HTTP Status Codes

| HTTP Status | Error Code | Description |
| :-: | :-- | :-- |
| 400 | `INVALID_INPUT` | Invalid input |
| 404 | `FOOD_NOT_FOUND` | Food record not found |
| 413 | `IMAGE_TOO_LARGE` | Image exceeds the maximum size |
| 415 | `INVALID_IMAGE_TYPE` | Unsupported image format |
| 422 | `VALIDATION_ERROR` | Request does not satisfy schema validation |
| 500 | `INTERNAL_SERVER_ERROR` | Internal Ktor error |
| 502 | `ML_SERVICE_BAD_RESPONSE` | Python response is invalid |
| 503 | `ML_SERVICE_UNAVAILABLE` | Python ML Service is unavailable |
| 503 | `DATABASE_UNAVAILABLE` | Database is unavailable |
| 504 | `ML_SERVICE_TIMEOUT` | Python ML Service request timed out |

Python may use its own internal HTTP status codes and error format. Ktor is responsible for mapping those errors to the public format above.

---

# 7. Validation Rules

## 7.1 Image Validation

| Validation | Expected Result |
| :-- | :-- |
| Image field missing | 400 |
| Empty image | 400 |
| Unsupported format | 415 |
| Image larger than 5 MB | 413 |
| Valid JPG/JPEG/PNG | Continue prediction |

## 7.2 Food Validation

| Field | Validation |
| :-- | :-- |
| `name` | Required, 1–100 characters. With `freshness_score` present: one of `Apple`, `Banana`, `Beef`, `Carrot`, `Chicken`, `Cucumber`, `Mango`, `Orange`, `Potato`, `Tomato` (case-insensitive; stored in official spelling). Without `freshness_score`: free text |
| `storage_location` | Only `chiller`, `freezer`, or `pantry` |
| `storage_date` | Must use `YYYY-MM-DD` |
| `freshness_score` | Optional. When present, between `0.30` and `1` |
| `estimated_days_left` | Integer, minimum `0` |

For Create Food, all required fields must be present. The `freshness_score` value selects the input path: present means a fresh ingredient from AI (10 food classes only, rejected if below `0.30`), absent or `null` means packaged food or manual input (free name, 1–100 characters). For PATCH, only fields being updated are required, subject to the location/estimate pairing rule in Section 3.6.

## 7.3 ID Validation

1. ID must follow UUID format.
2. An invalid ID format returns `400 INVALID_INPUT`.
3. A valid ID that does not exist returns `404 FOOD_NOT_FOUND`.

---

# 8. Integration Testing Requirements

## 8.1 Prediction Integration

Expected flow:

```text
Android → Ktor → Python FastAPI → Ktor → Android
```

Acceptance criteria:

- Android can send an image to Ktor.
- Ktor can forward the image to Python.
- Python can return a prediction.
- Ktor can read and forward the response.
- Android receives a response matching the schema.
- Python errors are handled by Ktor.
- FastAPI returns three storage recommendations.
- Ktor validates all three recommendations.
- Android displays Freezer, Chiller, and Pantry.
- User can select exactly one storage location.
- Android sends the selected location and matching estimate.
- Ktor saves only the user's selected option to PostgreSQL.
- Saved data contains the corresponding `storage_location` and `estimated_days_left`.
- Food Catalog displays the selected storage location.

## 8.2 Food CRUD Integration

Expected flow:

```text
Android → Ktor → PostgreSQL → Ktor → Android
```

Acceptance criteria:

- Food records can be created.
- Data is actually persisted in PostgreSQL.
- GET retrieves saved records.
- GET by ID returns the correct record.
- PATCH updates the record.
- DELETE removes the record.
- Food Catalog displays data returned by the backend.

## 8.3 End-to-End Testing

Main scenario:

1. User opens the application.
2. User uploads a food image.
3. Application sends the image to Ktor.
4. Ktor forwards the image to Python.
5. Python returns a prediction.
6. Ktor forwards the prediction to the application.
7. User confirms the food data and selects one storage location.
8. Application sends the selected food data to Ktor.
9. Ktor saves the data to PostgreSQL.
10. Application retrieves the catalog through GET Foods.
11. The newly saved food appears in the catalog.

**Expected result:** The full process runs without crashing, and the displayed data matches the data stored in the database.

---

# 9. Postman Testing Requirements

The Postman Collection must cover the following test cases.

## 9.1 Prediction API

- Valid image upload.
- Missing image.
- Empty image.
- Unsupported image format.
- Image larger than 5 MB.
- Python service unavailable.
- Python service timeout.
- Invalid Python response.
- Prediction response missing one storage recommendation.
- Prediction response containing a duplicate storage location.
- Negative `estimated_days_left`.

## 9.2 Food API

- Create food successfully.
- Create food with a missing required field.
- Create food with an invalid storage location.
- Create food with an invalid freshness score.
- Create food with negative `estimated_days_left`.
- Get all foods.
- Get foods with filters.
- Get food by valid ID.
- Get food by invalid ID.
- Get food by nonexistent ID.
- Update food successfully.
- Update storage location without a new estimate.
- Update storage location with a new estimate.
- Update nonexistent food.
- Delete food successfully.
- Delete nonexistent food.

## 9.3 Integration API

- Prediction followed by food creation.
- Food creation followed by GET.
- Food creation followed by catalog retrieval.
- Food update followed by GET.
- Food deletion followed by GET.

## 9.4 Prediction and Storage Selection Checks

| Test case | Expected result |
| :-- | :-- |
| Prediction returns all three locations | `200 OK` |
| Prediction misses one location | Ktor rejects invalid ML response |
| Prediction contains duplicate location | Ktor rejects invalid ML response |
| Estimate is negative | Ktor rejects invalid ML response |
| Create Food with `freezer` | Success if request is valid |
| Create Food with `chiller` | Success if request is valid |
| Create Food with `pantry` | Success if request is valid |
| Create Food with invalid location (e.g. `room`) | `422 VALIDATION_ERROR` |
| Create Food with `freshness_score` `0.29` | `422 VALIDATION_ERROR` |
| Create Food with `freshness_score` `0.30` | `201 Created` |
| Create Food without `freshness_score` and with a free-text `name` (e.g. `Susu UHT`) | `201 Created`, `freshness_score` is `null` |
| Create Food without `freshness_score` and with `name` longer than 100 characters | `422 VALIDATION_ERROR` |
| Create Food with `freshness_score` `0.85` and `name` outside the 10 classes (e.g. `Susu UHT`) | `422 VALIDATION_ERROR` |
| Create Food with `freshness_score` and unsupported `name` (e.g. `Egg`) | `422 VALIDATION_ERROR` |
| Create Food with `freshness_score` and lowercase valid `name` (e.g. `tomato`) | `201 Created` (stored as `Tomato`) |
| Selected location and estimate are sent together | Saved record uses the submitted pair |
| PATCH changes location without estimate | `422 VALIDATION_ERROR` |
| PATCH changes location with estimate | Update succeeds if request is valid |
| PATCH changes `name` to unsupported class (e.g. `Egg`) on a record that has `freshness_score` | `422 VALIDATION_ERROR` |
| PATCH changes `name` on a record without `freshness_score` | `200 OK` (free text, 1–100 characters) |

## 9.5 Food Status Threshold Checks

Create a food with the given `estimated_days_left` and `storage_date` set to today (`Asia/Jakarta`), then read it with `GET /api/v1/foods/{id}`.

| `days_left` | Expected `status` | Badge color |
| :-: | :-- | :-- |
| 0 | `expired` | Red |
| 1 | `critical` | Red |
| 2 | `critical` | Red |
| 3 | `expiring_soon` | Yellow |
| 5 | `expiring_soon` | Yellow |
| 6 | `fresh` | Green |

Additional checks:

- `GET /api/v1/foods?status=expired` returns only already-expired items.
- `GET /api/v1/foods?status=critical` returns only items with 1–2 days left.
- `GET /api/v1/foods?status=expiring_soon` returns only yellow-tier items.
- `GET /api/v1/foods?status=fresh` returns only green-tier items.
- PATCH with a new `storage_location` and `estimated_days_left` updates `days_left` and `status` accordingly.
- Postman tests must not hard-code a `storage_date` or an expected `days_left`. Use the current date and validate `expiry_date` relative to `storage_date` + `estimated_days_left`.

## 9.6 Postman File Structure

Save the Postman Collection and QA documentation under:

```text
docs/
└── testing/
    ├── postman-collection.json
    ├── test-cases.md
    ├── test-report.md
    └── bug-report.md
```

---

# 10. Development Workflow

## 10.1 Git Workflow

Each developer works on their own feature branch.

Example:

```text
main
├── feature/ktor-food-api
├── feature/ktor-ml-integration
├── feature/python-prediction
├── feature/postgresql-schema
└── feature/android-api-integration
```

## 10.2 Pull Request Rules

1. Every feature must be submitted through a Pull Request.
2. Implementation must follow the API Contract.
3. The API Contract must be updated when an approved change is made.
4. Changes must go through code review.
5. Breaking changes must not be merged without approval.

---

# 11. Items Requiring Team Confirmation

The following items are identified so that implementation and QA use the same assumptions.

| No. | Item | Current contract treatment | Status |
| :-: | :-- | :-- | :-- |
| 1 | Health endpoint versioning | `GET /health` is retained as an exception to `/api/v1` | Confirmation needed: keep this exception |
| 2 | Timeout values | Connection timeout 5 seconds; request timeout 30 seconds | Sprint 3 backend scope; verified during integration testing |
| 3 | Food status threshold | `expired` when `days_left <= 0`; `critical` when 1–2; `expiring_soon` when 3–5; `fresh` when `> 5` | Confirmed by the Product Owner (Sprint Planning 3); implemented in the backend |
| 4 | PATCH storage estimate | A new `estimated_days_left` is required when `storage_location` changes | Confirmed for Sprint 3 (backend and Android) |
| 5 | Estimate provenance | Ktor validates type/range and receives location + estimate together | Open: the contract does not define a prediction ID or server-side proof that the estimate matches a prior prediction |
| 6 | Food image storage | Images are not stored in Ktor or PostgreSQL; only forwarded for prediction | Confirmed: Android persists thumbnails locally (`context.filesDir` / Room) mapped to `food_id` |
| 7 | Spoiled threshold and input paths | With `freshness_score` (fresh ingredient from AI): `name` restricted to the 10 official ML classes and rejected (`422`) if `freshness_score < 0.30`. Without `freshness_score` (packaged food or manual input): free `name`, 1–100 characters | Confirmed by the Product Owner (Sprint 2 code audit); implemented in the backend |
| 8 | Status for `days_left <= 0` | `expired` (separate value from `critical`) | Confirmed: implemented in the backend |
| 9 | Status values | `expired`, `critical`, `expiring_soon`, `fresh` | Confirmed: matches the backend status enum |

---

# 12. Revision History

| Version | Sprint | Summary |
| :-- | :-- | :-- |
| 1.0.0 | Sprint 1 | Initial draft with mock prediction |
| 1.1.0 | Sprint 2 | Spoiled threshold (`freshness_score < 0.30`), 10 supported food classes, `room` renamed to `pantry` |
| 1.2.0 | Sprint 3 | Four food status values from the Product Owner (`expired` `<= 0`, `critical` 1–2, `expiring_soon` 3–5, `fresh` `> 5`), two input paths (fresh ingredient with `freshness_score`, packaged food without it), mock wording replaced with the real ML service, Android fallback rules, status threshold test cases |