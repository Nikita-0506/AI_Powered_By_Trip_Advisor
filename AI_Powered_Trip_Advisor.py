# =======================================================
# 🌏 AI POWERED TRAIN TRIP PLANNER
# =======================================================

import os
import json
import re
import urllib.error
import urllib.request
import yagmail

from datetime import datetime, timedelta
from dotenv import load_dotenv

import mysql.connector
from mysql.connector import Error

from crewai import Agent, Task, Crew, Process

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication

# =======================================================
# LOAD ENV  ✅ (FIXED)
# =======================================================

load_dotenv()

ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
ANTHROPIC_VERSION = os.getenv("ANTHROPIC_VERSION", "2023-06-01")

EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_PASS = os.getenv("EMAIL_PASS")

# =======================================================
# CrewAI ↔ Anthropic Compatibility  
# =======================================================

os.environ["ANTHROPIC_API_KEY"] = ANTHROPIC_KEY or ""
os.environ["ANTHROPIC_VERSION"] = ANTHROPIC_VERSION

# =======================================================
# DATABASE CONFIG
# =======================================================

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME", "travel_ai"),
    "port": int(os.getenv("DB_PORT", 3306)),
}

# =======================================================
# DATABASE
# =======================================================

def db_conn():
    return mysql.connector.connect(**DB_CONFIG)

def save_trip(email, trip_json):
    conn = db_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO trips (email, trip_json, created_at) VALUES (%s,%s,%s)",
        (email, json.dumps(trip_json), datetime.now())
    )
    conn.commit()
    tid = cur.lastrowid
    cur.close()
    conn.close()
    return tid

# =======================================================
# ANTHROPIC CLIENT 
# =======================================================

def _require_anthropic_config():
    if not ANTHROPIC_KEY:
        raise ValueError("ANTHROPIC_API_KEY is not set in the environment.")
    if not ANTHROPIC_MODEL:
        raise ValueError("ANTHROPIC_MODEL is not set in the environment.")


def _anthropic_messages(prompt: str, *, system: str | None = None, max_tokens: int = 1024) -> str:
    _require_anthropic_config()

    payload = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        payload["system"] = system

    request = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": ANTHROPIC_KEY,
            "anthropic-version": ANTHROPIC_VERSION,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Anthropic request failed: {exc.code} {error_body}") from exc

    text = "".join(
        block.get("text", "")
        for block in response_data.get("content", [])
        if block.get("type") == "text"
    ).strip()

    if not text:
        raise ValueError("Anthropic returned an empty response")

    return text


def _parse_json_payload(text: str, source: str) -> dict:
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError(f"{source} returned empty text")

    # Handle markdown fenced blocks if the model wraps JSON in ```json ... ```.
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for idx, char in enumerate(cleaned):
        if char not in "[{":
            continue
        try:
            parsed, _ = decoder.raw_decode(cleaned[idx:])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    preview = cleaned[:200].replace("\n", " ")
    raise ValueError(f"{source} did not return valid JSON. Preview: {preview}")

# =======================================================
# STRICT JSON EXTRACTION
# =======================================================

def extract_trip_details(user_query):
    prompt = f"""
Extract travel info and RETURN JSON ONLY.

Fields:
origin_city
destination_cities (array, include return if mentioned)
departure_date (YYYY-MM-DD, default 2025-12-20)
num_days
trip_purpose
budget_level

User input:
{user_query}
"""
    response_text = _anthropic_messages(
        prompt,
        system="You extract travel details and return valid JSON only.",
        max_tokens=1024,
    )
    return _parse_json_payload(response_text, "Anthropic extraction")

# =======================================================
# CREWAI AGENTS (JSON ONLY)
# =======================================================

def build_agents(model):
    return [
        Agent(
            role="Route Planner",
           goal="Plan routes using the transport mentioned by the user",
            backstory="Expert in Indian Railways routes and long-distance train travel.",
            llm=model,
            verbose=False,
        ),
        Agent(
            role="Itinerary Planner",
            goal="Create a realistic day-wise itinerary",
            backstory="Specialist in planning structured daily travel schedules.",
            llm=model,
            verbose=False,
        ),
        Agent(
            role="Budget Planner",
            goal="Estimate travel budget accurately",
            backstory="Experienced in estimating budget ranges for Indian trips.",
            llm=model,
            verbose=False,
        ),
        Agent(
            role="Places Expert",
            goal="List must-visit places for the destination",
            backstory="Tourism expert with knowledge of popular attractions.",
            llm=model,
            verbose=False,
        ),
        Agent(
            role="Food & Stay Expert",
            goal="Suggest food and stay areas",
            backstory="Hospitality expert aware of regional food and accommodation.",
            llm=model,
            verbose=False,
        ),
        Agent(
            role="Safety Expert",
            goal="Provide safety guidance for travelers",
            backstory="Travel safety advisor focused on family and group trips.",
            llm=model,
            verbose=False,
        ),
        Agent(
            role="JSON Formatter",
            goal="Return STRICT JSON only",
            backstory="Responsible for producing machine-readable structured JSON only.",
            llm=model,
            verbose=False,
        ),
    ]

