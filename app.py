import os
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash
from models import db, User
import MySQLdb
import json
from utils import parse_resume, analyze_resume_with_ai
from fpdf import FPDF
from io import BytesIO
from flask import send_file

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'default_secret')

# MySQL Config
app.config['MYSQL_HOST'] = os.getenv('MYSQL_HOST', 'localhost')
app.config['MYSQL_USER'] = os.getenv('MYSQL_USER', 'root')
app.config['MYSQL_PASSWORD'] = os.getenv('MYSQL_PASSWORD', '')
app.config['MYSQL_DB'] = os.getenv('MYSQL_DB', 'resume_analyzer')

db.init_app(app)

# Login Manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

def init_db():
    with app.app_context():
        conn = db.get_connection()
        cursor = conn.cursor()
        # Create jobs table if not exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                title VARCHAR(255) NOT NULL,
                description TEXT,
                qualifications TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        # Add job_id column to analyses if not exists
        try:
            cursor.execute("ALTER TABLE analyses ADD COLUMN job_id INT DEFAULT NULL AFTER user_id")
            cursor.execute("ALTER TABLE analyses ADD FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE SET NULL")
        except:
            pass # Column already exists
        conn.commit()
        conn.close()

init_db()

@login_manager.user_loader
def load_user(user_id):
    return User.get(user_id)

@app.context_processor
def inject_latest_analysis():
    if current_user.is_authenticated:
        try:
            conn = db.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT a.id, r.filename FROM analyses a JOIN resumes r ON a.resume_id = r.id WHERE a.user_id = %s ORDER BY a.created_at DESC LIMIT 8", (current_user.id,))
            recent = cursor.fetchall()
            conn.close()
            return {
                'latest_analysis_id': recent[0]['id'] if recent else None,
                'recent_analyses': recent
            }
        except:
            return {'latest_analysis_id': None, 'recent_analyses': []}
    return {'latest_analysis_id': None, 'recent_analyses': []}

