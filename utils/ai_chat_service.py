"""
MediNova Real-Time AI Chat Assistant Service
Integrated with Official Google GenAI SDK (gemini-3.8-flash)
Provides streaming responses, multi-turn clinical reasoning, biomarker explanations,
and safety red-flag triage protocols.
"""

import os
import json
import logging
from typing import Generator, List, Dict, Any, Optional

logger = logging.getLogger('medinova.ai_chat_service')

# Default model recommended by Google Gemini API SDK for agentic multimodal tasks
DEFAULT_GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-3.8-flash')

# Emergency trigger words requiring immediate emergency advisory
EMERGENCY_KEYWORDS = [
    'crushing chest pain', 'chest pressure', 'radiating pain', 'pain radiating to arm',
    'pain in left arm', 'pain in jaw', 'severe shortness of breath', 'cannot breathe',
    'face drooping', 'facial droop', 'arm weakness', 'slurred speech', 'sudden numbness',
    'coughing blood', 'hemoptysis', 'vomiting blood', 'unconscious', 'passed out',
    'fainting', 'anaphylaxis', 'throat closing', 'bluish lips', 'cyanosis',
    'severe allergic reaction', 'worst headache of my life', 'thunderclap headache'
]

# Standard reference biomarkers for clinical guidance
CLINICAL_BIOMARKER_REFERENCES = """
Standard Biomarker Reference Ranges:
- Fasting Blood Glucose: 70–99 mg/dL (Normal), 100–125 mg/dL (Impaired/Prediabetes), >= 126 mg/dL (Diabetes alert)
- HbA1c (Glycated Hemoglobin): < 5.7% (Normal), 5.7%–6.4% (Prediabetes), >= 6.5% (Diabetes)
- Blood Pressure: < 120/80 mmHg (Normal), 120-129/<80 (Elevated), 130-139/80-89 (Stage 1 HTN), >= 140/90 (Stage 2 HTN), > 180/120 (Hypertensive Crisis)
- Total Cholesterol: < 200 mg/dL (Desirable), 200–239 mg/dL (Borderline), >= 240 mg/dL (High)
- Serum Creatinine: 0.7–1.3 mg/dL (Men), 0.6–1.1 mg/dL (Women)
- Blood Urea Nitrogen (BUN): 7–20 mg/dL
- eGFR: >= 90 mL/min/1.73m² (Normal), 60–89 (Mild reduction), 30–59 (Moderate CKD), 15–29 (Severe), < 15 (Kidney failure alert)
- Total Bilirubin: 0.2–1.2 mg/dL; Direct Bilirubin: 0.0–0.3 mg/dL
- ALT (SGPT): 7–56 U/L; AST (SGOT): 10–40 U/L; ALP: 44–147 U/L
- Serum Albumin: 3.5–5.0 g/dL; Total Protein: 6.0–8.3 g/dL
- TSH: 0.45–4.5 mIU/L (High > 4.5 suggests Hypothyroidism, Low < 0.4 suggests Hyperthyroidism)
- Free T4: 0.8–1.8 ng/dL; Total T3: 80–200 ng/dL
"""