def build_tasks(agents, extracted):
    return [
        Task(
    description=f"""
Create COMPLETE trip plan.

Use transport strictly based on user input.
If user mentions train, use train.
If user mentions flight, use flight.
If user mentions car or road trip, use car.
If user mentions bus, use bus.
If user mentions bike or motorcycle, use bike.
If multiple transports are mentioned, choose the most suitable one.

MULTI-CITY + RETURN JOURNEY.
RETURN STRICT JSON ONLY.
DO NOT FORMAT TEXT.

Use this structure EXACTLY:

{{
 "route": "",
 "origin_city": "",
 "destination_city": "",
 "trip_purpose": "",
 "start_date": "",
 "end_date": "",
 "trip_days": 0,
 "transport": "",
 "budget_level": "",
 "day_wise_plan": [
   {{
     "day": 1,
     "title": "",
     "points": []
   }}
 ],
 "budget": {{
   "train": "",
   "hotel": "",
   "food": "",
   "misc": "",
   "total": ""
 }},
 "must_visit": [],
 "foods": [],
 "stay_areas": [],
 "safety_tips": []
}}

User-selected transport (MANDATORY):
{extracted.get("user_selected_transport")}

The value of "transport" in the JSON MUST exactly match the user-selected transport above.
Do NOT add other vehicles.
Do NOT list multiple transports.

Trip input:
{json.dumps(extracted)}
""",
    agent=agents[-1],
    expected_output="A single valid JSON object strictly following the provided schema. No text outside JSON."
)

    ]

def run_crewai(extracted):
    model = f"anthropic/{ANTHROPIC_MODEL}"
    agents = build_agents(model)
    tasks = build_tasks(agents, extracted)
    crew = Crew(agents=agents, tasks=tasks, process=Process.sequential)

    result = crew.kickoff()

    # ✅ FIX: extract text from CrewOutput
    if hasattr(result, "raw") and result.raw:
        return _parse_json_payload(result.raw, "CrewAI raw output")

    if hasattr(result, "final_output") and result.final_output:
        return _parse_json_payload(result.final_output, "CrewAI final output")

    # Fallback safety
    raise ValueError("CrewAI did not return valid JSON output")


# =======================================================
# LOCKED FORMAT OUTPUT (CONSOLE + PDF)
# =======================================================

def render_trip(trip):
    lines = []

    lines += [
        "========================================",
        "         AI Powered Trip Summary",
        "======================================== \n",
        f"Route        : {trip['route']}",
        f"Trip Purpose : {trip['trip_purpose']}",
        f"Start Date   : {trip['start_date']}",
        f"End Date     : {trip['end_date']}",
        f"Trip Length  : {trip['trip_days']} days \n",
        "=======================================",
        "Human-Friendly Trip Summary",
        "======================================= \n",
        f"This is a {trip['trip_days']}-day {trip['trip_purpose']} trip from "
        f"{trip['origin_city']} to {trip['destination_city']}.",
        f"Travel dates: {trip['start_date']} to {trip['end_date']}.",
        f"Preferred transport(s): {trip['transport']}, approx. budget: {trip['budget_level']}.\n",
        "Below is a detailed day-wise itinerary and suggestions created by the AI planner.\n",
        "======================================= \n",
    ]

    for d in trip["day_wise_plan"]:
        lines.append(f"Day {d['day']}: {d['title']}")
        for p in d["points"]:
            lines.append(f"- {p}")
        lines.append("------------------------------------------------------\n")
        
    lines += [
        "------------------------------------------------------",
        "Budget Estimate (Mid Budget – Family)\n",
        f"Train (Round Trip): {trip['budget']['train']}",
        f"Hotel (3-star family hotel): {trip['budget']['hotel']}",
        f"Food & Local Travel: {trip['budget']['food']}",
        f"Sightseeing & Misc: {trip['budget']['misc']}\n",
        f"Estimated Total: {trip['budget']['total']}",
        "--------------------------------------------------- \n",
        "Must-Visit Places (Route & Destination Only):",
    ]

    for m in trip["must_visit"]:
        lines.append(f"- {m}")

    lines += [" ------------------------------------------------------------------------------",
              "Famous Foods:"]
    for f in trip["foods"]:
        lines.append(f"- {f}")

    lines += [" ------------------------------------------------------------------------",
              "Recommended Stay Areas:"]
    for s in trip["stay_areas"]:
        lines.append(f"- {s}")

    lines += [" ------------------------------------------------------------------------",
              "Safety Tips:"]
    for tip in trip["safety_tips"]:
        lines.append(f"- {tip}")

    lines += " ==========================================================================",
    return "\n".join(lines)

# =======================================================
# PDF
# =======================================================

