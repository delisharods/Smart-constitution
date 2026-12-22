# Smart Constitution

A educational platform to learn the Constitution of India (React, FastAPI, MongoDB, Groq).

## Prerequisites
Node.js with npm, Python 3, MongoDB (local, Docker or Atlas), a Groq API key.

## Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```
Create `backend/.env` (never commit it):
```
MONGODB_URL=mongodb://localhost:27017
MONGODB_DB=game_of_law
JWT_SECRET=<a long random string>
GROQ_API_KEY=<your key>
ADMIN_EMAIL=<admin email>
ADMIN_PASSWORD=<strong password>
```
Run: `uvicorn app.main:app --reload`

## Frontend
From the project root:
```bash
npm install
npm start
```
Open http://localhost:3000 (admin: http://localhost:3000/admin/login).

## Tests
```bash
cd backend
pip install -r requirements-dev.txt "httpx<0.28"
pytest
```
