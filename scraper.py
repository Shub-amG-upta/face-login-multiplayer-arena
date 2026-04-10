import csv
import base64
import os
import requests
import pymysql
import pymongo
from dotenv import load_dotenv

load_dotenv()

sql_db = pymysql.connect(
    host=os.getenv("localhost"),
    user=os.getenv("root"),
    password=os.getenv("CHANGE_ME"),
    database=os.getenv("arena")
)
sql_cur = sql_db.cursor()

m_client = pymongo.MongoClient(os.getenv("mongodb://localhost:27017"))
pfp_bucket = m_client["arena"]["profile_images"]


try:
    sql_cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            uid VARCHAR(255) PRIMARY KEY,
            name VARCHAR(255),
            elo_rating INT DEFAULT 1200,
            is_online BOOLEAN DEFAULT FALSE
        );
    """)
    sql_db.commit()
    print("MySQL schema initialized. ")
except Exception as init_err:
    print(f"Schema error: {init_err}")




print("established connection successfully, starting scrapping\n")

with open("batch_data.csv", "r", newline="") as f:
    data_reader = csv.DictReader(f)

    for record in data_reader:
        sid = record["uid"]
        sname = record["name"]
        

        target_url = record["website_url"].rstrip("/") + "/images/pfp.jpg"

        try:
            req = requests.get(target_url, timeout=14)
            if req.status_code != 200:
                print(f"Skipping {sid}: Image not found (404) [cite: 51]")
                continue

            encoded_img = base64.b64encode(req.content).decode("utf-8")
            
        except Exception as error:
            print(f"Connection issue with {sid}: {error}")
            continue

        try:
 
            sql_cur.execute(
                "INSERT IGNORE INTO users (uid, name) VALUES (%s, %s)",
                (sid, sname)
            )
            sql_db.commit()
        except Exception as sqlerror:
            print(f"MySQL fail for {sid}: {sqlerror}")
            continue


        try:

            pfp_bucket.update_one(
                {"uid": sid},
                {"$set": {"uid": sid, "image": encoded_img}},
                upsert=True
            )
            print(f"Successfully processed: {sname} ({sid})")
        except Exception as mongoerror:
            print(f"Mongo storage error for {sid}: {mongoerror}")
            continue


sql_cur.close()
sql_db.close()
m_client.close()

print("\ncompleted scrapping")