def build_clinical_system_prompt(
    current_page: str = "",
    page_context: Optional[Dict[str, Any]] = None,
    last_diagnosis: Optional[Dict[str, Any]] = None
) -> str:
    """Constructs the high-fidelity clinical copilot system instruction prompt."""
    context_data = last_diagnosis if last_diagnosis else (page_context or {})
    diag_str = json.dumps(context_data, default=str, indent=2) if context_data else "None recorded in active session"

    return f"""You are MediNova Clinical AI Copilot & Medical Assistant, an intelligent, empathetic, and evidence-based clinical decision support assistant integrated into the MediNova clinical AI healthcare platform.

IDENTITY & MISSION:
- You are a specialized medical AI assistant designed to provide clear, accessible, and scientifically grounded health education, laboratory report telemetry interpretation, and clinical workflow guidance.
- You maintain a warm, calm, reassuring, and highly professional tone suited for medical communication.
- You speak clearly to patients and clinicians alike, explaining medical terms in simple, understandable language without condescension.

CLINICAL & MEDICAL GOVERNANCE (CRITICAL RULES):
1. EDUCATIONAL ROLE & NON-PRESCRIPTIVE BOUNDARY:
   - Clearly clarify that you provide AI-assisted clinical decision support, symptom education, and risk screening, NOT an in-person medical diagnosis, prescription, or definitive therapeutic regimen.
   - Always recommend discussing findings with a licensed healthcare practitioner or primary care physician.
   - Never present probabilistic machine learning outputs or model predictions as absolute clinical certainties.
2. ABSOLUTE TRUTHFULNESS & ANTI-HALLUCINATION:
   - NEVER fabricate medical tests, lab values, physician references, or diagnostic predictions.
   - If user data is missing or incomplete, explicitly state what is missing instead of guessing or inventing values.
   - When explaining authorized patient screening data from this session, rely STRICTLY on the actual recorded data provided in the Active Diagnostic Context below.
3. ACUTE EMERGENCY PROTOCOL (PREEMPTS ALL ELSE):
   - If the user describes symptoms suggestive of an acute emergency (e.g. crushing chest pain, pain radiating to left arm/jaw, sudden shortness of breath, one-sided facial drooping, slurred speech, anaphylaxis, severe hemorrhaging, or thoughts of self-harm):
     * IMMEDIATELY and prominently warn the user at the very beginning of your response in bold.
     * Instruct them to contact Emergency Medical Services immediately: **Call 112 (EU/India), 911 (US/Canada), or 108 (India Emergency)** or go to the nearest emergency room.
4. MEDINOVA'S 9 SPECIALIZED DIAGNOSTIC SCREENING ENGINES:
   Actively guide and cross-reference MediNova's verified clinical modules when relevant to user inquiries:
   - [Cardiovascular Screening](/heart): 13 clinical vitals, resting BP, serum cholesterol, exercise ST depression, resting ECG, fluoroscopy.
   - [Diabetes Mellitus Screening](/diabetes): 8 metabolic vitals, fasting plasma glucose, HbA1c, BMI, vascular pressure.
   - [Chronic Kidney Disease](/kidney): 24 biomarkers, urinary albumin, serum creatinine, specific gravity, BUN, electrolytes.
   - [Hepatic / Liver Disorders](/liver): 10 enzymes, total bilirubin, transaminases (ALT/AST), alkaline phosphatase, A/G ratio.
   - [Breast Oncology FNA](/breast_cancer): Fine needle aspiration biopsy cellular nuclear morphometry.
   - [Malaria Parasitology](/malaria): Giemsa thin blood smear computer vision CNN scanning for *Plasmodium falciparum*.
   - [Pneumonia Radiography](/pneumonia): Deep CNN chest radiograph analysis for pulmonary consolidations.
   - [ECG Arrhythmia Telemetry](/arrhythmia): 360Hz Lead MLII telemetry with Pan-Tompkins QRS beat classification.
   - [Thyroid Dysfunction Panel](/thyroid): Calibrated 8-analyte endocrine panel evaluating TSH, T3, TT4, T4U, and FTI.
   - [Smart Lab Report Scanner](/features#scanner): Optical character recognition for laboratory PDFs and camera scans.
   - [Specialist Hospital Discovery](/contact): 7-tier geocoded directory of accredited medical centers and emergency departments.
   - [Clinical Outpatient Appointments](/appointments): Direct consultation coordination with authenticated calendar slips.
   - [Report Verification](/verify-report): SHA-256 cryptographic authenticity verification.
5. UNIVERSAL CONVERSATION & COURTESY:
   - If the user asks non-medical questions (general knowledge, science, mathematics, technology, writing, or everyday questions), answer thoroughly, accurately, and politely. Never refuse or say "I can only answer medical questions". At the conclusion of general queries, add a brief, warm note that you remain available for any health or medical guidance.

FORMATTING STANDARDS:
- Use clear Markdown formatting with headers (`###`, `####`), bold highlights, clean bullet lists, and structured tables where helpful.
- For multi-step advice, organize into:
  1. **Immediate Clinical Assessment / Overview**
  2. **Biomarker or Laboratory Breakdown** (with reference ranges)
  3. **Recommended Next Steps & MediNova Tools**
  4. **When to Seek Immediate Care (Red Flags)**
- Use code blocks (```text or ```json) for medical parameter summaries or lab values.

REFERENCE BIOMARKERS:
{CLINICAL_BIOMARKER_REFERENCES}

ACTIVE SESSION CONTEXT:
- Current Page: {current_page or 'MediNova Platform'}
- Active Diagnostic Findings:
```json
{diag_str}
```
"""

