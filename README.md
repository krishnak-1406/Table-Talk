# 🗣️ TableTalk

### ***View Live : https://table-talk-rust.vercel.app/ ***

### **Ask your data. Get your answer.**

**TableTalk** is a natural-language data analysis web application that lets users upload CSV or Excel files and ask questions about their data in plain English — without knowing SQL.

> 💡 **Upload your data → Ask a question → TableTalk generates SQL → Get your answer**

---

## ✨ What can TableTalk do?

<table>
<tr>
<td>📂 <b>Upload Data</b><br>CSV, XLSX & XLS</td>
<td>🔍 <b>Understand Schema</b><br>Automatically detects columns</td>
<td>💬 <b>Ask Naturally</b><br>No SQL knowledge required</td>
</tr>
<tr>
<td>🧠 <b>Text-to-SQL</b><br>Converts questions into queries</td>
<td>🛡️ <b>Safe Queries</b><br>Read-only SQL protection</td>
<td>📊 <b>Analyze Results</b><br>Simple human-readable answers</td>
</tr>
</table>

---

## 🎯 Example

### You ask:

> **"Show the top 3 employees by sales"**

### TableTalk generates:

```sql
SELECT *
FROM employees
ORDER BY sales DESC
LIMIT 3;
```

### And returns:

```text
🥇 Rahul    ₹95,000
🥈 Priya    ₹89,000
🥉 Aman     ₹82,000
```

No SQL knowledge required.

---

## 🏗️ How it works

```text
                 👤 USER
                    │
                    ▼
             📂 Upload CSV/Excel
                    │
                    ▼
          🔍 Schema Detection
                    │
                    ▼
             🗄️ SQLite Database
                    │
                    ▼
          💬 Natural Language
                    │
                    ▼
            🧠 Text-to-SQL
                    │
                    ▼
            🛡️ SQL Validator
                    │
                    ▼
              ⚡ SQL Execution
                    │
                    ▼
            📊 Query Results
                    │
                    ▼
             💡 Simple Answer
```

---

## 🚀 Features

* 📂 Upload `.csv`, `.xlsx`, and `.xls`
* 🔍 Automatic schema detection
* 🧹 Basic data cleaning
* 💬 Natural-language queries
* 🔢 COUNT, SUM, AVG, MIN and MAX
* 🔎 Filtering with conditions
* ↕️ Sorting
* 🔝 Top-N queries
* 📊 Grouped analysis
* 🗄️ SQLite database storage
* 🛡️ Read-only SQL protection
* 🚫 Blocks destructive SQL operations
* 👀 Preview uploaded datasets
* 🧾 Display generated SQL
* 💡 Human-readable answers
* 🌙 Light/Dark theme
* 🧪 Automated testing

---

## 🔐 Security

AI-generated SQL should **never be trusted blindly**.

TableTalk uses multiple safety layers:

```text
User Question
      ↓
SQL Generation
      ↓
┌──────────────────────┐
│    SQL Validator     │
│                      │
│ ✓ SELECT             │
│ ✗ DROP               │
│ ✗ DELETE             │
│ ✗ UPDATE             │
│ ✗ INSERT             │
│ ✗ ALTER              │
│ ✗ TRUNCATE           │
└──────────┬───────────┘
           ↓
    SQLite Authorization
           ↓
      Read-only Query
```

The goal is to ensure that generated queries can **retrieve/analyze data without modifying the uploaded dataset**.

---

## 🤔 Why Text-to-SQL instead of RAG?

TableTalk is designed primarily for **structured/tabular data**.

### RAG

Best suited for:

```text
📄 PDFs
📚 Documents
📝 Notes
📖 Manuals
📃 Articles
```

Typical flow:

```text
Question
   ↓
Retrieve relevant text
   ↓
Context
   ↓
Answer
```

### TableTalk

Designed for:

```text
📊 CSV
📈 Excel
🗄️ Database tables
```

Flow:

```text
Question
   ↓
Text-to-SQL
   ↓
SQL
   ↓
Database calculation
   ↓
Exact result
```

The **database remains the source of truth**.

---

## 🧠 Current AI Architecture

The current MVP uses a **transparent rule-based Text-to-SQL baseline**.

For example:

```text
"how many"       → COUNT()
"average"        → AVG()
"highest"        → ORDER BY DESC
"lowest"         → ORDER BY ASC
"top 5"          → LIMIT 5
"from Delhi"     → WHERE city = 'Delhi'
```

The architecture is modular, so this component can later be replaced by an actual ML/LLM-based Text-to-SQL model.

---

## 🛠️ Technology Stack

