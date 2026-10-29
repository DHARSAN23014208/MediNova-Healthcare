"""
MediNova Calendar Integration Service
=====================================
Constructs calendar integration URLs (Google Calendar) and RFC 5545 compliant
iCalendar (.ics) files for patient consultations.
Escapes all user-supplied text properties to prevent calendar property injection.
"""

import datetime
import urllib.parse
from typing import Dict, Any, Tuple


def parse_appointment_datetimes(preferred_date: str, preferred_time_slot: str) -> Tuple[datetime.datetime, datetime.datetime]:
    """Parse date and time slot strings into UTC datetime objects for start and end."""
    time_map = {
        "morning": (9, 0, 10, 0),
        "afternoon": (14, 0, 15, 0),
        "evening": (17, 0, 18, 0)
    }

    try:
        dt_base = datetime.datetime.strptime(preferred_date.strip(), "%Y-%m-%d")
    except (ValueError, AttributeError):
        dt_base = datetime.datetime.now() + datetime.timedelta(days=1)

    slot_key = preferred_time_slot.strip().lower()
    start_h, start_m, end_h, end_m = time_map.get(slot_key, (10, 0, 11, 0))

    dt_start = dt_base.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
    dt_end = dt_base.replace(hour=end_h, minute=end_m, second=0, microsecond=0)
    return dt_start, dt_end


def escape_rfc5545_text(val: Any) -> str:
    """
    Escapes text values according to RFC 5545 Section 3.3.11.
    Backslashes, semicolons, commas, and newlines must be safely escaped.
    Prevents calendar property injection (CRLF attacks).
    """
    if val is None:
        return ""
    s = str(val)
    # 1. Backslashes first
    s = s.replace("\\", "\\\\")
    # 2. Semicolons and commas
    s = s.replace(";", "\\;")
    s = s.replace(",", "\\,")
    # 3. Newlines
    s = s.replace("\r\n", "\\n").replace("\r", "\\n").replace("\n", "\\n")
    return s


def generate_google_calendar_url(appointment: Dict[str, Any]) -> str:
    """Generate a direct-add Google Calendar web event URL."""
    dt_start, dt_end = parse_appointment_datetimes(
        appointment.get("preferred_date", ""),
        appointment.get("preferred_time_slot", "")
    )

    fmt = "%Y%m%dT%H%M%SZ"
    dates_param = f"{dt_start.strftime(fmt)}/{dt_end.strftime(fmt)}"

    ref_id = appointment.get("reference_id", "APT-EVENT")
    cond_name = appointment.get("condition_name", "Consultation")
    hosp_name = appointment.get("hospital_name", "Medical Centre")
    address = appointment.get("hospital_address", hosp_name)
    mode = "In-Person Consultation" if appointment.get("consultation_mode") == "in_person" else "Telemedicine Consultation"

    title = f"MediNova Consultation: {cond_name} - {hosp_name}"
    description = (
        f"MediNova Medical Appointment\n"
        f"Reference ID: {ref_id}\n"
        f"Hospital: {hosp_name}\n"
        f"Mode: {mode}\n"
        f"Clinical Status: {appointment.get('status')}\n"
        f"Note: Appointment coordinated via MediNova Clinical Care Network."
    )
    location = address

    params = {
        "action": "TEMPLATE",
        "text": title,
        "dates": dates_param,
        "details": description,
        "location": location
    }
    return f"https://calendar.google.com/calendar/render?{urllib.parse.urlencode(params)}"


def generate_ics_content(appointment: Dict[str, Any]) -> str:
    """
    Generate RFC 5545 compliant .ics file string.
    Strictly escapes all dynamic property values to prevent parameter injection.
    """
    dt_start, dt_end = parse_appointment_datetimes(
        appointment.get("preferred_date", ""),
        appointment.get("preferred_time_slot", "")
    )

    fmt = "%Y%m%dT%H%M%S"
    dt_stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ref_id = escape_rfc5545_text(appointment.get("reference_id", "APT-EVENT"))
    cond_name = escape_rfc5545_text(appointment.get("condition_name", "Specialist Consultation"))
    hosp_name = escape_rfc5545_text(appointment.get("hospital_name", "Medical Centre"))
    address = escape_rfc5545_text(appointment.get("hospital_address", hosp_name))
    patient_name = escape_rfc5545_text(appointment.get("patient_name", "Patient"))
    mode = "In-Person Consultation" if appointment.get("consultation_mode") == "in_person" else "Telemedicine Consultation"
    status_str = escape_rfc5545_text(appointment.get("status", "Confirmed"))

    description = (
        f"MediNova Medical Appointment\\n"
        f"Reference ID: {ref_id}\\n"
        f"Patient: {patient_name}\\n"
        f"Condition: {cond_name}\\n"
        f"Hospital: {hosp_name}\\n"
        f"Mode: {mode}\\n"
        f"Status: {status_str}\\n"
        f"Note: Appointment requested through MediNova Clinical Discovery."
    )

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//MediNova Clinical AI//Appointment System 4.0//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{ref_id}@medinova.ai",
        f"DTSTAMP:{dt_stamp}",
        f"DTSTART:{dt_start.strftime(fmt)}",
        f"DTEND:{dt_end.strftime(fmt)}",
        f"SUMMARY:MediNova Consultation: {cond_name} - {hosp_name}",
        f"DESCRIPTION:{description}",
        f"LOCATION:{address}",
        "STATUS:TENTATIVE",
        "TRANSP:OPAQUE",
        "END:VEVENT",
        "END:VCALENDAR"
    ]
    return "\r\n".join(ics_lines)
