# AI Powered Trip Advisor

AI Powered Trip Advisor is a Streamlit-based travel planning assistant that uses Anthropic + CrewAI to generate structured itineraries from natural language prompts.

It supports:

- Trip detail extraction from plain user text
- AI-generated day-wise itinerary and budget summary
- Trip persistence in MySQL
- PDF export for saved trips
- Email delivery of the generated PDF
- Multi-trip workflow in one Streamlit session

## Project Structure

- app.py: Streamlit UI and chat workflow
- AI_Powered_Trip_Advisor.py: Core logic (Anthropic calls, CrewAI orchestration, DB save, PDF, email)
- requirements.txt: Python dependencies
- text.txt: Sample prompts for manual testing

## Tech Stack

- Python
- Streamlit
- Anthropic API
- CrewAI
- MySQL
- ReportLab (PDF generation)
- Yagmail (email sending)

## Prerequisites

- Python 3.10+
- MySQL server running
- Anthropic API key
- SMTP credentials for email sending

## Installation

1. Clone or download this project.
2. Create and activate a virtual environment.
3. Install dependencies:

```bash
pip install -r requirements.txt
```

Note:

- The code imports crewai and mysql.connector. If these are missing in your environment, install:

```bash
pip install crewai mysql-connector-python
```

## Environment Variables

Create a .env file in the project root:

```env
# Anthropic
ANTHROPIC_API_KEY=your_anthropic_api_key
ANTHROPIC_MODEL=claude-sonnet-4-6
ANTHROPIC_VERSION=2023-06-01

# Email sender
EMAIL_USER=your_email@gmail.com
EMAIL_PASS=your_email_app_password

# MySQL
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_db_password
DB_NAME=travel_ai
DB_PORT=3306
```

## Database Setup

Create database and table:

```sql
CREATE DATABASE IF NOT EXISTS travel_ai;
USE travel_ai;

CREATE TABLE IF NOT EXISTS trips (
	id INT AUTO_INCREMENT PRIMARY KEY,
	email VARCHAR(255) NOT NULL,
	trip_json JSON NOT NULL,
	created_at DATETIME NOT NULL
);
```

## Run the Streamlit App

```bash
streamlit run app.py
```

Then open the local URL shown in terminal.

## How It Works

1. User enters email in sidebar.
2. User writes trip request in natural language.
3. App extracts structured trip details using Anthropic.
4. CrewAI generates strict JSON itinerary output.
5. App renders final readable summary.
6. User can save trip to MySQL.
7. App exports a PDF to C:/AI_Trips/Trip_<id>.pdf.
8. User can download PDF or send by email.

## Output Storage

- Saved trips: MySQL table trips
- Exported PDFs: C:/AI_Trips

## Optional CLI Mode

The file AI_Powered_Trip_Advisor.py also contains a terminal main() flow.

Run:

```bash
python AI_Powered_Trip_Advisor.py
```

## Test Prompts

Use examples from text.txt, such as:

- 5 days family trip from Nagpur to Goa in April by car with kids, budget around 20,000.
- 3 days business trip from Mumbai to Bengaluru, need meetings, WiFi hotels, flights preferred.
- 4 days trekking adventure from Pune to Kasol, low budget, want camping.

## Common Issues

- Missing ANTHROPIC_API_KEY: add it in .env.
- MySQL connection error: verify DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, DB_PORT.
- Email fails: use valid SMTP/app password in EMAIL_USER and EMAIL_PASS.
- CrewAI import error: install crewai in the active virtual environment.

## License

No license file is currently included in this repository.
