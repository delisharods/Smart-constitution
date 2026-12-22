Smart Constitution – Constitutional Learning Platform

Game of Law is a web-based learning platform designed to help users understand the Indian Constitution and related civic/legal topics through interactive learning activities and PDF learning tools.

## Features

- **Learning Modules:** Explore constitutional and civic topics through organized learning content.
- **Quizzes:** Test understanding with topic-based quizzes and questions.
- **Adaptive / Enhanced Quiz Components:** Interactive quiz experiences to support learning and practice.
- **PDF Learning Library:** Access learning material from uploaded PDF documents, including topics such as Fundamental Rights, Directive Principles, and the Constitution of India.
- **AI PDF Learning:** Use PDF content to support learning activities such as summaries, mind maps, flashcards, and quiz generation.
- **RAG Chatbot:** Ask questions about the PDF knowledge base and retrieve relevant passages to help generate document-grounded answers.
- **User Login:** User authentication and learning access.
- **Admin Dashboard:** Manage learning content, PDFs, questions, modules, announcements, and users.

## Technology Stack

### Frontend
- React
- React Router
- Tailwind CSS
- Axios
- React PDF / PDF.js
- React Flow and jsMind for mind-map visualizations
- Framer Motion
- Lucide React icons

### Backend
- Python
- FastAPI
- Uvicorn
- MongoDB (Motor / PyMongo)
- Groq API for AI features
- PyMuPDF for PDF text extraction
- JWT-based authentication

## Project Structure

```text
gamified_law/
├── public/
│   └── pdf/                 # Sample learning PDFs
├── src/
│   ├── components/          # React UI components and pages
│   ├── contexts/            # React context / user state
│   ├── data/                 # Learning and quiz data
│   ├── App.jsx
│   └── index.js
├── backend/
│   ├── app/                  # FastAPI application modules
│   ├── requirements.txt      # Python dependencies
│   └── seed_questions.json   # Seed question data
├── package.json
├── package-lock.json
└── README.md
```

## Requirements

Install the following before running the project:

- Node.js and npm
- Python 3.10 or a compatible Python version
- MongoDB (local installation or a MongoDB connection string)
- A Groq API key if using the AI-powered features

## Setup and Run

### 1. Download or clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd gamified_law
```

If you downloaded the source as a ZIP, extract it and open the `gamified_law` folder in VS Code.

### 2. Run the frontend

From the project root folder:

```bash
npm install
npm start
```

The React frontend should open at:

```text
http://localhost:3000
```

### 3. Configure the backend

Open a terminal and move into the backend folder:

```bash
cd backend
```

Create a `.env` file in the `backend` folder. Add your own configuration values:

```env
MONGODB_URL=mongodb://localhost:27017
MONGODB_DB=game_of_law
GROQ_API_KEY=your_groq_api_key
JWT_SECRET=replace_with_a_long_random_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

Do not commit or upload your real `.env` file or API keys to GitHub.

### 4. Install backend dependencies

Make and activate a Python virtual environment (recommended):

**Windows:**

```bash
python -m venv venv
venv\Scripts\activate
```

Then install dependencies:

```bash
pip install -r requirements.txt
```

### 5. Start the backend

Run this command from the `backend` folder:

```bash
uvicorn app.main:app --reload
```

The FastAPI backend normally runs at:

```text
http://localhost:8000
```

Interactive API documentation is normally available at:

```text
http://localhost:8000/docs
```

Make sure MongoDB is running and the backend `.env` values are configured. Some AI features require a valid Groq API key.

## Environment Variables

| Variable | Purpose |
|---|---|
| `MONGODB_URL` | MongoDB connection URL |
| `MONGODB_DB` | Database name |
| `GROQ_API_KEY` | API key for Groq-powered AI features |
| `JWT_SECRET` | Secret used for authentication token signing |
| `JWT_ALGORITHM` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiry duration |

## Notes

- The frontend and backend run as separate services during local development.
- PDF documents included in `public/pdf/` are sample learning resources.
- Do not upload passwords, API keys, private database URLs, or other secrets.
- Setup may require configuring the frontend's backend API URL if it is set to a different local or deployed address in the source code.

## Academic Project

**Project:** Game of Law – AI-Powered Constitutional Learning Platform  
**Project Type:** Full Stack Development (FSD) Mini Project

## Repository

Add your GitHub repository URL here after uploading the project:

`<YOUR_GITHUB_REPOSITORY_URL>`