def export_pdf(text, trip_id):
    os.makedirs("C:/AI_Trips", exist_ok=True)
    path = f"C:/AI_Trips/Trip_{trip_id}.pdf"
    c = canvas.Canvas(path, pagesize=A4)
    y = 800
    for line in text.split("\n"):
        c.drawString(40, y, line[:110])
        y -= 14
        if y < 40:
            c.showPage()
            y = 800
    c.save()
    return path

# =======================================================
# PDF EXPORT (PRODUCTION SAFE)
# =======================================================

def export_pdf(text, trip_id):
    os.makedirs("C:/AI_Trips", exist_ok=True)
    path = f"C:/AI_Trips/Trip_{trip_id}.pdf"

    c = canvas.Canvas(path, pagesize=A4)
    width, height = A4
    y = height - 50

    for line in text.split("\n"):
        c.drawString(40, y, line[:110])
        y -= 14
        if y < 40:
            c.showPage()
            y = height - 50

    c.save()
    return path


# =======================================================
# EMAIL SENDER (PROFESSIONAL BODY)
# =======================================================

def send_trip_email(to_email: str, pdf_path: str):
    if not EMAIL_USER or not EMAIL_PASS:
        return False

    try:
        yag = yagmail.SMTP(EMAIL_USER, EMAIL_PASS)

        subject = "Your AI-Planned Travel Itinerary (PDF Attached)"

        body = [
            "Dear Traveler,\n\n"
            "We are pleased to share your personalized travel itinerary, "
            "carefully planned using our AI-Powered Trip Planner.\n\n"
            "The attached PDF includes:\n"
            "• Complete route and travel details\n"
            "• Day-wise itinerary\n"
            "• Budget estimation\n"
            "• Places to visit, food suggestions, and safety tips\n\n"
            "We hope this plan helps you enjoy a smooth and memorable journey.\n\n"
            "If you have any further requirements or modifications, "
            "please feel free to reach out.\n\n"
            "Warm regards,\n"
            "AI Powered Trip Planner Team"
        ]

        yag.send(
            to=to_email,
            subject=subject,
            contents=body,
            attachments=pdf_path
        )

        return True

    except Exception:
        return False

# =======================================================
# Transport
# =======================================================

def detect_vehicle_from_user_input(text: str) -> str:
    t = text.lower()

    known_transports = [
        "train",
        "flight",
        "plane",
        "air",
        "car",
        "jeep",
        "bus",
        "bike",
        "motorcycle",
        "cab",
        "taxi",
        "suv",
        "road trip"
    ]

    for vehicle in known_transports:
        if vehicle in t:
            # normalize only small cases
            if vehicle in ["plane", "air"]:
                return "flight"
            if vehicle in ["cab", "taxi"]:
                return "cab"
            return vehicle

    return "train"  # default fallback

# =======================================================
# MAIN
# =======================================================

def main():
    print("\n=======================================================")
    print("🌏 Welcome to ✈ AI Powered Trip Advisor 🌏")
    print("=======================================================\n")

    print("📧 Enter your email: ", end="")
    email = input().strip()

    print("--------------------------------------------------------------------")

    print("\n✍️  Describe your trip :")
    user_query = input().strip()

    print("--------------------------------------------------------------------")

    print("\n🔍 Understanding your trip details with Anthropic AI...")
    extracted = extract_trip_details(user_query)
    extracted["user_selected_transport"] = detect_vehicle_from_user_input(user_query)

    print(f"   ▸ Origin City     : {extracted['origin_city']}")
    print(f"   ▸ Destination City: {', '.join(extracted['destination_cities'])}")
    print(f"   ▸ Departure Date  : {extracted['departure_date']}")
    print(f"   ▸ Trip Days       : {extracted['num_days']}")
    print(f"   ▸ Trip Purpose    : {extracted['trip_purpose']}")
    print(f"   ▸ Transport       : {extracted['user_selected_transport']} \n")

    print("--------------------------------------------------------------------\n")
    print("🧠 Running AI agents to plan your trip...\n")

    trip = run_crewai(extracted)

    output = render_trip(trip)
    print(output)

    # ------------------ PDF & EMAIL ------------------
    trip_id = save_trip(email, trip)
    pdf = export_pdf(output, trip_id)
    email_sent = send_trip_email(email, pdf)

    # =======================================================
    # FINAL USER OUTPUT (LOCKED FORMAT)
    # =======================================================

    print("========================================")
    print("Trip successfully created!")
    print(f"Trip ID: {trip_id}")
    print("--------------------------------------------------------------------\n")

    print("PDF ready for download:")
    print(pdf, "\n")

    print("✅ PDF created successfully")
    print("Your AI-Planned Travel Itinerary (PDF Attached)")
    print("--------------------------------------------------------------------\n")

    print(f"Email sent to: {email}")

    if email_sent:
        print("✅ Email sent successfully\n")
    else:
        print("⚠️ Email could not be sent\n")

    print("========================================")

    # ✅ PAUSE AT END (PowerShell safe)
    input("\n--- Press ENTER to exit ---\n")


if __name__ == "__main__":
    main()
