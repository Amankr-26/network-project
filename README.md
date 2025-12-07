# Web Network Status Dashboard

## Setup (Windows)
1. python -m venv venv
2. .\venv\Scripts\Activate
3. pip install -r requirements.txt
4. python app.py
5. Open http://127.0.0.1:5000/

## Setup (Linux/macOS)
1. python3 -m venv venv
2. source venv/bin/activate
3. pip install -r requirements.txt
4. python3 app.py

Edit hosts.json to change hosts. The scanner uses TCP connect and HTTP checks. ICMP (ping) not used to avoid root requirements.
