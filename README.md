<p align="center">
  <img src="https://img.icons8.com/color/96/artificial-intelligence.png" alt="Text-to-SQL Logo" width="96"/>
</p>

<h1 align="center">Text-to-SQL Agentic System</h1>

<p align="center">
  <em>Convert natural language questions into SQL — powered by a multi-agent AI pipeline</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Azure_OpenAI-GPT--4o--mini-0078D4?style=for-the-badge&logo=microsoft-azure&logoColor=white" alt="Azure OpenAI"/>
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Streamlit"/>
  <img src="https://img.shields.io/badge/FAISS-Vector_Search-00ADD8?style=for-the-badge" alt="FAISS"/>
  <img src="https://img.shields.io/badge/SQL_Server-Azure-CC2927?style=for-the-badge&logo=microsoft-sql-server&logoColor=white" alt="SQL Server"/>
  <img src="https://img.shields.io/badge/Semantic_Kernel-Agent_Orchestration-512BD4?style=for-the-badge" alt="Semantic Kernel"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="License"/>
  <img src="https://img.shields.io/badge/status-active-brightgreen?style=flat-square" alt="Status"/>
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs Welcome"/>
</p>

---

## 📖 About

A local Text-to-SQL agentic system that converts **natural language queries** into **SQL SELECT statements**, executes them against an Azure SQL Database, and returns results in **natural language**. The system uses a multi-agent pipeline architecture with defense-in-depth security to ensure only safe, read-only queries are executed.

---

## 🏗️ Architecture

```
User Query (Streamlit UI)
    │
    ▼
┌─────────────────────────────────┐
│      Pipeline Orchestrator       │
├─────────────────────────────────┤
│                                 │
│  1. Schema Indexer (FAISS)      │  → Column-level vector search
│         │                       │    to retrieve relevant schema
│         ▼                       │
│  2. Query Understanding Agent   │  → Parse intent, entities,
│         │                       │    filters, aggregations
│         ▼                       │
│  3. SQL Generator Agent         │  → Generate T-SQL SELECT
│         │                       │
│         ▼                       │
│  4. SQL Validator Agent         │  → Regex + LLM dual-layer
│         │                       │    security validation
│         ▼                       │
│  5. Database Plugin             │  → Execute query (read-only)
│         │                       │    with TOP 500 limit
│         ▼                       │
│  6. Answer Agent                │  → Convert results to
│                                 │    natural language
└─────────────────────────────────┘
    │
    ▼
Natural Language Response (Streamlit UI)
```

---

## ⚡ Tech Stack

| Component | Technology |
|-----------|-----------|
| **LLM** | Azure OpenAI GPT-4o-mini |
| **Embeddings** | Azure OpenAI text-embedding-ada-002 |
| **Vector Search** | FAISS (cosine similarity) |
| **Agent Orchestration** | Semantic Kernel |
| **Database** | Azure SQL Database (SQLAlchemy + pyodbc) |
| **UI** | Streamlit |
| **Configuration** | python-dotenv |

---

## 🚀 Getting Started

### Prerequisites

- Python 3.8+
- Azure OpenAI API access (GPT-4o-mini + text-embedding-ada-002 deployments)
- Azure SQL Database
- ODBC Driver 17/18 for SQL Server

### Installation

```bash
# Clone the repository
git clone https://github.com/CodeGovindz/Text-to-SQL.git
cd Text-to-SQL

# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

# Install dependencies
pip install -r requirements.txt
```

### Configuration

Create a `.env` file in the project root:

```env
# Required
AZURE_OPENAI_API_KEY=your_api_key_here

# Optional overrides
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=your_deployment_name
AZURE_EMBEDDING_DEPLOYMENT=your_embedding_deployment

DB_SERVER=your_server.database.windows.net
DB_NAME=your_database
DB_USER=your_username
DB_PASSWORD=your_password
```

### Run

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser and start asking questions!

---

## 💬 Sample Queries

| Query | Description |
|-------|-------------|
| `Show me all customers` | Retrieves all customer records |
| `How many orders do we have?` | Counts total orders |
| `What are the top 5 most expensive products?` | Lists highest-priced products |
| `Show me all orders from customer with ID 1` | Filters orders by customer |
| `What is the total revenue from all orders?` | Calculates total revenue |
| `List all products sorted by price descending` | Products ordered by price |

---

## 📁 Project Structure

```
Text-to-SQL/
├── agents/                          # AI Agent implementations
│   ├── query_understanding_agent.py # Parses NL → structured intent
│   ├── sql_generator_agent.py       # Generates T-SQL SELECT
│   ├── sql_validator_agent.py       # Regex + LLM security validation
│   └── answer_agent.py             # SQL results → NL response
├── config/                          # Configuration
│   ├── settings.py                 # Environment variables & defaults
│   └── schema_descriptions.py     # Column descriptions & relationships
├── database/                        # Database layer
│   ├── connector.py                # SQLAlchemy connection pooling
│   └── schema_extractor.py        # INFORMATION_SCHEMA extraction
├── orchestrator/                    # Pipeline coordination
│   └── pipeline.py                # 6-step agent workflow
├── plugins/                         # Semantic Kernel plugins
│   └── db_plugin.py               # Read-only query execution
├── schema_index/                    # Vector search
│   └── schema_indexer.py          # FAISS column-level indexing
├── utils/                           # Utilities
│   └── logger.py                  # Logging with credential redaction
├── app.py                          # Streamlit entry point
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment template
└── README.md
```

---

## 🔒 Security

The system implements **5 layers of defense-in-depth** security:

| Layer | Mechanism |
|-------|-----------|
| **1. Database** | Read-only session, autocommit disabled |
| **2. Regex Validation** | Blocks `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `GRANT`, `REVOKE`, `EXEC`, `xp_*`, `sp_*`, comments, multiple statements |
| **3. LLM Validation** | Catches obfuscated/complex malicious patterns |
| **4. Result Limiting** | `TOP 500` auto-injected; 50-row cap to Answer Agent |
| **5. Credential Redaction** | API keys, passwords, tokens never logged |

---

## 📄 License

This project is licensed under the MIT License.
