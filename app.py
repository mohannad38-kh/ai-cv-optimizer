from flask import Flask, render_template, request, jsonify, send_file
import google.generativeai as genai
import os
import PyPDF2
import docx
import markdown
import io
from weasyprint import HTML

app = Flask(__name__, template_folder='.')

# قراءة مفتاح Gemini من متغيرات البيئة في Render فقط (لا تكتب المفتاح داخل الكود)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

model = genai.GenerativeModel('gemini-2.5-flash') if GEMINI_API_KEY else None

user_usage = {}
FREE_LIMIT = 3


def extract_text_from_pdf(file_stream):
    reader = PyPDF2.PdfReader(file_stream)
    text = ""
    for page in reader.pages:
        extracted = page.extract_text()
        if extracted:
            text += extracted + "\n"
    return text


def extract_text_from_docx(file_stream):
    doc = docx.Document(file_stream)
    return "\n".join([p.text for p in doc.paragraphs if p.text])


def pick_pdf_theme(job_title: str, style_hint: str = ""):
    """اختيار ألوان وهوية بصرية للـ PDF تلقائياً حسب الوظيفة أو تلميح المستخدم."""
    combined = f"{job_title} {style_hint}".lower()

    if any(k in combined for k in ["ai", "data", "ml", "machine", "robot", "engineer", "developer", "software", "python", "cyber", "تقن", "برمج", "ذكاء"]):
        return {"primary": "#0f766e", "secondary": "#134e4a", "bg_tint": "#f0fdfa", "border": "#5eead4"}
    if any(k in combined for k in ["manager", "lead", "director", "ceo", "product", "business", "finance", "مدير", "قياد", "مال", "أعمال"]):
        return {"primary": "#1e293b", "secondary": "#b45309", "bg_tint": "#f8fafc", "border": "#cbd5e1"}
    if any(k in combined for k in ["design", "ui", "ux", "creative", "marketing", "content", "media", "تصميم", "تسويق", "مبدع"]):
        return {"primary": "#7c3aed", "secondary": "#db2777", "bg_tint": "#faf5ff", "border": "#d8b4fe"}
    if any(k in combined for k in ["academic", "research", "phd", "professor", "lecturer", "scientist", "أكاديم", "بحث", "علم"]):
        return {"primary": "#3730a3", "secondary": "#1e1b4b", "bg_tint": "#eef2ff", "border": "#c7d2fe"}

    return {"primary": "#2563eb", "secondary": "#1e3a8a", "bg_tint": "#eff6ff", "border": "#bfdbfe"}


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/robots.txt')
def robots_txt():
    return "User-agent: *\nAllow: /", 200, {'Content-Type': 'text/plain; charset=utf-8'}


@app.route('/optimize', methods=['POST'])
def optimize_cv():
    user_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    if user_ip and ',' in user_ip:
        user_ip = user_ip.split(',')[0].strip()

    current_usage = user_usage.get(user_ip, 0)
    if current_usage >= FREE_LIMIT:
        return jsonify({
            'result': 'لقد استهلكت محاولاتك الـ 3 المجانية لهذا اليوم. / You have consumed your 3 free trials for today.'
        }), 403

    try:
        if not model:
            return jsonify({'result': 'مفتاح GEMINI_API_KEY غير معرف في البيئة. / GEMINI_API_KEY is not set.'}), 500

        job_title = request.form.get('job_title', '').strip()
        language = request.form.get('language', 'English').strip()
        style_hint = request.form.get('style_hint', '').strip()
        cv_text = request.form.get('cv_text', '')

        if 'cv_file' in request.files and request.files['cv_file'].filename != '':
            file = request.files['cv_file']
            filename = file.filename.lower()
            if filename.endswith('.pdf'):
                cv_text = extract_text_from_pdf(file.stream)
            elif filename.endswith('.docx'):
                cv_text = extract_text_from_docx(file.stream)

        if not cv_text.strip():
            return jsonify({'result': 'يرجى إدخال نص أو رفع ملف سيرة ذاتية صالح. / Please enter text or upload a valid CV file.'}), 400

        prompt = f"""
You are a senior resume designer and ATS specialist.
Create a DISTINCT, standout, tailored CV for the role: '{job_title}'.
Target Output Language: {language}.
User style preference (if empty, invent the most fitting modern executive/technical structure yourself): "{style_hint or 'AI decides the best unique layout'}".

Requirements:
1. Do NOT use a generic one-size-fits-all structure. Adapt section order, emphasis, and phrasing to highlight this specific candidate's strongest assets for '{job_title}'.
2. Keep headers ATS-readable and professional, with strong action verbs and quantifiable impact wherever present.
3. Do NOT fabricate facts, degrees, or companies not found in the source CV.
4. Output clean Markdown using ## for section headings, **bold** for key terms/roles, and concise bullet points.

CV Content:
{cv_text}
"""
        response = model.generate_content(prompt)
        raw_text = response.text or ""
        formatted_html = markdown.markdown(raw_text)

        user_usage[user_ip] = current_usage + 1

        return jsonify({
            'raw_text': raw_text,
            'formatted_html': formatted_html,
            'remaining_tries': FREE_LIMIT - user_usage[user_ip],
            'job_title': job_title,
            'style_hint': style_hint
        })

    except Exception as e:
        return jsonify({'result': f"حدث خطأ أثناء معالجة الطلب: {str(e)}"}), 500


