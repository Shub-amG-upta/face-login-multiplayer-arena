import csv
import base64
import os
import requests
import pymysql
import pymongo
from dotenv import load_dotenv

load_dotenv()

mysql_conn = pymysql.connect(
    host=os.getenv("MYSQL_HOST"),
    user=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    database=os.getenv("MYSQL_DB")
)
cursor = mysql_conn.cursor()

mongo_client = pymongo.MongoClient(os.getenv("MONGO_URI"))
images_col = mongo_client["arena"]["profile_images"]

print("established connection successfully,starting scrapping\n")

with open("batch_data.csv", newline="") as f:
    reader = csv.DictReader(f)

    for row in reader:
        uid  = row["uid"]
        name = row["name"]
        url  = row["website_url"].rstrip("/") + "/images/pfp.jpg"

        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code != 200:
                print(f"[SKIP]  {uid} — HTTP {resp.status_code}")
                continue
            image_b64 = base64.b64encode(resp.content).decode("utf-8")
        except requests.exceptions.RequestException as e:
            print(f"[ERROR] {uid} — {e}")
            continue

        try:
            cursor.execute(
                "INSERT IGNORE INTO users (uid, name) VALUES (%s, %s)",
                (uid, name)
            )
            mysql_conn.commit()
        except Exception as e:
            print(f"[MYSQL ERROR] {uid} — {e}")
            continue

        try:
            images_col.update_one(
                {"uid": uid},
                {"$set": {"uid": uid, "image": image_b64}},
                upsert=True
            )
            print(f"[OK]    {uid} — {name}")
        except Exception as e:
            print(f"[MONGO ERROR] {uid} — {e}")

cursor.close()
mysql_conn.close()
mongo_client.close()
print("\nScrape complete!")