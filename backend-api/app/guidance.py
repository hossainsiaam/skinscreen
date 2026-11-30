"""
What the app tells the user after a scan.

Rules from the report:
  * Every result carries a disclaimer: it is a screening result, not a diagnosis (2.1.2, 2.1.3).
  * No treatment or medicine advice (2.1.3, stakeholder feedback in 1.5).
  * High-risk symptoms trigger an alert to see a doctor (requirement 4).
  * Low confidence is shown as "inconclusive" and sends the user to a doctor.
  * The class list comes from the model (Dermatitis, Normal Skin, Psoriasis, plus
    "Other Disease" from the open-set rule). A new class only needs an entry in
    CONDITIONS, with no app update (section 2.3.4).

The texts live on the server on purpose: you can fix wording or add a class
without releasing a new app version.
"""

from __future__ import annotations

DISCLAIMER = (
    "This is an AI screening result, not a medical diagnosis. It can be wrong. "
    "Please consult a qualified doctor or dermatologist before starting any treatment."
)

RED_FLAGS = [
    {"id": "spreading_fast", "label": "The rash is spreading quickly"},
    {"id": "fever", "label": "Fever, chills or feeling very unwell"},
    {"id": "infection_signs", "label": "Pus, yellow crusts, oozing or warm swollen skin"},
    {"id": "large_area", "label": "It covers a large part of the body"},
    {"id": "severe_pain", "label": "Severe pain, burning or swelling"},
    {"id": "blisters_peeling", "label": "Blisters or skin peeling off in sheets"},
    {"id": "sensitive_area", "label": "It affects the eyes, mouth or genitals"},
    {"id": "joint_pain", "label": "Painful or swollen joints"},
]
RED_FLAG_IDS = {f["id"] for f in RED_FLAGS}

BODY_SITES = ["Scalp", "Face", "Neck", "Chest", "Back", "Abdomen", "Arm", "Elbow", "Hand",
              "Leg", "Knee", "Foot", "Other"]

CONDITIONS = {
    "dermatitis": {
        "title": "Signs similar to dermatitis",
        "what_it_is": (
            "Dermatitis (eczema) is inflammation of the skin. It often looks red or darker than the "
            "surrounding skin, feels itchy, and can be dry, cracked or weepy. It is common and not contagious."
        ),
        "next_steps": [
            "Show this result to a doctor or dermatologist to confirm it.",
            "Try not to scratch the area.",
            "Note anything that seems to make it worse, such as a soap, detergent, cream or fabric.",
        ],
        "see_doctor_if": [
            "it does not improve within 2 weeks",
            "it becomes painful, oozes or forms yellow crusts",
            "it keeps you awake at night",
        ],
    },
    "psoriasis": {
        "title": "Signs similar to psoriasis",
        "what_it_is": (
            "Psoriasis is a long-term condition where skin cells build up too fast. It often shows as raised, "
            "thick patches with silvery or white scales, commonly on the elbows, knees, scalp or lower back. "
            "It is not contagious."
        ),
        "next_steps": [
            "Show this result to a doctor or dermatologist to confirm it.",
            "Psoriasis can be managed well with the right care, so an early visit helps.",
            "Do not pick or scratch off the scales.",
        ],
        "see_doctor_if": [
            "patches spread or cover a large area",
            "your joints become painful or swollen",
            "the skin cracks or bleeds",
        ],
    },
    "normal": {
        "title": "Looks like normal skin",
        "what_it_is": (
            "The model did not find the patterns it has learned for dermatitis or psoriasis. "
            "The photo looks most like the normal skin photos it was trained on."
        ),
        "next_steps": [
            "If you still have itching, pain or a rash, consult a doctor. The app can miss conditions.",
            "Scan again if the skin changes.",
        ],
        "see_doctor_if": ["you have itching, pain or a rash that does not go away"],
    },
    "other": {
        "title": "Possibly a different skin condition",
        "what_it_is": (
            "This photo shows skin, but it looks different from all the dermatitis, psoriasis and "
            "normal skin photos the model learned from. It may be another skin condition that this "
            "app cannot identify."
        ),
        "next_steps": ["Please consult a doctor or dermatologist for a proper check."],
        "see_doctor_if": ["you are worried about the skin change"],
    },
}

INCONCLUSIVE = {
    "title": "Result not clear",
    "what_it_is": (
        "The model is not confident about this photo. It may show a different skin condition, "
        "or the photo may not show the area clearly."
    ),
    "next_steps": [
        "Try again with a sharper, well-lit photo where the affected skin fills the frame.",
        "If the result is still unclear, please consult a doctor.",
    ],
    "see_doctor_if": ["you have any symptoms that worry you"],
}


def condition_key(class_name: str) -> str:
    n = class_name.lower()
    if "derm" in n or "eczema" in n:
        return "dermatitis"
    if "psor" in n:
        return "psoriasis"
    if "normal" in n or "healthy" in n:
        return "normal"
    return "other"


def build_result_text(predicted_class: str, confidence: float, red_flags: list[str], threshold: float) -> dict:
    """threshold = the model's min_confidence (gate.pkl), unless UNCERTAIN_THRESHOLD is set."""
    key = condition_key(predicted_class)
    # "Other Disease" is already a "please see a doctor" answer, so it is never "inconclusive"
    inconclusive = key != "other" and confidence < threshold
    status = "inconclusive" if inconclusive else "ok"
    info = dict(INCONCLUSIVE) if inconclusive else dict(CONDITIONS[key])

    if red_flags:
        risk = {
            "level": "high",
            "red_flags": red_flags,
            "message": (
                "You reported symptoms that need a doctor's attention. "
                "Please see a doctor or visit a hospital as soon as possible, whatever the AI result says."
            ),
        }
    elif inconclusive or key == "other":
        risk = {"level": "consult", "red_flags": [], "message": "Please consult a doctor for a proper check."}
    elif key == "normal":
        risk = {"level": "routine", "red_flags": [],
                "message": "No action is needed because of this result. If you have symptoms, see a doctor."}
    else:
        risk = {"level": "routine", "red_flags": [], "message": "Book a routine visit with a doctor to confirm this result."}

    return {"status": status, "guidance": info, "risk": risk, "disclaimer": DISCLAIMER}
