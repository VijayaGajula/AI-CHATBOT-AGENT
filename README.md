# Chatbot Project

A simple AI chatbot web app with a Flask backend and a frontend UI. The backend sends user messages to the Gemini API and stores conversation history in JSON files.

## Project Structure

- backend/ - Flask API server and conversation storage
- frontend/ - HTML, CSS, and JavaScript for the web UI
- data/ - JSON conversation data and uploaded files

## Features

- Chat interface in the browser
- Gemini API integration
- Conversation history persistence
- File upload support for context-aware prompts
- CORS-enabled Flask backend

## Requirements

- Python 3.9+
- pip
- A Gemini API key

## Setup

1. Open a terminal in the project root.
2. Create and activate a virtual environment (recommended):
   - Windows:
     ```bash
     python -m venv venv
     .\venv\Scripts\activate
     ```
3. Install backend dependencies:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```
4. Create a .env file in the backend folder with your Gemini credentials:
   ```env
   GEMINI_API_KEY=your_api_key_here
   GEMINI_MODEL=gemini-3.1-flash-lite
   ```

## Running the App

### Start the backend

From the backend folder:

```bash
python app.py
```

Or on Windows, you can use:

```bash
run_backend.bat
```

The backend will serve the frontend at:

```text
http://127.0.0.1:5000/
```

## API Endpoints

- GET /api/health - Check server health
- POST /api/chat - Send a chat message
- GET /api/conversations - Retrieve stored conversations
- POST /api/upload - Upload a file for chat context

## Notes

- Conversation data is stored in data/conversations.json.
- Uploaded files are stored in data/uploads/.
- If the Gemini API key is missing or invalid, the backend will return an error response.

## Troubleshooting

- If the app does not start, make sure Python dependencies are installed.
- If the API returns errors, verify that your GEMINI_API_KEY is valid.
- If you see import errors, ensure you are using the correct Python environment.
