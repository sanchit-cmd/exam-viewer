import re
import io
import pandas as pd
from flask import Flask, request, render_template_string

app = Flask(__name__)

# The HTML template using Tailwind CSS and MathJax, with Jinja2 templating
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Exam File Previewer</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script>
        MathJax = {
            tex: { inlineMath: [['\\\\(', '\\\\)']] }
        };
    </script>
    <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>
</head>
<body class="bg-gray-100 text-gray-800 font-sans p-8">
    <div class="max-w-4xl mx-auto">
        
        <div class="bg-white p-6 rounded-lg shadow-md border border-gray-200 mb-8">
            <h1 class="text-2xl font-bold text-gray-900 mb-2">Exam File Previewer</h1>
            <p class="text-sm text-gray-600 mb-6">Upload your Excel (.xlsx) or CSV file to preview the exam structure.</p>
            
            <form action="/" method="POST" enctype="multipart/form-data" class="flex items-center gap-4">
                <input type="file" name="file" accept=".xlsx, .xls, .csv" required
                       class="block w-full text-sm text-slate-500
                              file:mr-4 file:py-2 file:px-4
                              file:rounded-full file:border-0
                              file:text-sm file:font-semibold
                              file:bg-blue-50 file:text-blue-700
                              hover:file:bg-blue-100 transition" />
                <button type="submit" class="bg-blue-600 text-white px-6 py-2 rounded-full font-semibold hover:bg-blue-700 transition">
                    Preview
                </button>
            </form>
            
            {% if error %}
            <div class="mt-4 p-4 bg-red-50 border-l-4 border-red-500 text-red-700">
                <strong>Error:</strong> {{ error }}
            </div>
            {% endif %}
        </div>

        {% if questions %}
        <div class="space-y-6">
            {% for q in questions %}
            <div class="bg-white p-6 rounded-lg shadow-sm border border-gray-200 relative">
                <div class="flex justify-between items-start mb-4">
                    <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                        Q{{ loop.index }} | {{ q.category }}
                    </span>
                    <span class="text-sm font-semibold text-gray-500">{{ q.marks }} Marks</span>
                </div>
                
                <h3 class="text-lg font-medium text-gray-900 mb-4">{{ q.statement }}</h3>
                
                <div class="mb-6 space-y-2">
                    {% for opt in q.options %}
                    <div class="flex items-center p-3 mt-2 rounded-md border {% if opt.is_correct %}bg-green-50 border-green-300{% else %}bg-gray-50 border-gray-200{% endif %}">
                        <div class="flex-shrink-0 h-5 w-5 rounded-full border flex items-center justify-center mr-3 {% if opt.is_correct %}bg-green-500 border-green-500 text-white{% else %}border-gray-400{% endif %}">
                            {% if opt.is_correct %}✓{% endif %}
                        </div>
                        <div class="text-gray-700 w-full">{{ opt.text }}</div>
                    </div>
                    {% endfor %}
                </div>

                {% if q.explanation %}
                <div class="mt-4 p-4 bg-yellow-50 border-l-4 border-yellow-400 rounded-r-md text-sm text-yellow-800">
                    <strong>Explanation:</strong> <br/> {{ q.explanation }}
                </div>
                {% endif %}

                {% if q.tags %}
                <div class="mt-4 flex gap-2">
                    {% for tag in q.tags %}
                    <span class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200">
                        {{ tag }}
                    </span>
                    {% endfor %}
                </div>
                {% endif %}
            </div>
            {% endfor %}
        </div>
        {% endif %}
    </div>
</body>
</html>
"""

def format_latex(text):
    if pd.isna(text) or not str(text).strip():
        return ""
    return str(text).replace('[latex]', '\\(').replace('[/latex]', '\\)')

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template_string(HTML_TEMPLATE, questions=None, error=None)
    
    file = request.files.get("file")
    if not file or file.filename == "":
        return render_template_string(HTML_TEMPLATE, questions=None, error="No file selected.")

    try:
        # Read the uploaded file into a pandas DataFrame
        file_bytes = file.read()
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(file_bytes))
        else:
            df = pd.read_excel(io.BytesIO(file_bytes))

        # Clean column names for robust matching (identical to your Django logic)
        df.columns = [str(c).strip().lower() for c in df.columns]

        # Extract columns dynamically
        weight_col = next((c for c in df.columns if 'weight' in c), None)
        correct_col = next((c for c in df.columns if 'correct answer' in c), None)
        explanation_col = next((c for c in df.columns if 'explanation' in c), None)
        tags_col = next((c for c in df.columns if 'tags' in c), None)

        required_cols = ["question", "answer 1", "answer 2", "answer 3", "answer 4"]
        for col in required_cols:
            if col not in df.columns:
                return render_template_string(HTML_TEMPLATE, questions=None, error=f"Missing required column: {col}")

        parsed_questions = []

        for index, row in df.iterrows():
            if pd.isna(row["question"]) or not str(row["question"]).strip():
                continue

            # Parse basic fields
            statement = format_latex(row["question"])
            category = str(row.get("category", "General")).strip()
            if category.lower() == 'nan': category = "General"
            
            marks = float(row[weight_col]) if weight_col and not pd.isna(row[weight_col]) else 4.0
            explanation = format_latex(row[explanation_col]) if explanation_col else ""
            
            raw_tags = str(row[tags_col]).strip() if tags_col and not pd.isna(row[tags_col]) else ""
            tags = [t.strip() for t in raw_tags.split(',') if t.strip()]

            # Determine correct answers
            correct_ans_raw = str(row[correct_col]).strip() if correct_col else ""
            correct_indices = re.findall(r'\d+', correct_ans_raw) if correct_ans_raw.lower() != 'nan' else []

            # Build options
            options = []
            for i in range(1, 5):
                ans_text = row.get(f"answer {i}", "")
                if not pd.isna(ans_text) and str(ans_text).strip():
                    options.append({
                        "text": format_latex(ans_text),
                        "is_correct": str(i) in correct_indices
                    })

            parsed_questions.append({
                "statement": statement,
                "category": category,
                "marks": marks,
                "explanation": explanation,
                "tags": tags,
                "options": options
            })

        return render_template_string(HTML_TEMPLATE, questions=parsed_questions, error=None)

    except Exception as e:
        return render_template_string(HTML_TEMPLATE, questions=None, error=str(e))


if __name__ == "__main__":
    # Runs the app on port 5000 by default
    app.run(debug=True, host="0.0.0.0")