# Configuration for file uploads
UPLOAD_FOLDER = os.path.join('static', 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'docx'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.find_by_username(username)
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if User.find_by_username(username):
            flash('Username already exists')
        else:
            if User.create(username, email, password):
                flash('Registration successful! Please login.')
                return redirect(url_for('login'))
            flash('Registration failed.')
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn = db.get_connection()
    cursor = conn.cursor()
    
    # Pre-parse all analyses for the UI
    cursor.execute("SELECT * FROM analyses WHERE user_id = %s ORDER BY created_at DESC", (current_user.id,))
    raw_analyses = cursor.fetchall()
    analyses = []
    for row in raw_analyses:
        a = dict(row) if isinstance(row, dict) else row
        try:
            a['skills_json'] = json.loads(a['skills_json']) if a['skills_json'] else []
        except:
            a['skills_json'] = []
        analyses.append(a)
    
    latest_analysis = analyses[0] if analyses else None
    if latest_analysis:
        try:
            latest_analysis['strengths'] = json.loads(latest_analysis['strengths'])
            latest_analysis['weaknesses'] = json.loads(latest_analysis['weaknesses'])
        except:
            latest_analysis['strengths'] = []
            latest_analysis['weaknesses'] = []

    cursor.execute("SELECT id, title FROM jobs WHERE user_id = %s", (current_user.id,))
    jobs_list = cursor.fetchall()
    conn.close()
    return render_template('dashboard.html', analyses=analyses, jobs=jobs_list, latest_analysis=latest_analysis)

@app.route('/jobs', methods=['GET', 'POST'])
@login_required
def jobs():
    conn = db.get_connection()
    cursor = conn.cursor()
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        qualifications = request.form.get('qualifications')
        cursor.execute(
            "INSERT INTO jobs (user_id, title, description, qualifications) VALUES (%s, %s, %s, %s)",
            (current_user.id, title, description, qualifications)
        )
        conn.commit()
        flash('Job Profile created successfully!')
    
    cursor.execute("SELECT * FROM jobs WHERE user_id = %s ORDER BY created_at DESC", (current_user.id,))
    jobs_list = cursor.fetchall()
    conn.close()
    return render_template('jobs.html', jobs=jobs_list)

@app.route('/upload', methods=['POST'])
@login_required
def upload_resume():
    if 'resume' not in request.files:
        flash('No file part')
        return redirect(request.url)
    file = request.files['resume']
    job_id = request.form.get('job_id')
    
    # Fetch job description if selected
    job_description = ""
    if job_id and job_id != '0':
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT description FROM jobs WHERE id = %s", (job_id,))
        job_data = cursor.fetchone()
        if job_data:
            job_description = job_data['description']
    else:
        job_description = request.form.get('job_description', '')

    if file.filename == '':
        flash('No selected file')
        return redirect(request.url)
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        new_filename = f"user_{current_user.id}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], new_filename)
        file.save(filepath)
        
        # Save resume to DB
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO resumes (user_id, filename, filepath) VALUES (%s, %s, %s)",
            (current_user.id, filename, filepath)
        )
        resume_id = cursor.lastrowid
        conn.commit()
        
        # Perform Analysis
        resume_text = parse_resume(filepath)
        analysis_result = analyze_resume_with_ai(resume_text, job_description)
        
        if analysis_result:
            cursor.execute(
                """INSERT INTO analyses 
                (resume_id, user_id, job_id, score, strengths, weaknesses, suggestions, missing_skills, job_match_score, job_description, skills_json) 
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    resume_id, 
                    current_user.id,
                    job_id if job_id != '0' else None,
                    analysis_result.get('score', 0),
                    json.dumps(analysis_result.get('strengths', [])),
                    json.dumps(analysis_result.get('weaknesses', [])),
                    json.dumps(analysis_result.get('suggestions', [])),
                    json.dumps(analysis_result.get('missing_skills', [])),
                    analysis_result.get('job_match_score', 0),
                    job_description,
                    json.dumps(analysis_result.get('extracted_info', {}).get('skills', []))
                )
            )
            analysis_id = cursor.lastrowid
            conn.commit()
            conn.close()
            
            # Check for next_tool redirect
            next_tool = request.form.get('next_tool')
            if next_tool in ['interview_prep', 'cover_letter']:
                return redirect(url_for(next_tool, analysis_id=analysis_id))
            
            return redirect(url_for('view_report', analysis_id=analysis_id))
        else:
            conn.close()
            flash('Analysis failed. Try again later!')
            return redirect(url_for('dashboard'))

    flash('Allowed file types are PDF and DOCX')
    return redirect(url_for('dashboard'))

@app.route('/interview-prep/<int:analysis_id>')
@login_required
def interview_prep(analysis_id):
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT a.*, r.filepath FROM analyses a JOIN resumes r ON a.resume_id = r.id WHERE a.id = %s AND a.user_id = %s", (analysis_id, current_user.id))
    analysis = cursor.fetchone()
    if not analysis:
        conn.close()
        return "Analysis not found", 404
        
    job_desc = analysis.get('job_description', '')
    if analysis['job_id']:
        cursor.execute("SELECT description FROM jobs WHERE id = %s", (analysis['job_id'],))
        job = cursor.fetchone()
        if job: job_desc = job['description']

    from utils import generate_interview_questions, parse_resume
    resume_text = parse_resume(analysis['filepath'])
    questions = generate_interview_questions(resume_text, job_desc)
    conn.close()
    return render_template('interview_prep.html', questions=questions, analysis_id=analysis_id)

@app.route('/cover-letter/<int:analysis_id>')
@login_required
def cover_letter(analysis_id):
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM analyses WHERE id = %s AND user_id = %s", (analysis_id, current_user.id))
    analysis = cursor.fetchone()
    conn.close()
    if not analysis: return "Analysis not found", 404
    return render_template('cover_letter.html', analysis_id=analysis_id)

@app.route('/api/generate-cover-letter', methods=['POST'])
@login_required
def api_generate_cover_letter():
    data = request.json
    analysis_id = data.get('analysis_id')
    extra_info = data.get('extra_info') # The bot's answers
    
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT a.*, r.filepath FROM analyses a JOIN resumes r ON a.resume_id = r.id WHERE a.id = %s AND a.user_id = %s", (analysis_id, current_user.id))
    analysis = cursor.fetchone()
    if not analysis:
        conn.close()
        return jsonify({"error": "Analysis not found"}), 404
        
    job_desc = analysis.get('job_description', '')
    if analysis['job_id']:
        cursor.execute("SELECT description FROM jobs WHERE id = %s", (analysis['job_id'],))
        job = cursor.fetchone()
        if job: job_desc = job['description']
    
    from utils import generate_cover_letter, parse_resume
    resume_text = parse_resume(analysis['filepath'])
    letter = generate_cover_letter(resume_text, job_desc, extra_info)
    conn.close()
    return jsonify({"letter": letter})

@app.route('/api/chat-assistant', methods=['POST'])
@login_required
def api_chat_assistant():
    data = request.json
    query = data.get('query')
    if not query: return jsonify({"error": "No query provided"}), 400
    
    from utils import get_assistant_response
    response = get_assistant_response(query)
    return jsonify({"response": response})

@app.route('/bulk-analyze', methods=['GET', 'POST'])
@login_required
def bulk_analyze():
    if request.method == 'GET':
        return render_template('bulk_ranker.html')
        
    files = request.files.getlist('resumes')
    job_description = request.form.get('job_description', '')
    if not files or not job_description:
        flash("Data missing.")
        return redirect(url_for('dashboard'))
        
    resumes_list = []
    from utils import parse_resume, rank_resumes_bulk
    for file in files:
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            text = parse_resume(filepath)
            resumes_list.append((file.filename, text))
            
    rankings = rank_resumes_bulk(resumes_list, job_description)
    for r in rankings:
        r['filename'] = resumes_list[r['id']][0] if r['id'] < len(resumes_list) else "Unknown"
        
    return render_template('bulk_results.html', rankings=rankings)

@app.route('/report/<int:analysis_id>')
@login_required
def view_report(analysis_id):
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM analyses WHERE id = %s AND user_id = %s", (analysis_id, current_user.id))
    analysis = cursor.fetchone()
    conn.close()
    
    if not analysis:
        flash('Report not found')
        return redirect(url_for('dashboard'))
        
    # Parse JSON strings back to lists for the template
    analysis['strengths'] = json.loads(analysis['strengths'])
    analysis['weaknesses'] = json.loads(analysis['weaknesses'])
    analysis['suggestions'] = json.loads(analysis['suggestions'])
    analysis['missing_skills'] = json.loads(analysis['missing_skills'])
    analysis['skills_json'] = json.loads(analysis['skills_json'])
    
    return render_template('report.html', analysis=analysis)

@app.route('/export/<int:analysis_id>')
@login_required
def export_pdf(analysis_id):
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM analyses WHERE id = %s AND user_id = %s", (analysis_id, current_user.id))
    analysis = cursor.fetchone()
    conn.close()
    
    if not analysis:
        return "Report not found", 404
        
    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(20, 20, 20)
    
    # helper for safe text
    def safe_text(t):
        return str(t).encode('latin-1', 'replace').decode('latin-1')

    # Header Section
    pdf.set_fill_color(15, 23, 42) # Dark Navy
    pdf.rect(0, 0, 210, 40, 'F')
    
    pdf.set_y(15)
    pdf.set_font("Helvetica", 'B', 24)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 10, "CV INTEL AI REPORT", 0, 1, 'C')
    pdf.set_font("Helvetica", '', 10)
    pdf.cell(0, 10, "PRECISION RESUME ANALYSIS & MATCHING", 0, 1, 'C')
    
    pdf.set_y(50)
    
    # Summary Table Box
    pdf.set_fill_color(248, 250, 252) # Light Gray
    pdf.rect(20, 50, 170, 25, 'F')
    
    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", 'B', 12)
    pdf.set_xy(25, 55)
    pdf.cell(85, 8, "OVERALL ATS SCORE")
    pdf.cell(0, 8, "JOB MATCH PERCENTAGE", 0, 1)
    
    pdf.set_font("Helvetica", 'B', 16)
    pdf.set_text_color(79, 70, 229) # Purple
    pdf.set_x(25)
    pdf.cell(85, 10, f"{analysis['score']}%")
    pdf.cell(0, 10, f"{analysis['job_match_score']}%", 0, 1)
    
    pdf.ln(15)
    
    # Details Section
    sections = [
        ("NOTABLE STRENGTHS", analysis['strengths'], (34, 197, 94), "P"),   # Green
        ("AREAS FOR IMPROVEMENT", analysis['weaknesses'], (239, 68, 68), "D"), # Red
        ("RECOMMENDATIONS", analysis['suggestions'], (59, 130, 246), "I") # Blue
    ]
    
    for title, data_json, color, icon in sections:
        # Title with Accent Bar
        pdf.set_fill_color(*color)
        current_y = pdf.get_y()
        pdf.rect(20, current_y, 3, 8, 'F')
        
        pdf.set_x(25)
        pdf.set_font("Helvetica", 'B', 13)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 8, title, 0, 1)
        pdf.ln(2)
        
        # Items
        pdf.set_font("Helvetica", '', 11)
        pdf.set_text_color(51, 65, 85)
        items = json.loads(data_json)
        for item in items:
            pdf.set_x(25)
            pdf.multi_cell(165, 7, safe_text(f"> {item}"))
            pdf.ln(1)
        pdf.ln(6)
        
    # Footer
    pdf.set_y(-25)
    pdf.set_font("Helvetica", 'I', 8)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(0, 10, "Generated by CV Intel AI - Advanced Resume Intelligence System", 0, 0, 'C')
    pdf.set_x(20)
    pdf.line(20, pdf.get_y(), 190, pdf.get_y())
        
    pdf_output = pdf.output()
    return send_file(
        BytesIO(pdf_output),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"CV_Intel_Report_{analysis_id}.pdf"
    )

@app.route('/rewrite/<int:analysis_id>')
@login_required
def rewrite_resume(analysis_id):
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT a.*, r.filepath FROM analyses a JOIN resumes r ON a.resume_id = r.id WHERE a.id = %s AND a.user_id = %s", (analysis_id, current_user.id))
    analysis = cursor.fetchone()
    
    if not analysis:
        return "Report not found", 404
        
    resume_text = parse_resume(analysis['filepath'])
    
    from utils import rewrite_resume_with_ai
    rewrite_result = rewrite_resume_with_ai(resume_text, analysis['job_description'])
    
    conn.close()
    return render_template('rewrite.html', rewrite=rewrite_result, analysis_id=analysis_id)

if __name__ == '__main__':
    app.run(debug=True)
