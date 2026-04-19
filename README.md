# DocMind — RAG Pipeline

AI-powered document assistant with a streaming RAG (Retrieval-Augmented Generation) pipeline. Upload documents, ask questions, and get answers grounded in your own files.

Built with **FastAPI** (backend), **ChromaDB** (local vector store), **OpenAI** (primary LLM + embeddings) with **Google Gemini** as fallback, and a lightweight static **HTML/CSS/JS** frontend served by the same app.

---

## Features

- Upload and parse **PDF, DOCX, DOC, XLSX, XLS, PPTX, PPT, CSV, TXT**
- Automatic chunking + embedding into a local ChromaDB store
- Retrieval-augmented chat with streaming responses
- OpenAI primary, Gemini fallback when OpenAI is unavailable
- Single-origin deployment — frontend is served by FastAPI on the same port

---

## Project structure

```
RAG/
├── backend/
│   ├── main.py              # FastAPI entrypoint
│   ├── config.py            # Env-driven settings
│   ├── store.py             # Document registry
│   ├── requirements.txt
│   ├── .env                 # Secrets + config (not committed)
│   ├── routes/              # upload, chat, documents
│   ├── services/            # embeddings, LLM, RAG, parsing, splitting, vector store
│   ├── uploads/             # Uploaded files (runtime)
│   ├── chroma_db/           # Local vector DB (runtime)
│   └── data/                # Persisted registry (runtime)
├── frontend/
│   ├── index.html
│   ├── css/professional-ui.css
│   └── js/                  # api.js, app.js, chat.js, state.js, upload.js
└── .gitignore
```

---

## Prerequisites

- **Python 3.10+**
- An **OpenAI API key** (primary) and/or **Google Gemini API key** (fallback)
- Windows, macOS, or Linux — no Docker required (ChromaDB runs embedded)

---

## Setup

### 1. Clone / open the project

```bash
cd "RAG"
```

### 2. Create and activate a virtual environment

**Windows (PowerShell / cmd):**
```bash
python -m venv venv
venv\Scripts\activate
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install backend dependencies

```bash
pip install -r backend/requirements.txt
```

### 4. Configure environment variables

Create `backend/.env` (or edit the existing one) with:

```env
# Server
PORT=8000
ENV=development

# AI providers — at least one key is required
OPENAI_API_KEY=sk-your-openai-key-here
GEMINI_API_KEY=AIza-your-gemini-key-here

# Vector DB
CHROMA_DB_PATH=./chroma_db

# RAG tuning
CHUNK_SIZE=1000
CHUNK_OVERLAP=200
TOP_K=5
```

- Get an OpenAI key: https://platform.openai.com/api-keys
- Get a Gemini key: https://aistudio.google.com/app/apikey

---

## Run the application

From the `backend/` directory (with the venv activated):

```bash
cd backend
python main.py
```

Or run via uvicorn directly:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Default URLs

| Resource        | URL                                  |
| --------------- | ------------------------------------ |
| Web UI          | http://localhost:8000/               |
| API docs (dev)  | http://localhost:8000/api/docs       |
| Upload endpoint | `POST /api/upload`                   |
| Chat endpoint   | `POST /api/chat`                     |
| Documents       | `GET  /api/documents`                |

The default **port is `8000`** (configurable via `PORT` in `.env`). The frontend is served by the same FastAPI process, so you only need one terminal.

---

## Usage

1. Open http://localhost:8000/ in your browser.
2. Upload one or more supported documents.
3. Wait for ingestion to complete (chunking + embedding).
4. Ask questions in the chat — responses stream back with citations from your documents.

---

## Configuration reference

| Variable           | Default         | Purpose                                        |
| ------------------ | --------------- | ---------------------------------------------- |
| `PORT`             | `8000`          | HTTP port                                      |
| `ENV`              | `development`   | `development` enables CORS `*` and `/api/docs` |
| `OPENAI_API_KEY`   | —               | Primary LLM + embeddings                       |
| `GEMINI_API_KEY`   | —               | Fallback LLM + embeddings                      |
| `CHROMA_DB_PATH`   | `./chroma_db`   | Local vector DB path                           |
| `CHUNK_SIZE`       | `1000`          | Chars per chunk                                |
| `CHUNK_OVERLAP`    | `200`           | Overlap between chunks                         |
| `TOP_K`            | `5`             | Chunks retrieved per query                     |

Upload limit: **50 MB per file**. Allowed extensions: `.pdf .txt .docx .doc .xlsx .xls .pptx .ppt .csv`.

---

## Troubleshooting

- **`OpenAI key: ✗ not set`** on startup → check `.env` formatting and that the key starts with `sk-`.
- **Port already in use** → change `PORT` in `.env` or stop the other process.
- **Resetting the index** → stop the server and delete `backend/chroma_db/`, `backend/uploads/`, and `backend/data/`. They will be recreated on next start.
- **Module import errors** → ensure the venv is activated and you ran `pip install -r backend/requirements.txt`.