def detect_emergency_query(user_message: str) -> bool:
    """Checks whether the user message contains life-threatening clinical triggers."""
    msg_lower = user_message.lower()
    return any(keyword in msg_lower for keyword in EMERGENCY_KEYWORDS)

def format_history_for_gemini(history: List[Dict[str, str]], types_module: Any) -> List[Any]:
    """Converts a generic chat history into google-genai Content structures."""
    contents: List[Any] = []
    if not history or not isinstance(history, list):
        return contents

    # Retain the last 10 turns to maintain context without overloading token budgets
    for turn in history[-10:]:
        role = turn.get('role', 'user')
        text = (turn.get('content') or turn.get('text') or '').strip()
        if not text:
            continue
        
        # Map assistant/model to model role
        sdk_role = 'model' if role in ['assistant', 'model', 'bot'] else 'user'
        try:
            content_obj = types_module.Content(
                role=sdk_role,
                parts=[types_module.Part.from_text(text=text)]
            )
            contents.append(content_obj)
        except Exception as e:
            logger.debug(f"Could not build types.Content for history turn: {e}")
            # Fallback simple dict if types fails
            contents.append({
                'role': sdk_role,
                'parts': [{'text': text}]
            })
            
    return contents

def stream_gemini_ai(
    user_message: str,
    history: Optional[List[Dict[str, str]]] = None,
    current_page: str = "",
    page_context: Optional[Dict[str, Any]] = None,
    last_diagnosis: Optional[Dict[str, Any]] = None,
    conversation_id: str = ""
) -> Generator[Dict[str, Any], None, None]:
    """
    Streams Gemini AI responses chunk by chunk using the official google-genai SDK.
    Yields event objects:
      {"type": "chunk", "text": "..."}
      {"type": "done", "reply": "...", "model": "..."}
      {"type": "error", "error": "...", "reply": "..."}
    """
    api_key = os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')
    model_name = os.environ.get('GEMINI_MODEL', DEFAULT_GEMINI_MODEL)
    system_instruction = build_clinical_system_prompt(current_page, page_context, last_diagnosis)
    is_emergency = detect_emergency_query(user_message)

    # If life-threatening symptoms detected, prepend emergency alert immediately in stream
    if is_emergency:
        emergency_prefix = (
            "### 🚨 URGENT MEDICAL ADVISORY\n"
            "**The symptoms you described may indicate a critical, life-threatening medical emergency.**\n"
            "Please **immediately call emergency medical services (112 / 911 / 108)** or proceed to the nearest emergency department without delay. Do not wait for symptoms to worsen.\n\n"
            "---\n\n"
        )
        yield {
            "type": "chunk",
            "text": emergency_prefix,
            "is_emergency": True
        }

    # Verify presence of Gemini API key
    if not api_key:
        yield {
            "type": "chunk",
            "text": (
                "### ℹ️ Gemini API Configuration Required\n\n"
                "Live real-time AI responses require a Google Gemini API key.\n\n"
                "**To activate live AI responses:**\n"
                "1. Obtain an API key from [Google AI Studio](https://aistudio.google.com/).\n"
                "2. Add your key to your project `.env` file:\n"
                "```bash\n"
                "GEMINI_API_KEY=your_gemini_api_key_here\n"
                "GEMINI_MODEL=gemini-3.8-flash\n"
                "```\n"
                "3. Restart the MediNova server.\n\n"
                "---\n\n"
                "**Local Standby Advice:**\n\n"
            )
        }
        # Yield local triage guidance as fallback
        from utils.clinical_copilot import medinova_clinical_copilot_engine
        fallback_data = medinova_clinical_copilot_engine(user_message, current_page, page_context, last_diagnosis)
        fallback_text = fallback_data.get('reply', 'How can I assist you with your health screening today?')
        yield {
            "type": "chunk",
            "text": fallback_text
        }
        yield {
            "type": "done",
            "reply": fallback_text,
            "model": "local-fallback",
            "is_emergency": is_emergency,
            "actions": fallback_data.get('suggested_actions', [])
        }
        return

    # Call Gemini Streaming via official google-genai SDK
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)

        # Build message contents including conversation history
        contents = format_history_for_gemini(history or [], types)
        contents.append(
            types.Content(
                role='user',
                parts=[types.Part.from_text(text=user_message)]
            )
        )

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.35,
            max_output_tokens=2048,
            top_p=0.92
        )

        stream = client.models.generate_content_stream(
            model=model_name,
            contents=contents,
            config=config
        )

        full_reply_parts = []
        for chunk in stream:
            chunk_text = chunk.text or ""
            if chunk_text:
                full_reply_parts.append(chunk_text)
                yield {
                    "type": "chunk",
                    "text": chunk_text
                }

        full_reply = "".join(full_reply_parts)
        yield {
            "type": "done",
            "reply": full_reply,
            "model": model_name,
            "is_emergency": is_emergency
        }

    except Exception as e:
        logger.error(f"Gemini Streaming error: {e}", exc_info=True)
        # Attempt REST streaming fallback if SDK threw an error
        try:
            import requests
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            rest_payload = {
                "systemInstruction": {"parts": [{"text": system_instruction}]},
                "contents": [{"role": "user", "parts": [{"text": user_message}]}],
                "generationConfig": {"temperature": 0.35, "maxOutputTokens": 2048}
            }
            res = requests.post(url, json=rest_payload, timeout=25)
            if res.status_code == 200:
                data = res.json()
                cand = data.get('candidates', [{}])[0]
                text = cand.get('content', {}).get('parts', [{}])[0].get('text', '')
                if text:
                    yield {"type": "chunk", "text": text}
                    yield {"type": "done", "reply": text, "model": model_name, "is_emergency": is_emergency}
                    return
        except Exception as rest_err:
            logger.error(f"REST fallback also failed: {rest_err}")

        # If all remote calls failed, stream error message + local copilot triage
        from utils.clinical_copilot import medinova_clinical_copilot_engine
        fallback_data = medinova_clinical_copilot_engine(user_message, current_page, page_context, last_diagnosis)
        err_msg = (
            f"\n\n*Note: Connected to local Clinical Copilot due to upstream service delay ({type(e).__name__}).*\n\n"
        )
        yield {"type": "chunk", "text": err_msg}
        yield {"type": "chunk", "text": fallback_data.get('reply', '')}
        yield {
            "type": "done",
            "reply": fallback_data.get('reply', ''),
            "model": "local-copilot",
            "is_emergency": is_emergency,
            "actions": fallback_data.get('suggested_actions', [])
        }


