@echo off
rem Install dependencies
pip install -r requirements.txt

rem Start backend server in background
start "" /B python app.py
