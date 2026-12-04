"""Follow-up templates (Akshay's three styles in round-robin) plus five distinct value angles.

Every follow-up is: the template's opening question + ONE new value line + the template's close.
The template and the angle are chosen by code, so the sequence never repeats an angle and never
needs new company research. The model only personalises the value line; a deterministic fallback
renders the same message if the model fails. Nothing here sends email.
"""
from __future__ import annotations

import re

MAX_FOLLOWUP_STEPS = 5

FOLLOWUP_ROTATION = (
    {
        "id": "right_contact",
        "label": "Right contact",
        "subject_pattern": "am I incorrect here {{firstName}}?",
        "subject_no_name": "am I incorrect here?",
        "body_pattern": "Morning {{firstName}}, are you the right contact at {{companyName}} regarding {{offer}}?",
        "sign_off": "Best regards",
        "intent": "Check ownership. Make it about one specific Wellbayt offer in two or three words, not the whole company.",
    },
    {
        "id": "yes_no_call",
        "label": "Yes or no / call",
        "subject_pattern": "{{firstName}} - yes or no?",
        "subject_no_name": "quick yes or no?",
        "body_pattern": "Morning {{firstName}},\n\nHappy to give you a call about this instead, is {{phone}} the right number?",
        "sign_off": "Kind regards",
        "intent": "Offer a channel change. Use a phone number only when the record marks one verified; otherwise ask for the best number.",
    },
    {
        "id": "timing",
        "label": "Timing",
        "subject_pattern": "Timing",
        "subject_no_name": "Timing",
        "body_pattern": "Morning {{firstName}}, is {{offer}} not a priority right now?\n\nNo worries if not, just let me know!",
        "sign_off": "All the best",
        "intent": "Make it easy to say no or to name a better time. No urgency, no implied need.",
    },
)

# Five angles, one per step, so every follow-up adds a different reason to reply. The fallback_line
# contains no numbers, no customer names and no outcome claims, so it always passes the copy checks.
VALUE_ANGLES = {
    "participation_visibility": {
        "label": "Participation visibility",
        "offer": "wellbeing participation reporting",
        "hint": "HR sees who joined each session or challenge without chasing sign-ups. Frame it as visibility for the People team, in their words.",
        "fallback_line": "If it helps, Wellbayt gives your People team a participation report after each session, so you can see who actually joined without chasing sign-ups.",
    },
    "movement_challenge": {
        "label": "Team movement challenge",
        "offer": "a team movement challenge",
        "hint": "A movement challenge that runs on employees' phones with team leaderboards. Low admin. Ties naturally to any calendar or momentum moment.",
        "fallback_line": "One low-effort option is a short team movement challenge that runs on employees' phones, with team leaderboards your People team can follow.",
    },
    "expert_session": {
        "label": "Expert-led session",
        "offer": "an expert-led session",
        "hint": "A single live session (sleep, stress, nutrition or movement) is the lightest way to test whether staff engage. No platform roll-out.",
        "fallback_line": "The lightest way to test interest is a single expert-led live session on a topic your team picks, with no platform roll-out needed.",
    },
    "employee_app": {
        "label": "Employee app",
        "offer": "the Wellbayt employee app",
        "hint": "Employees book sessions and track challenges themselves, so HR is not the bottleneck for every activity.",
        "fallback_line": "With the Wellbayt app, employees book sessions and track challenges themselves, so your team is not the bottleneck for every activity.",
    },
    "pilot_scope": {
        "label": "Small pilot",
        "offer": "a small wellbeing pilot",
        "hint": "Start with one office or one team and widen only if participation justifies it. Respectful close on the final step.",
        "fallback_line": "If timing is the issue, a pilot with one office or one team is enough to see whether people engage before anything wider.",
    },
}

