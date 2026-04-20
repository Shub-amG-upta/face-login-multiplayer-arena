[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/rd3t__9M)
# Introduction to Software Systems S26 
## Course Project: Identity-Verified Multiplayer Arena

The assignment is available [here](https://cs6201.github.io/s26/assets/Project.pdf).

[This](https://hackmd.io/@iss-spring-2026/S1WBWzzoWe) is where you can ask questions about it, for which you will receive answers [here](https://hackmd.io/@iss-spring-2026/ryZ_WGzibx).

Good luck, have fun!



# Identity-Verified Multiplayer Arena

A real-time multiplayer Tic-Tac-Toe web app with face-based login, live lobby updates, private game rooms, and Elo rankings.

## How it works
- `scraper.py` reads `batch_data.csv`, inserts player metadata into MySQL, downloads profile photos, and stores face encodings in MongoDB.
- `app.py` handles login, sessions, leaderboard APIs, and WebSocket-based lobby/game communication.
- Players log in using webcam capture, challenge online users, play in a private room, and get Elo updates after each match or disconnect.

## Tech Stack
Flask, Flask-Sock, MySQL, MongoDB, `face_recognition`, HTML, CSS, JavaScript

## Database Setup
Create MySQL database and table:


## AI links
### claude(free version)
##### [https://drive.google.com/file/d/1MQw24Zoe_7d0vvM201iFijdQS3W6royT/view?usp=sharing](https://drive.google.com/drive/folders/1NX7LECgXFdHdSHn184bfE2kQmVUY2gLj?usp=sharing)
### gemini 
##### https://gemini.google.com/share/79da34b4acd0


### TO RUN THE PROJECT
#### caching and web scraping 
###### uv run scraper.py
#### running the server 
###### uv run app.py

```sql
CREATE DATABASE arena;
USE arena;
CREATE TABLE users (
  uid VARCHAR(64) PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  elo_rating INT DEFAULT 1200,
  is_online BOOLEAN DEFAULT FALSE
);