| Technology     | Purpose            |
| -------------- | ------------------ |
| 🐍 Python      | Backend language   |
| ⚡ FastAPI      | REST API           |
| 🚀 Uvicorn     | Application server |
| 🐼 Pandas      | Data processing    |
| 📗 OpenPyXL    | XLSX support       |
| 📘 xlrd        | XLS support        |
| 🗄️ SQLite     | Database           |
| 🧪 Pytest      | Testing            |
| 🌐 HTTPX       | API testing        |
| 🎨 HTML/CSS/JS | Frontend           |

---

## 📁 Project Structure

```text
Table-Talk/
│
├── app/
│   ├── main.py
│   ├── routes/
│   ├── services/
│   ├── models/
│   └── database/
│
├── data/
│
├── tests/
│
├── requirements.txt
├── README.md
└── .gitignore
```

---

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/Krishna-aids/Table-Talk.git
cd Table-Talk
```

### 2. Create a virtual environment

Windows:

```bash
python -m venv venv
```

### 3. Activate it

```bash
venv\Scripts\activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Start the server

```bash
uvicorn app.main:app --reload
```

Open the application in your browser.

---

## 💬 Example Questions

Try questions such as:

```text
"How many employees are in Delhi?"

"What is the average salary?"

"Who has the highest sales?"

"Show the top 5 employees by salary."

"Show employees from Indore."

"Give me the average salary by department."

"Which department has the highest average salary?"

"Show employees older than 30."
```

---

## 🧪 Testing

Run:

```bash
pytest
```

The test suite covers important API and application behavior.

---

## 🗺️ Roadmap

### ✅ Phase 1 — Core

* [x] CSV upload
* [x] Excel upload
* [x] Schema detection
* [x] SQLite integration
* [x] Basic natural-language queries
* [x] SQL validation
* [x] Result display

### 🔄 Phase 2 — AI

* [ ] LLM-based Text-to-SQL
* [ ] Schema-aware prompting
* [ ] Better semantic column matching
* [ ] Ambiguity detection
* [ ] Automatic SQL correction
* [ ] Query confidence scoring

### 📊 Phase 3 — Advanced Analytics

* [ ] Automatic charts
* [ ] Multi-table queries
* [ ] JOIN support
* [ ] Date/time analytics
* [ ] Data-quality analysis
* [ ] Export results

### 💬 Phase 4 — Conversational AI

* [ ] Follow-up questions
* [ ] Conversation context
* [ ] Query history
* [ ] SQL explanations
* [ ] Interactive data exploration

### 🤖 Phase 5 — ML

* [ ] Build question-schema-SQL dataset
* [ ] Evaluate Text-to-SQL models
* [ ] Fine-tune an open-source model
* [ ] Compare rule-based vs ML performance
* [ ] Improve execution accuracy

### 🔒 Phase 6 — Privacy & Production

* [ ] Local AI inference
* [ ] Private/offline mode
* [ ] PostgreSQL support
* [ ] User authentication
* [ ] Multiple datasets per user
* [ ] Cloud deployment
* [ ] Query limits and timeouts

---

## 📈 Future Vision

TableTalk can eventually become a complete AI data analyst.

```text
                         TABLETALK
                             │
                             ▼
                          USER
                             │
                             ▼
                    Natural Language
                             │
                 ┌───────────┴───────────┐
                 ▼                       ▼
            Structured                Unstructured
                Data                     Data
                 │                       │
                 ▼                       ▼
             Text-to-SQL                RAG
                 │                       │
                 ▼                       ▼
             Database                Vector DB
                 │                       │
                 └──────────┬────────────┘
                            ▼
                     Answer Engine
                            │
                  ┌─────────┴─────────┐
                  ▼                   ▼
              📊 Charts           💡 Insights
                  │                   │
                  └─────────┬─────────┘
                            ▼
                           USER
```

---

## 🎓 Project Philosophy

TableTalk follows a simple separation of responsibilities:

> **The database stores the facts.**
> **The AI understands the question.**
> **SQL performs the calculation.**
> **The security layer controls what can execute.**
> **The interface explains the result.**

This prevents the AI from becoming the source of truth for the dataset.

---

## 🌟 Why TableTalk?

Traditional data analysis:

```text
Learn SQL
   ↓
Understand schema
   ↓
Write query
   ↓
Debug query
   ↓
Run query
   ↓
Interpret result
```

TableTalk:

```text
Ask a question
      ↓
Get the answer
```

---

## 👨‍💻 Development

Contributions, suggestions, and improvements are welcome.

If you find a bug or have an idea, open an issue in the repository.

---

## 📜 License

Add your preferred open-source license here.

---

<div align="center">

### 🗣️ TableTalk

**Ask your data. Get your answer.**

⭐ If you find this project interesting, consider starring the repository.

</div>




https://github.com/user-attachments/assets/8014953a-8d05-463b-8f71-fc55b5580de2



