# AI Resume Analyzer - Setup Guide

A professional AI-driven resume analysis tool built with Flask, MySQL (XAMPP), and OpenAI.

## Features
- **User Auth**: Secure login/register system.
- **AI Analysis**: Get a quality score, strengths, weaknesses, and suggestions via GPT-4o.
- **Job Matching**: Compare your resume against a specific Job Description.
- **Modern Dashboard**: Visualize your progress with Chart.js.
- **PDF Export**: Download your analysis reports.

## Prerequisites
- **XAMPP**: Installed and running (Apache & MySQL).
- **Python 3.10+**: Installed on your system.
- **OpenAI API Key**: Required for the analysis feature.

## Setup Instructions

1. **Database Setup**:
   - Open XAMPP Control Panel and start **Apache** and **MySQL**.
   - Go to `http://localhost/phpmyadmin`.
   - Create a new database named `resume_analyzer`.
   - Import the `schema.sql` file provided in the project root.

2. **Backend Setup**:
   - Navigate to the project directory: `h:\WAMPP\www\resume-analyzer`.
   - Create a virtual environment (optional but recommended):
     ```bash
     python -m venv venv
     venv\Scripts\activate
     ```
   - Install dependencies:
     ```bash
     pip install -r requirements.txt
     ```

3. **Configuration**:
   - Open the `.env` file.
   - Get a FREE API Key from [Google AI Studio](https://aistudio.google.com/app/apikey).
   - Replace `PLACEHOLDER` in `GEMINI_API_KEY` with your actual key.
   - Ensure the MySQL credentials match your XAMPP setup (default is `root` with no password).

4. **Run the Application**:
   - Start the Flask server:
     ```bash
     python app.py
     ```
   - Open your browser and go to `http://127.0.0.1:5000`.

## Project Structure
- `app.py`: Main Flask application routes.
- `models.py`: Database models and User logic.
- `utils.py`: Resume parsing (PDF/DOCX) and OpenAI integration.
- `templates/`: HTML templates (Bootstrap 5).
- `static/`: CSS, JS, and uploaded resumes.

## Security
- Password hashing using Werkzeug.
- Protected routes using Flask-Login.
- SQL Injection prevention via MySQLdb's parameterized queries.
- File upload validation (extensions and secure filenames).