@app.route('/download/word', methods=['POST'])
def download_word():
    content = request.form.get('content', '')
    job_title = request.form.get('job_title', 'Optimized CV')

    doc = docx.Document()
    doc.add_heading(f'Optimized CV - {job_title}', 0)
    for line in content.split('\n'):
        doc.add_paragraph(line)

    file_stream = io.BytesIO()
    doc.save(file_stream)
    file_stream.seek(0)

    return send_file(
        file_stream,
        as_attachment=True,
        download_name='Optimized_Resume.docx',
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )


@app.route('/download/pdf', methods=['POST'])
def download_pdf():
    raw_content = request.form.get('content', '')
    direction = request.form.get('direction', 'ltr')
    job_title = request.form.get('job_title', '')
    style_hint = request.form.get('style_hint', '')
    lang_attr = 'ar' if direction == 'rtl' else 'en'
    align = 'right' if direction == 'rtl' else 'left'

    theme = pick_pdf_theme(job_title, style_hint)
    rendered_body = markdown.markdown(raw_content)

    title_text = (
        f"السيرة الذاتية الاحترافية — {job_title}" if direction == 'rtl' and job_title
        else ("السيرة الذاتية الاحترافية (ATS Optimized)" if direction == 'rtl'
              else (f"Tailored Resume — {job_title}" if job_title else "Optimized Resume (ATS)"))
    )

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{lang_attr}" dir="{direction}">
    <head>
        <meta charset="UTF-8">
        <style>
            @page {{ size: A4; margin: 18mm 16mm; }}
            body {{
                font-family: DejaVu Sans, Arial, sans-serif;
                color: #111827;
                line-height: 1.55;
                font-size: 10.5pt;
                direction: {direction};
                text-align: {align};
                margin: 0;
            }}
            .banner {{
                background: {theme['bg_tint']};
                border-{align}: 5px solid {theme['primary']};
                border-bottom: 1px solid {theme['border']};
                padding: 12px 16px;
                margin-bottom: 18px;
                border-radius: 6px;
            }}
            .banner h1 {{
                margin: 0;
                font-size: 15pt;
                color: {theme['secondary']};
            }}
            h2 {{
                color: {theme['primary']};
                font-size: 12pt;
                border-bottom: 1.5px solid {theme['border']};
                padding-bottom: 4px;
                margin-top: 16px;
                margin-bottom: 8px;
            }}
            h3 {{
                color: {theme['secondary']};
                font-size: 10.8pt;
                margin-top: 10px;
                margin-bottom: 4px;
            }}
            p {{ margin: 4px 0 8px; }}
            ul {{ margin: 4px 0 10px; padding-{align}: 20px; }}
            li {{ margin-bottom: 4px; }}
            strong {{ color: #0f172a; }}
        </style>
    </head>
    <body>
        <div class="banner">
            <h1>{title_text}</h1>
        </div>
        <div class="content">{rendered_body}</div>
    </body>
    </html>
    """

    pdf_bytes = HTML(string=html_content).write_pdf()
    file_stream = io.BytesIO(pdf_bytes)
    file_stream.seek(0)

    return send_file(
        file_stream,
        as_attachment=True,
        download_name='Optimized_Resume.pdf',
        mimetype='application/pdf'
    )


if __name__ == '__main__':
    app.run(debug=True)
