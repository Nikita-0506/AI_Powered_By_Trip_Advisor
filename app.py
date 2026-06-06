# =======================================================
# STREAMLIT CHATBOT UI — AI POWERED TRIP PLANNER
# =======================================================

import streamlit as st
import os

from AI_Powered_Trip_Advisor import (
    extract_trip_details,
    detect_vehicle_from_user_input,
    run_crewai,
    render_trip,
    save_trip,
    export_pdf,
    send_trip_email
)

# =======================================================
# PAGE CONFIG
# =======================================================

st.set_page_config(
    page_title="AI Trip Planner",
    page_icon="🌏",
    layout="wide"
)

# =======================================================
# SESSION STATE INIT
# =======================================================

defaults = {
    "chat": [],
    "email": "",
    "trip": None,
    "trip_text": None,
    "trip_id": None,
    "pdf_path": None,
    "saved_trips": {}
}

for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

# =======================================================
# SIDEBAR
# =======================================================

with st.sidebar:
    st.markdown("## 🌏 AI Trip Planner")
    st.caption("Your long-term AI travel assistant")

    st.session_state.email = st.text_input(
        "📧 Email Address",
        value=st.session_state.email,
        placeholder="yourname@email.com"
    )

    st.markdown("---")

    if st.button("🧹 Start New Trip"):
        st.session_state.chat = []
        st.session_state.trip = None
        st.session_state.trip_text = None
        st.session_state.trip_id = None
        st.session_state.pdf_path = None

        # ✅ Streamlit version–safe rerun
        if hasattr(st, "rerun"):
            st.rerun()
        else:
            st.experimental_rerun()

    st.markdown("---")
    st.markdown("### 📂 Saved Trips")

for tid, summary in st.session_state.saved_trips.items():
    if st.button(f"🧾 Trip {tid}", key=f"saved_trip_{tid}"):
        st.session_state.chat = []
        st.session_state.trip_text = summary

    st.markdown("---")
    st.caption("✔ Multi-trip planning\n✔ PDF & Email delivery\n✔ Azure + CrewAI powered")

# =======================================================
# HEADER
# =======================================================

st.markdown("## 🌏 Travel Planning Assistant")
st.caption("Describe your journey naturally. You can plan multiple trips in one session.")
st.markdown("---")

# =======================================================
# SHOW SAVED TRIP
# =======================================================

if st.session_state.trip_text and not st.session_state.chat:
    st.markdown("### 🧾 Saved Trip Itinerary")
    st.text_area(
        "Trip Summary",
        st.session_state.trip_text,
        height=450,
        label_visibility="collapsed"
    )

# =======================================================
# CHAT HISTORY
# =======================================================

for msg in st.session_state.chat:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# =======================================================
# USER INPUT
# =======================================================

user_query = st.chat_input("Describe your trip (example: Nagpur to Goa by train for 5 days)")

if user_query:
    if not st.session_state.email:
        st.error("Please enter your email in the sidebar before continuing.")
        st.stop()

    st.session_state.chat.append({"role": "user", "content": user_query})

    with st.chat_message("assistant"):
        extracted = extract_trip_details(user_query)
        extracted["user_selected_transport"] = detect_vehicle_from_user_input(user_query)

        st.markdown("### 📌 Trip Details Identified")
        st.markdown(
            f"""
- **Origin:** {extracted['origin_city']}
- **Destination:** {", ".join(extracted['destination_cities'])}
- **Departure Date:** {extracted['departure_date']}
- **Duration:** {extracted['num_days']} days
- **Purpose:** {extracted['trip_purpose']}
- **Transport:** {extracted['user_selected_transport']}
"""
        )

        trip = run_crewai(extracted)
        output_text = render_trip(trip)

        st.session_state.trip = trip
        st.session_state.trip_text = output_text

        st.markdown("### 🧾 Your AI-Generated Itinerary")
        st.text_area("Trip Summary", output_text, height=450, label_visibility="collapsed")

        st.markdown("---")

        # =======================================================
        # SAVE TRIP
        # =======================================================

        if st.button("💾 Save Trip"):
         trip_id = save_trip(st.session_state.email, trip)
         st.session_state.trip_id = trip_id
         st.session_state.saved_trips[trip_id] = output_text

         pdf_path = export_pdf(output_text, trip_id)
         st.session_state.pdf_path = pdf_path

         st.success(f"Trip saved successfully (Trip ID: {trip_id})")
         st.success("PDF generated successfully")

         # ✅ Force UI refresh so PDF options appear
         if hasattr(st, "rerun"):
            st.rerun()
         else:
            st.experimental_rerun()

        # =======================================================
        # PDF OPTIONS
        # =======================================================

        if st.session_state.pdf_path:
            st.markdown("### � PDF Options")

            col1, col2 = st.columns(2)

            with col1:
                with open(st.session_state.pdf_path, "rb") as f:
                    st.download_button(
                        "⬇️ Download PDF",
                        f,
                        file_name=os.path.basename(st.session_state.pdf_path),
                        mime="application/pdf"
                    )

            with col2:
                if st.button("📧 Send PDF via Email"):
                    send_trip_email(
                        st.session_state.email,
                        st.session_state.pdf_path
                    )
                    st.success("📨 PDF sent successfully to your email")

    st.session_state.chat.append({
        "role": "assistant",
        "content": "Your trip has been successfully planned. You can plan another trip anytime."
    })