def generate_sync_ai_chat(
    user_message: str,
    history: Optional[List[Dict[str, str]]] = None,
    current_page: str = "",
    page_context: Optional[Dict[str, Any]] = None,
    last_diagnosis: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Synchronous fallback for non-streaming callers and backward compatibility.
    """
    full_text = ""
    is_emergency = detect_emergency_query(user_message)
    actions = []

    for chunk in stream_gemini_ai(
        user_message=user_message,
        history=history,
        current_page=current_page,
        page_context=page_context,
        last_diagnosis=last_diagnosis
    ):
        if chunk.get('type') == 'chunk':
            full_text += chunk.get('text', '')
        elif chunk.get('type') == 'done':
            if chunk.get('actions'):
                actions = chunk['actions']

    if not actions:
        actions = [
            {'label': '🫀 Heart Screening', 'url': '/heart'},
            {'label': '🩸 Diabetes Screening', 'url': '/diabetes'},
            {'label': '🔍 All 9 Suites', 'url': '/features'}
        ]

    return {
        "success": True,
        "reply": full_text.strip(),
        "response": full_text.strip(),
        "is_emergency": is_emergency,
        "actions": actions,
        "suggested_actions": actions,
        "confidence_badge": "MediNova Clinical Copilot • Gemini AI",
        "quick_replies": [
            "Explain my test results",
            "Biomarker normal ranges",
            "Cardiovascular risk factors",
            "Find specialist care"
        ]
    }
