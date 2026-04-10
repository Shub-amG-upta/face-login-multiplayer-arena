import csv
import requests
import pymysql
import pymongo
import numpy as np
import urllib3
from utils.facial_recognition_module import get_face_encoding

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def get_mysql():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="CHANGE_ME",
        database="arena",
        cursorclass=pymysql.cursors.DictCursor
    )

def get_mongo():
    m_client = pymongo.MongoClient("mongodb://localhost:27017")
    return m_client["arena"]["profile_images"]

def scrape_and_encode():
    print("Starting scraper and pre-computing encodings...")
    
    try:
        sql_db = get_mysql()
        sql_cur = sql_db.cursor()
        pfp_bucket = get_mongo()
    except Exception as e:
        print(f"Database connection failed: {e}")
        return

    try:
        with open('batch_data.csv', mode='r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            
            for record in reader:
                uid = record['uid']
                name = record.get('name', f"Student {uid}") 
                
                try:
                    sql_cur.execute(
                        "INSERT IGNORE INTO users (uid, name, is_online) VALUES (%s, %s, FALSE)",
                        (uid, name)
                    )
                    sql_db.commit()
                except Exception as e:
                    print(f"MySQL error for {uid}: {e}")
                target_url = "https://" + record["website_url"].rstrip("/") + "/images/pfp.jpg"
                
                try:

                    req = requests.get(target_url, timeout=14, verify=False)
                    
                    if req.status_code == 200:
                        image_bytes = req.content
                        encoding = get_face_encoding(image_bytes)
                        
                        if encoding is not None:
                            encoding_list = encoding.tolist()
                            
                            pfp_bucket.update_one(
                                {"uid": uid}, 
                                {"$set": {"encoding": encoding_list}}, 
                                upsert=True
                            )
                            print(f"Successfully encoded and saved: {uid}")
                        else:
                            print(f"Skipping {uid}: No face detected in image")
                    else:
                        print(f"Connection issue with {uid}: HTTP {req.status_code}")
                        
                except Exception as e:
                    print(f"Connection issue with {uid}: {e}")
                    
    except FileNotFoundError:
        print("Error: batch_data.csv not found in the project folder.")
    finally:
        sql_db.close()
        print("completed scrapping")

if __name__ == "__main__":
    scrape_and_encode()
