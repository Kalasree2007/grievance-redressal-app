from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, jsonify)
import mysql.connector
import hashlib, os, json, re
from werkzeug.utils import secure_filename
from datetime import datetime
from groq import Groq  # pip install groq
from dotenv import load_dotenv
load_dotenv()
# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = 'grievancedesk_secret_2025'

UPLOAD_FOLDER   = os.path.join('static', 'uploads')
ALLOWED_EXTS    = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024   # 16 MB

DB_CONFIG = {
    'host': os.getenv("MYSQLHOST"),
    'user': os.getenv("MYSQLUSER"),
    'password': os.getenv("MYSQLPASSWORD"),
    'database': os.getenv("MYSQLDATABASE"),
    'port': int(os.getenv("MYSQLPORT"))
}
# ── Groq AI client ────────────────────────────

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
client = Groq(api_key=GROQ_API_KEY) 

# ──────────────────────────────────────────────
# AI DEPARTMENT MAP
# ──────────────────────────────────────────────
DEPARTMENT_MAP = {
    "Municipal Corporation":   ["water", "drainage", "sewage", "pipe", "road", "pothole",
                                 "garbage", "waste", "street light", "streetlight", "footpath",
                                 "pavement", "construction", "building", "municipality",
                                 "drain", "flood", "waterlogging", "tap", "supply"],
    "Electricity Board":       ["electricity", "power cut", "blackout", "transformer",
                                 "electric wire", "voltage", "meter", "outage", "current",
                                 "light", "bulb", "wire", "shock", "short circuit", "tripping"],
    "Health Department":       ["hospital", "clinic", "medicine", "doctor", "sanitation",
                                 "hygiene", "disease", "mosquito", "dengue", "fever",
                                 "pollution", "contamination", "food safety", "dead animal",
                                 "stagnant water", "smell", "stench", "rats", "cockroach"],
    "Police / Public Safety":  ["crime", "theft", "robbery", "assault", "harassment",
                                 "eve teasing", "drugs", "violence", "unsafe", "accident",
                                 "traffic", "illegal", "fight", "murder", "kidnap", "threat",
                                 "stalking", "suspicious", "trespassing", "vandalism"],
    "Education Department":    ["school", "college", "teacher", "education", "student",
                                 "fees", "books", "library", "hostel", "uniform", "exam",
                                 "scholarship", "midday meal", "dropout"],
    "Transport Department":    ["bus", "auto", "cab", "transport", "railway", "metro",
                                 "signal", "parking", "vehicle", "traffic jam", "overloading",
                                 "rash driving", "no parking", "speed breaker"],
    "Environment Department":  ["tree", "deforestation", "pollution", "noise", "smoke",
                                 "dust", "air quality", "forest", "mining", "burning",
                                 "chemical", "toxic", "effluent", "industrial waste"],
    "Revenue / Land":          ["land", "property", "encroachment", "survey", "patta",
                                 "chitta", "document", "registration", "boundary", "dispute",
                                 "illegal construction", "unauthorized"],
    "Social Welfare":          ["pension", "ration", "bpl", "poverty", "child labour",
                                 "women", "domestic violence", "orphan", "elderly", "disabled",
                                 "beggar", "homeless", "shelter", "welfare", "scheme"],
    "General Administration":  []
}

VALID_CATEGORIES = [
    "Infrastructure", "Health", "Environment", "Safety",
    "Education", "Electricity", "Transport", "Land", "Social", "General"
]

DANGER_WORDS = [
    'wire', 'current', 'electric', 'short circuit', 'fire', 'smoke',
    'blood', 'accident', 'collapsed', 'explosion', 'blast', 'flood',
    'drowning', 'burning', 'injured', 'dead', 'death', 'emergency',
    'unconscious', 'hospital', 'ambulance', 'gas leak', 'chemical'
]


# ──────────────────────────────────────────────
# DB HELPERS
# ──────────────────────────────────────────────
def get_db():
    return mysql.connector.connect(**DB_CONFIG)

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTS

def init_db():
    conn = get_db(); c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id            INT AUTO_INCREMENT PRIMARY KEY,
        username      VARCHAR(100) UNIQUE NOT NULL,
        password      VARCHAR(256) NOT NULL,
        role          VARCHAR(20)  NOT NULL,
        full_name     VARCHAR(200),
        email         VARCHAR(200),
        phone         VARCHAR(30),
        club_name     VARCHAR(200),
        club_desc     TEXT,
        created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS complaints (
        id              INT AUTO_INCREMENT PRIMARY KEY,
        title           VARCHAR(200) NOT NULL,
        description     TEXT NOT NULL,
        status          VARCHAR(50)  NOT NULL DEFAULT 'Pending',
        user_id         INT NOT NULL,
        category        VARCHAR(100) DEFAULT 'General',
        department      VARCHAR(150) DEFAULT 'General Administration',
        urgency_user    VARCHAR(20)  DEFAULT 'not_urgent',
        urgency_ai      VARCHAR(20)  DEFAULT 'not_urgent',
        urgency_final   VARCHAR(20)  DEFAULT 'not_urgent',
        ai_summary      TEXT,
        location_text   VARCHAR(500),
        latitude        FLOAT,
        longitude       FLOAT,
        image_path      VARCHAR(500),
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS responses (
        id           INT AUTO_INCREMENT PRIMARY KEY,
        complaint_id INT NOT NULL,
        responder_id INT NOT NULL,
        message      TEXT NOT NULL,
        created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (complaint_id) REFERENCES complaints(id),
        FOREIGN KEY (responder_id) REFERENCES users(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS volunteers (
        id           INT AUTO_INCREMENT PRIMARY KEY,
        complaint_id INT NOT NULL,
        club_id      INT NOT NULL,
        name         VARCHAR(200),
        contact      VARCHAR(200),
        message      TEXT,
        created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (complaint_id) REFERENCES complaints(id),
        FOREIGN KEY (club_id)      REFERENCES users(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS club_posts (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        club_id     INT NOT NULL,
        post_type   VARCHAR(30)  NOT NULL,
        title       VARCHAR(300) NOT NULL,
        content     TEXT,
        video_url   VARCHAR(500),
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (club_id) REFERENCES users(id)
    )''')

    # Seed admin
    c.execute("SELECT id FROM users WHERE username='admin'")
    if not c.fetchone():
        c.execute("INSERT INTO users (username,password,role,full_name) VALUES (%s,%s,%s,%s)",
                  ('admin', hash_pw('admin123'), 'admin', 'System Admin'))

    conn.commit(); c.close(); conn.close()


# ──────────────────────────────────────────────
# KEYWORD FALLBACK HELPER
# ──────────────────────────────────────────────
def keyword_fallback(title, description, user_urgency):
    """Pure keyword-based classification used when AI fails."""
    full_text = (title + " " + description).lower()

    detected_dept = "General Administration"
    for dept, keywords in DEPARTMENT_MAP.items():
        if dept == "General Administration":
            continue
        for key in keywords:
            if key.lower() in full_text:
                detected_dept = dept
                break
        if detected_dept != "General Administration":
            break

    ai_urgency = "urgent" if any(w in full_text for w in DANGER_WORDS) else "not_urgent"
    final_urgency = "urgent" if (ai_urgency == "urgent" or user_urgency == "urgent") else "not_urgent"

    dept_to_category = {
        "Municipal Corporation":  "Infrastructure",
        "Electricity Board":      "Electricity",
        "Health Department":      "Health",
        "Police / Public Safety": "Safety",
        "Education Department":   "Education",
        "Transport Department":   "Transport",
        "Environment Department": "Environment",
        "Revenue / Land":         "Land",
        "Social Welfare":         "Social",
        "General Administration": "General"
    }
    category = dept_to_category.get(detected_dept, "General")

    return {
        "department":    detected_dept,
        "category":      category,
        "urgency_ai":    ai_urgency,
        "urgency_final": final_urgency,
        "ai_summary":    f"Complaint about {title.lower()}. Auto-classified via keyword matching."
    }


# ──────────────────────────────────────────────
# AI HELPERS  (Groq — fully fixed)
# ──────────────────────────────────────────────
def ai_analyse_complaint(title, description, user_urgency):
    """
    Groq AI Classification with strict JSON enforcement.
    urgency_final is ALWAYS recalculated in Python — never trusted from AI output.
    """
    dept_list = list(DEPARTMENT_MAP.keys())

    dept_to_category = {
        "Municipal Corporation":  "Infrastructure",
        "Electricity Board":      "Electricity",
        "Health Department":      "Health",
        "Police / Public Safety": "Safety",
        "Education Department":   "Education",
        "Transport Department":   "Transport",
        "Environment Department": "Environment",
        "Revenue / Land":         "Land",
        "Social Welfare":         "Social",
        "General Administration": "General"
    }

    system_prompt = """You are a civic grievance classification API.
You ONLY output raw valid JSON. No markdown. No backticks. No explanation. No extra text.
Just the JSON object and nothing else."""

    user_prompt = f"""Classify this civic complaint and return ONLY a JSON object.

COMPLAINT TITLE: {title}
COMPLAINT DESCRIPTION: {description}

RULES:
- department must be exactly one of: {dept_list}
- category must be exactly one of: {VALID_CATEGORIES}
- urgency_ai: mark "urgent" if complaint involves danger, injury, fire, flood, electric shock, crime, health emergency. Otherwise "not_urgent"
- ai_summary: one sentence describing what the complaint is about and its urgency.

OUTPUT (JSON only, no markdown, no extra text):
{{"department": "...", "category": "...", "urgency_ai": "...", "ai_summary": "..."}}"""

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt}
            ],
            temperature=0.0,   # deterministic output
            max_tokens=200,
        )

        raw = response.choices[0].message.content.strip()
        print(f"🤖 Groq raw response: {raw}")

        # strip markdown fences if added
        raw = re.sub(r'^```(?:json)?\s*', '', raw, flags=re.MULTILINE)
        raw = re.sub(r'\s*```$',          '', raw, flags=re.MULTILINE)
        raw = raw.strip()

        # extract JSON object
        json_match = re.search(r'\{[^{}]*\}', raw, re.DOTALL)
        if not json_match:
            raise ValueError(f"No JSON found in: {raw}")

        data = json.loads(json_match.group())

        # ── Validate department ────────────────────────────────────
        if data.get('department') not in DEPARTMENT_MAP:
            print(f"⚠️  Bad department '{data.get('department')}' → keyword correction")
            fallback = keyword_fallback(title, description, user_urgency)
            data['department'] = fallback['department']

        # ── Validate category ──────────────────────────────────────
        if data.get('category') not in VALID_CATEGORIES:
            print(f"⚠️  Bad category '{data.get('category')}' → auto-fixing from department")
            data['category'] = dept_to_category.get(data.get('department'), "General")

        # ── Validate urgency_ai ────────────────────────────────────
        if data.get('urgency_ai') not in ('urgent', 'not_urgent'):
            full_text = (title + " " + description).lower()
            data['urgency_ai'] = "urgent" if any(w in full_text for w in DANGER_WORDS) else "not_urgent"

        # ── ALWAYS recalculate urgency_final in Python ─────────────
        # This is the cross-verification: user urgency OR ai urgency → final urgent
        if user_urgency == 'urgent' or data.get('urgency_ai') == 'urgent':
            data['urgency_final'] = 'urgent'
        else:
            data['urgency_final'] = 'not_urgent'

        # ── Validate ai_summary ────────────────────────────────────
        if not data.get('ai_summary') or len(data.get('ai_summary', '')) < 5:
            data['ai_summary'] = f"Complaint regarding {title.lower()} submitted by user."

        print(f"✅ Final classification: {data}")
        return data

    except Exception as e:
        print(f"⚠️  Groq AI failed: {e} → keyword fallback")
        return keyword_fallback(title, description, user_urgency)


# ──────────────────────────────────────────────
# AUTH HELPERS
# ──────────────────────────────────────────────
def login_required(role=None):
    if 'user_id' not in session:
        return False
    if role and session.get('role') != role:
        return False
    return True


# ──────────────────────────────────────────────
# LANDING
# ──────────────────────────────────────────────
@app.route('/')
def landing():
    return render_template('landing.html')


# ──────────────────────────────────────────────
# AUTH
# ──────────────────────────────────────────────
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = hash_pw(request.form['password'])
        conn = get_db(); cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT * FROM users WHERE username=%s AND password=%s',
                       (username, password))
        user = cursor.fetchone()
        cursor.close(); conn.close()
        if user:
            session.update({'user_id': user['id'], 'username': user['username'],
                            'role': user['role']})
            return redirect(url_for({
                'admin': 'admin_dashboard',
                'club':  'club_dashboard'
            }.get(user['role'], 'user_dashboard')))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username  = request.form['username'].strip()
        password  = request.form['password'].strip()
        role      = request.form['role']
        full_name = request.form.get('full_name', '').strip()
        email     = request.form.get('email', '').strip()
        phone     = request.form.get('phone', '').strip()
        club_name = request.form.get('club_name', '').strip()
        club_desc = request.form.get('club_desc', '').strip()

        if role not in ('user', 'club'):
            flash('Invalid role.', 'error')
            return render_template('register.html')
        if not username or not password:
            flash('Username and password required.', 'error')
            return render_template('register.html')
        try:
            conn = get_db(); cursor = conn.cursor()
            cursor.execute(
                'INSERT INTO users (username,password,role,full_name,email,phone,club_name,club_desc) '
                'VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                (username, hash_pw(password), role, full_name, email, phone, club_name, club_desc)
            )
            conn.commit(); cursor.close(); conn.close()
            flash('Account created! Please log in.', 'success')
            return redirect(url_for('login'))
        except mysql.connector.IntegrityError:
            flash('Username already taken.', 'error')
    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))


# ──────────────────────────────────────────────
# USER
# ──────────────────────────────────────────────
@app.route('/user')
def user_dashboard():
    if not login_required('user'):
        return redirect(url_for('login'))
    conn = get_db(); cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM complaints WHERE user_id=%s ORDER BY id DESC',
                   (session['user_id'],))
    my_complaints = cursor.fetchall()

    cursor.execute('''SELECT c.*, u.username AS submitter
                      FROM complaints c JOIN users u ON c.user_id=u.id
                      WHERE c.latitude IS NOT NULL
                      ORDER BY c.created_at DESC LIMIT 20''')
    nearby = cursor.fetchall()

    cursor.execute('''SELECT p.*, u.username AS club_username, u.club_name
                      FROM club_posts p JOIN users u ON p.club_id=u.id
                      ORDER BY p.created_at DESC LIMIT 10''')
    club_feed = cursor.fetchall()

    cursor.close(); conn.close()
    return render_template('user_dashboard.html',
                           my_complaints=my_complaints,
                           nearby=nearby,
                           club_feed=club_feed)


@app.route('/user/submit', methods=['GET', 'POST'])
def user_submit():
    if not login_required('user'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        title         = request.form['title'].strip()
        description   = request.form['description'].strip()
        urgency_user  = request.form.get('urgency', 'not_urgent')
        location_text = request.form.get('location_text', '').strip()
        latitude      = request.form.get('latitude') or None
        longitude     = request.form.get('longitude') or None

        if not title or not description:
            flash('Title and description are required.', 'error')
            return render_template('user_submit.html')

        # handle image upload
        image_path = None
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename and allowed_file(file.filename):
                fname = secure_filename(file.filename)
                fname = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{fname}"
                save_path = os.path.join(app.config['UPLOAD_FOLDER'], fname)
                os.makedirs(os.path.dirname(save_path), exist_ok=True)
                file.save(save_path)
                image_path = f"uploads/{fname}"

        # Groq AI analysis
        ai = ai_analyse_complaint(title, description, urgency_user)

        conn = get_db(); cursor = conn.cursor()
        cursor.execute('''INSERT INTO complaints
            (title,description,urgency_user,urgency_ai,urgency_final,
             department,category,ai_summary,location_text,latitude,longitude,
             image_path,user_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
            (title, description, urgency_user, ai['urgency_ai'], ai['urgency_final'],
             ai['department'], ai['category'], ai['ai_summary'],
             location_text, latitude, longitude, image_path, session['user_id'])
        )
        conn.commit(); cursor.close(); conn.close()
        flash('✅ Complaint submitted! AI has categorised it automatically.', 'success')
        return redirect(url_for('user_dashboard'))

    return render_template('user_submit.html')


@app.route('/user/complaint/<int:cid>')
def user_complaint_detail(cid):
    if not login_required('user'):
        return redirect(url_for('login'))
    conn = get_db(); cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM complaints WHERE id=%s AND user_id=%s',
                   (cid, session['user_id']))
    complaint = cursor.fetchone()
    if not complaint:
        flash('Complaint not found.', 'error')
        return redirect(url_for('user_dashboard'))
    cursor.execute('''SELECT r.message,r.created_at,u.username,u.role
                      FROM responses r JOIN users u ON r.responder_id=u.id
                      WHERE r.complaint_id=%s ORDER BY r.created_at''', (cid,))
    responses = cursor.fetchall()
    cursor.close(); conn.close()
    return render_template('complaint_detail.html', complaint=complaint, responses=responses)


@app.route('/user/volunteer/<int:cid>', methods=['POST'])
def user_volunteer(cid):
    if not login_required('user'):
        return redirect(url_for('login'))
    flash('Thank you for volunteering! The admin will contact you.', 'success')
    return redirect(url_for('user_complaint_detail', cid=cid))


# ──────────────────────────────────────────────
# CLUB
# ──────────────────────────────────────────────
@app.route('/club')
def club_dashboard():
    if not login_required('club'):
        return redirect(url_for('login'))
    conn = get_db(); cursor = conn.cursor(dictionary=True)
    cursor.execute('''SELECT c.*, u.username AS submitter
                      FROM complaints c JOIN users u ON c.user_id=u.id
                      ORDER BY c.urgency_final DESC, c.created_at DESC''')
    complaints = cursor.fetchall()
    cursor.execute('''SELECT p.*, u.club_name FROM club_posts p
                      JOIN users u ON p.club_id=u.id ORDER BY p.created_at DESC''')
    posts = cursor.fetchall()
    cursor.close(); conn.close()
    return render_template('club_dashboard.html', complaints=complaints, posts=posts)


@app.route('/club/complaint/<int:cid>')
def club_complaint_detail(cid):
    if not login_required('club'):
        return redirect(url_for('login'))
    conn = get_db(); cursor = conn.cursor(dictionary=True)
    cursor.execute('''SELECT c.*, u.username AS submitter FROM complaints c
                      JOIN users u ON c.user_id=u.id WHERE c.id=%s''', (cid,))
    complaint = cursor.fetchone()
    cursor.execute('''SELECT r.message,r.created_at,u.username,u.role
                      FROM responses r JOIN users u ON r.responder_id=u.id
                      WHERE r.complaint_id=%s ORDER BY r.created_at''', (cid,))
    responses = cursor.fetchall()
    cursor.execute('SELECT * FROM volunteers WHERE complaint_id=%s', (cid,))
    volunteers = cursor.fetchall()
    cursor.close(); conn.close()
    return render_template('club_complaint_detail.html',
                           complaint=complaint, responses=responses, volunteers=volunteers)


@app.route('/club/respond/<int:cid>', methods=['POST'])
def club_respond(cid):
    if not login_required('club'):
        return redirect(url_for('login'))
    msg = request.form['message'].strip()
    if msg:
        conn = get_db(); cursor = conn.cursor()
        cursor.execute('INSERT INTO responses (complaint_id,responder_id,message) VALUES (%s,%s,%s)',
                       (cid, session['user_id'], msg))
        cursor.execute("UPDATE complaints SET status='In Progress' WHERE id=%s AND status='Pending'", (cid,))
        conn.commit(); cursor.close(); conn.close()
        flash('Response posted!', 'success')
    return redirect(url_for('club_complaint_detail', cid=cid))


@app.route('/club/volunteer/<int:cid>', methods=['POST'])
def club_volunteer(cid):
    if not login_required('club'):
        return redirect(url_for('login'))
    name    = request.form.get('vol_name', '').strip()
    contact = request.form.get('vol_contact', '').strip()
    message = request.form.get('vol_message', '').strip()
    conn = get_db(); cursor = conn.cursor()
    cursor.execute('INSERT INTO volunteers (complaint_id,club_id,name,contact,message) VALUES (%s,%s,%s,%s,%s)',
                   (cid, session['user_id'], name, contact, message))
    conn.commit(); cursor.close(); conn.close()
    flash('✅ Volunteering details submitted!', 'success')
    return redirect(url_for('club_complaint_detail', cid=cid))


@app.route('/club/post', methods=['POST'])
def club_post():
    if not login_required('club'):
        return redirect(url_for('login'))
    post_type = request.form.get('post_type', 'issue')
    title     = request.form.get('post_title', '').strip()
    content   = request.form.get('post_content', '').strip()
    video_url = request.form.get('video_url', '').strip()
    if title:
        conn = get_db(); cursor = conn.cursor()
        cursor.execute('INSERT INTO club_posts (club_id,post_type,title,content,video_url) VALUES (%s,%s,%s,%s,%s)',
                       (session['user_id'], post_type, title, content, video_url))
        conn.commit(); cursor.close(); conn.close()
        flash('Post published!', 'success')
    return redirect(url_for('club_dashboard'))


# ──────────────────────────────────────────────
# ADMIN
# ──────────────────────────────────────────────
@app.route('/admin')
def admin_dashboard():
    if not login_required('admin'):
        return redirect(url_for('login'))
    conn = get_db(); cursor = conn.cursor(dictionary=True)
    cursor.execute('''SELECT c.*, u.username AS submitter
                      FROM complaints c JOIN users u ON c.user_id=u.id
                      ORDER BY
                        CASE c.urgency_final WHEN 'urgent' THEN 0 ELSE 1 END,
                        c.created_at DESC''')
    complaints = cursor.fetchall()
    cursor.execute("SELECT * FROM users WHERE role != 'admin'")
    users = cursor.fetchall()

    dept_map = {}
    for comp in complaints:
        dept = comp.get('department') or 'General Administration'
        dept_map.setdefault(dept, []).append(comp)

    stats = {
        'total':      len(complaints),
        'pending':    sum(1 for c in complaints if c['status'] == 'Pending'),
        'inprogress': sum(1 for c in complaints if c['status'] == 'In Progress'),
        'resolved':   sum(1 for c in complaints if c['status'] == 'Resolved'),
        'urgent':     sum(1 for c in complaints if c['urgency_final'] == 'urgent'),
        'users':      sum(1 for u in users if u['role'] == 'user'),
        'clubs':      sum(1 for u in users if u['role'] == 'club'),
    }
    cursor.close(); conn.close()
    return render_template('admin_dashboard.html',
                           complaints=complaints, users=users,
                           stats=stats, dept_map=dept_map)


@app.route('/admin/update_status/<int:cid>', methods=['POST'])
def admin_update_status(cid):
    if not login_required('admin'): return redirect(url_for('login'))
    status = request.form['status']
    if status in ('Pending', 'In Progress', 'Resolved'):
        conn = get_db(); cursor = conn.cursor()
        cursor.execute('UPDATE complaints SET status=%s WHERE id=%s', (status, cid))
        conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/respond/<int:cid>', methods=['POST'])
def admin_respond(cid):
    if not login_required('admin'): return redirect(url_for('login'))
    msg = request.form['message'].strip()
    if msg:
        conn = get_db(); cursor = conn.cursor()
        cursor.execute('INSERT INTO responses (complaint_id,responder_id,message) VALUES (%s,%s,%s)',
                       (cid, session['user_id'], msg))
        conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete/<int:cid>', methods=['POST'])
def admin_delete(cid):
    if not login_required('admin'): return redirect(url_for('login'))
    conn = get_db(); cursor = conn.cursor()
    cursor.execute('DELETE FROM volunteers WHERE complaint_id=%s', (cid,))
    cursor.execute('DELETE FROM responses WHERE complaint_id=%s', (cid,))
    cursor.execute('DELETE FROM complaints WHERE id=%s', (cid,))
    conn.commit(); cursor.close(); conn.close()
    flash('Complaint deleted.', 'success')
    return redirect(url_for('admin_dashboard'))


# ──────────────────────────────────────────────
# API ENDPOINTS
# ──────────────────────────────────────────────
@app.route('/api/nearby')
def api_nearby():
    try:
        lat = float(request.args.get('lat', 0))
        lng = float(request.args.get('lng', 0))
    except ValueError:
        return jsonify([])
    conn = get_db(); cursor = conn.cursor(dictionary=True)
    cursor.execute('''SELECT id,title,category,status,latitude,longitude,location_text,urgency_final
                      FROM complaints
                      WHERE latitude IS NOT NULL
                      HAVING (POW(latitude-%s,2) + POW(longitude-%s,2)) < 0.25
                      LIMIT 30''', (lat, lng))
    rows = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(rows)


# ──────────────────────────────────────────────
# RUN
# ──────────────────────────────────────────────
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

try:
    init_db()
    print("✅ Database initialized")
except Exception as e:
    print("DB Error:", e)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)