# Angle order per trigger. The first angle is the one that sits most naturally next to the trigger.
ANGLE_ORDER = {
    "calendar": ["movement_challenge", "participation_visibility", "expert_session", "employee_app", "pilot_scope"],
    "award": ["participation_visibility", "expert_session", "movement_challenge", "employee_app", "pilot_scope"],
    "new_hr_leader": ["participation_visibility", "pilot_scope", "expert_session", "movement_challenge", "employee_app"],
    "new_office": ["pilot_scope", "employee_app", "expert_session", "movement_challenge", "participation_visibility"],
    "growth": ["pilot_scope", "employee_app", "expert_session", "movement_challenge", "participation_visibility"],
    "restructuring": ["expert_session", "participation_visibility", "pilot_scope", "employee_app", "movement_challenge"],
}
DEFAULT_ANGLE_ORDER = ["participation_visibility", "movement_challenge", "expert_session", "employee_app", "pilot_scope"]

FINAL_CLOSE_LINE = "If it's a no, that's completely fine, just let me know and I'll close the loop."


def followup_style_for_step(step: int) -> dict[str, str]:
    """Return a copy of the user's three styles in a deterministic round-robin."""
    if step < 1:
        raise ValueError("Follow-up step must be positive")
    style = FOLLOWUP_ROTATION[(step - 1) % len(FOLLOWUP_ROTATION)]
    return dict(style)


def value_angle_for_step(step: int, trigger_type: str | None = None) -> dict[str, str]:
    """One distinct value angle per step (steps 1-5), ordered by trigger type."""
    if step < 1:
        raise ValueError("Follow-up step must be positive")
    order = ANGLE_ORDER.get(trigger_type or "", DEFAULT_ANGLE_ORDER)
    angle_id = order[(step - 1) % len(order)]
    return {"id": angle_id, **VALUE_ANGLES[angle_id]}


def first_name_of(name: str | None) -> str:
    """First token of a saved name, without titles or placeholder markers."""
    raw = (name or "").strip()
    if not raw or "[" in raw:
        return ""
    parts = [p for p in re.split(r"\s+", raw) if p]
    while parts and re.fullmatch(r"(?i)(dr|mr|mrs|ms|miss|prof|eng|sheikh)\.?", parts[0]):
        parts.pop(0)
    return parts[0].strip(",") if parts else ""


def render_followup_skeleton(step: int, *, first_name: str, company_name: str, trigger_type: str | None = None,
                             phone: str | None = None) -> dict:
    """Deterministic subject, opening, close and sign-off for this step. The value line is the only free slot."""
    template = followup_style_for_step(step)
    angle = value_angle_for_step(step, trigger_type)
    fn = (first_name or "").strip()
    company = (company_name or "your company").strip()
    subject = template["subject_pattern"].replace("{{firstName}}", fn) if fn else template["subject_no_name"]
    greeting = f"Morning {fn}," if fn else "Morning,"
    close_lines: list[str] = []
    if template["id"] == "right_contact":
        opening = f"{greeting[:-1]}, are you the right contact at {company} regarding {angle['offer']}?"
    elif template["id"] == "yes_no_call":
        ask = f"is {phone} the right number?" if phone else "what's the best number to reach you on?"
        opening = f"{greeting}\n\nHappy to give you a call about this instead, {ask}"
    else:
        opening = f"{greeting[:-1]}, is {angle['offer']} not a priority right now?"
        close_lines.append("No worries if not, just let me know!")
    if step >= MAX_FOLLOWUP_STEPS:
        close_lines.append(FINAL_CLOSE_LINE)
    return {
        "template": template,
        "angle": angle,
        "subject": subject,
        "opening": opening,
        "close_lines": close_lines,
        "sign_off": f"{template['sign_off']},\nAkshay",
    }


def assemble_followup_body(skeleton: dict, value_line: str) -> str:
    parts = [skeleton["opening"], value_line.strip()]
    parts += skeleton["close_lines"]
    parts.append(skeleton["sign_off"])
    parts.append("[opt-out footer]")
    return "\n\n".join(p for p in parts if p)


def fallback_followup(step: int, *, first_name: str, company_name: str, trigger_type: str | None = None,
                      phone: str | None = None) -> dict:
    """A complete, safe follow-up with no model text at all."""
    sk = render_followup_skeleton(step, first_name=first_name, company_name=company_name, trigger_type=trigger_type, phone=phone)
    return {"subject": sk["subject"], "body": assemble_followup_body(sk, sk["angle"]["fallback_line"]),
            "angle": sk["angle"]["label"], "template_id": sk["template"]["id"], "angle_id": sk["angle"]["id"]}
