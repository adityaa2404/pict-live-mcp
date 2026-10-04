# PICT Live MCP Server — Operating Guide & Tool Catalog (`working.md`)

Location: `D:\pict_live_mcp`

---

## 🧰 Complete Catalog of All 15 MCP Tools

| # | Tool Name | Parameters | What It Does & Returns | Example Query Supported |
|---|---|---|---|---|
| 1 | `get_candidate_interviews` | `candidate_name: str` | Retrieves all interview experiences uploaded by a specific student across companies. | *"Get me Aditya's Barclays and Microsoft interviews"* |
| 2 | `get_company_questions_by_topic` | `company: str, topic: str` | Filters and extracts questions asked at a target company for a specific topic/category. | *"Get me all DBMS questions asked for ProdNA"* / *"LeetCode questions for Mastercard"* |
| 3 | `check_company_experience` | `company: str` | Checks if interview experiences exist for a company, supporting fuzzy matching for misspellings. | *"Is there any interview experience for vhsmo / procdna?"* |
| 4 | `search_company` | `company: str` | Retrieves all interview experiences for a specified company (e.g. Google, Microsoft, Barclays, ProdNA). | *"Search Google interviews"* |
| 5 | `get_interview` | `company: str, role: str` | Fetches a specific interview experience by company and role. | *"Get SDE interview at Microsoft"* |
| 6 | `get_profile` | `username_or_email: str` | Retrieves candidate profile details (Name, Branch, CGPA, Placement stats). | *"Get candidate profile for Aditya"* |
| 7 | `get_comments` | `interview_id: str` | Fetches student comments, upvotes, and discussion threads. | *"Get comments on pict-exp-001"* |
| 8 | `search_role` | `role: str` | Searches interview experiences by job role keyword (`SDE`, `Backend`, `Security`, `ML`). | *"Search Backend roles"* |
| 9 | `search_technology` | `tech: str` | Searches experiences matching tech topics (`Graph`, `DP`, `Redis`, `Java`, `DBMS`). | *"Search Redis experiences"* |
| 10 | `compare_interviews` | `company_a: str, company_b: str` | Side-by-side comparison matrix (difficulty rating, rounds, topics, offer rate). | *"Compare Microsoft and Amazon"* |
| 11 | `latest_experiences` | `limit: int` | Returns the newest interview experiences posted on PICT Live. | *"Show 5 latest experiences"* |
| 12 | `company_statistics` | `company: str` | Calculates statistical overview for a company (total interviews, avg rounds, top 5 topics). | *"Statistics for Mastercard"* |
| 13 | `search_keyword` | `query: str` | Performs natural language BM25 & fuzzy search across all titles, descriptions, and rounds. | *"Graph algorithms in coding rounds"* |
| 14 | `summarize_interview` | `interview_id: str` | Uses AI (Gemini / Analytical Engine) to generate structured round-by-round summary and takeaways. | *"Summarize Microsoft interview"* |
| 15 | `extract_questions` | `interview_id: str` | Extracts a clean, bulleted list of all technical and coding questions asked in an interview. | *"Extract all questions from Google interview"* |

---

## 💻 Quick Reference Commands

```powershell
# 1. Open project directory
cd D:\pict_live_mcp

# 2. Activate virtual environment
.\venv\Scripts\Activate.ps1

# 3. Run MCP server locally (Claude Code / VS Code / Cursor)
.\venv\Scripts\python.exe main.py

# 4. Add to Claude Code CLI
claude mcp add pict-live -- D:\pict_live_mcp\venv\Scripts\python.exe D:\pict_live_mcp\main.py

# 5. Run Pytest Test Suite
.\venv\Scripts\python.exe -m pytest tests/ -v
```
