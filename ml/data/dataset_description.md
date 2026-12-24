# Image Dataset Description

Total ada 4 image dataset yang digunakan di project ini:

## AgriFreshNET Freshness and Shelf-Life Image Dataset - Mendeley
[Source](https://data.mendeley.com/datasets/42m5tb7yv9/1)

14.500 gambar RGB yang mencakup 24 kelas buah dan sayuran, dengan sampel dikategorikan ke dalam tahap Fresh, Semi-Fresh, dan Rotten. 

Gambar-gambar tersebut dikumpulkan dari lingkungan nyata, termasuk pasar lokal, supermarket, rumah tangga, kebun, dan fasilitas penyimpanan, menggunakan kamera ponsel pintar dalam berbagai kondisi pencahayaan, latar belakang, sudut pandang, dan orientasi objek.

Jumlah rata-rata 569 gambar per kelas, sehingga cocok untuk pembelajaran terawasi. Selain label kesegaran kategorikal, setiap sampel dilengkapi dengan anotasi perkiraan masa simpan pascapanen (misalnya, 1–4, 4–7, 8–12, dan 24–35 hari, tergantung pada jenis hasil panen).

Jenis Budah dan Sayur: Banana, Bittermelon, Cucumber, Orange, Papaya, Pineapple, Tomato, Eggplant

## Chicken Meat Freshness Computer Vision Dataset - Roboflow
[Source](https://universe.roboflow.com/test-ye7yq/chicken-meat-freshness-bcwr3/browse?queryText=&pageSize=100&startingIndex=0&browseQuery=true)

The dataset includes 3028 images.
Kesegaran are annotated in folder format.

The following pre-processing was applied to each image:
* Auto-orientation of pixel data (with EXIF-orientation stripping)
* Resize to 224x224 (Fit (black edges))

The following augmentation was applied to create 3 versions of each source image:
* 50% probability of horizontal flip
* 50% probability of vertical flip
* Equal probability of one of the following 90-degree rotations: none, clockwise, counter-clockwise, upside-down
* Random rotation of between -15 and +15 degrees
* Random brigthness adjustment of between -15 and +15 percent
* Random Gaussian blur of between 0 and 1.5 pixels



## Food Freshness Dataset - Kaggle
[Source](https://www.kaggle.com/datasets/ulnnproject/food-freshness-dataset/data)

70,000 high-quality images
128x128 resolution
normalized, and Enhanced through techniques such as grayscale conversion, edge detection, and brightness adjustment. 
Each subfolder contains between 300 to 13,700 images, depending on availability.
All images are in standard machine-readable formats: .jpg, .jpeg, or .png.

Label: Apple, Banana, Bell Pepper, Bitter Gourd, Capsicum, Carrot, Cucumber, Mango, Okra, Orange, Potato, Strawberry, and Tomato


## Meat Freshness Image Dataset - Kaggle
[Source](https://www.kaggle.com/datasets/vinayakshanawad/meat-freshness-image-dataset/data?select=Meat+Freshness.v1-new-dataset.multiclass)

It includes 2266 images.
Color-Marbling-Freshness are annotated in Multi-Class Classification format.

The following pre-processing was applied to each image:

Auto-orientation of pixel data (with EXIF-orientation stripping)
Resize to 416x416 (Stretch)
No image augmentation techniques were applied.

Classes
Fresh, Half-Fresh, Spoiled


# Tabular Dataset Description
Ada 2 dataset tabular yang digunakan di project ini:

## FoodKeeper App
[Source Web](https://www.foodsafety.gov/keep-food-safe/foodkeeper-app) | [Source CSV](https://github.com/midehl/model-sasehack)

The dataset includes various food items along with their respective storage instructions and expiry details for different storage locations, namely the pantry, refrigerator, and freezer, and tips on how/where to store it. There isn't much data, and it's missing a lot of values. 

## Perishable Goods Management
[Source](https://www.kaggle.com/datasets/likithagedipudi/perishable-goods-management)

100,000 synthetic records of perishable product transactions across grocery stores
Covers 10 product categories: Dairy, Meat, Seafood, Produce, Bakery, Deli, Frozen Meals, Beverages, Pharmaceuticals, and Ready-to-Eat items
Spans 2 years of transactional data (2023-2024)
Includes 50 stores across 5 US regions and 20 suppliers

## Catatan Parameter Metadata (`labels.json`)
> ⚠️ **Status Parameter Tahap 2 (Belum Fix / Provisional):**
> Nilai `default_spoilage_sensitivity` dan `room_temp_baseline_days` yang tercantum di dalam `ml/data/labels.json` saat ini merupakan **nilai asumsi awal (*baseline placeholder*)** untuk keperluan pengujian *pipeline* MVP 10 komoditas. Nilai ini belum final dan akan disesuaikan berdasarkan referensi literatur penyimpanan pangan serta hasil *tuning* model regresi Tahap 2 (`XGBoost`).