#!/usr/bin/env python3
"""
TandemReach — B2B cold outreach generator for medical clinics.

Usage:
    python tandemreach.py --clinic "Westside Cardiology" --specialty "Cardiology"
    python tandemreach.py                   # interactive prompts
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import textwrap
from datetime import datetime
from pathlib import Path

import anthropic

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ── Structured output schema ──────────────────────────────────────────────────

_EMAIL_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "subject":  {"type": "string"},
        "body":     {"type": "string"},
        "send_day": {"type": "integer"},
    },
    "required": ["subject", "body", "send_day"],
    "additionalProperties": False,
}

_CONTACT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "first_name":            {"type": "string"},
        "last_name":             {"type": "string"},
        "email":                 {"type": "string"},
        "company":               {"type": "string"},
        "phone":                 {"type": "string"},
        "job_title":             {"type": "string"},
        "industry":              {"type": "string"},
        "specialty":             {"type": "string"},
        "lifecycle_stage":       {"type": "string"},
        "lead_status":           {"type": "string"},
        "lead_source":           {"type": "string"},
        "create_date":           {"type": "string"},
        "notes":                 {"type": "string"},
        "initial_email_subject": {"type": "string"},
        "follow_up_1_subject":   {"type": "string"},
        "follow_up_2_subject":   {"type": "string"},
        "follow_up_3_subject":   {"type": "string"},
    },
    "required": [
        "first_name", "last_name", "email", "company", "phone",
        "job_title", "industry", "specialty", "lifecycle_stage",
        "lead_status", "lead_source", "create_date", "notes",
        "initial_email_subject", "follow_up_1_subject",
        "follow_up_2_subject", "follow_up_3_subject",
    ],
    "additionalProperties": False,
}

_OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "initial_email":   _EMAIL_SCHEMA,
        "follow_up_1":     _EMAIL_SCHEMA,
        "follow_up_2":     _EMAIL_SCHEMA,
        "follow_up_3":     _EMAIL_SCHEMA,
        "hubspot_contact": _CONTACT_SCHEMA,
    },
    "required": [
        "initial_email", "follow_up_1", "follow_up_2",
        "follow_up_3", "hubspot_contact",
    ],
    "additionalProperties": False,
}

# ── Claude call ───────────────────────────────────────────────────────────────

def generate_outreach(
    client: anthropic.Anthropic,
    clinic: str,
    specialty: str,
    doctor: str = "",
    sender_name: str = "",
    sender_phone: str = "",
) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    domain = re.sub(r"[^a-z0-9]", "", clinic.lower())

    doctor_line = f"  Doctor:    Dr. {doctor}\n" if doctor else ""
    address_line = f"- Address Dr. {doctor} by name where natural (e.g. opening line)\n" if doctor else ""

    if sender_name and sender_phone:
        sig_rule = f"- Close every email with this signature:\n    {sender_name}\n    {sender_phone}\n"
    elif sender_name:
        sig_rule = f"- Close every email with this signature:\n    {sender_name}\n"
    else:
        sig_rule = ""

    prompt = f"""You are a senior B2B healthcare sales copywriter. Generate a complete cold outreach sequence.

TARGET
  Clinic:    {clinic}
  Specialty: {specialty}
{doctor_line}
WRITING RULES
- Mention "{clinic}" naturally in every email body
{address_line}- Address 2-3 pain points SPECIFIC to {specialty} practices
  (e.g. prior-auth burden, EHR friction, patient no-shows, staff turnover, payer mix, MIPS compliance)
- Write as a healthcare technology / RCM company offering genuine value
- Initial email <= 200 words; each follow-up <= 130 words
- Tone: consultative — educate first, sell second
- Each subject line must be unique and curiosity-driving; no generic openers like "Quick question"
{sig_rule}
EMAIL SCHEDULE
  initial_email  send_day 1   introduce specific problem + credibility + soft CTA
  follow_up_1    send_day 3   fresh value point, quick ask
  follow_up_2    send_day 7   peer-clinic success angle, different hook
  follow_up_3    send_day 14  gentle urgency, easy break-up line

HUBSPOT CONTACT RECORD
  company          : "{clinic}"
  email            : info@{domain}.com
  job_title        : realistic decision-maker title for a {specialty} practice
  industry         : "Healthcare"
  specialty        : "{specialty}"
  lifecycle_stage  : "Lead"
  lead_status      : "New"
  lead_source      : "Cold Outreach - TandemReach"
  create_date      : {today}
  notes            : one paragraph summarising the outreach angle chosen for this clinic
  Populate all four subject fields verbatim from the emails above."""

    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=4096,
        thinking={"type": "adaptive"},
        messages=[{"role": "user", "content": prompt}],
        output_config={
            "format": {
                "type": "json_schema",
                "schema": _OUTPUT_SCHEMA,
            }
        },
    )

    text_block = next(b for b in response.content if b.type == "text")
    return json.loads(text_block.text)


# ── Terminal display ───────────────────────────────────────────────────────────

W = 68


def _rule(char: str = "-") -> str:
    return char * W


def _print_email(label: str, email: dict) -> None:
    print(f"\n{_rule()}")
    print(f"  {label}  *  Send Day {email['send_day']}")
    print(_rule())
    print(f"  Subject: {email['subject']}")
    print()
    for line in email["body"].splitlines():
        print(f"  {line}")


def _print_contact(contact: dict) -> None:
    labels = {
        "first_name":            "First Name",
        "last_name":             "Last Name",
        "email":                 "Email Address",
        "company":               "Company",
        "phone":                 "Phone",
        "job_title":             "Job Title",
        "industry":              "Industry",
        "specialty":             "Specialty",
        "lifecycle_stage":       "Lifecycle Stage",
        "lead_status":           "Lead Status",
        "lead_source":           "Lead Source",
        "create_date":           "Create Date",
        "notes":                 "Notes",
        "initial_email_subject": "Initial Subject",
        "follow_up_1_subject":   "Follow-up 1 Subject",
        "follow_up_2_subject":   "Follow-up 2 Subject",
        "follow_up_3_subject":   "Follow-up 3 Subject",
    }
    print(f"\n{_rule('=')}")
    print("  HUBSPOT CONTACT SUMMARY")
    print(_rule("="))
    for key, label in labels.items():
        val = contact.get(key, "")
        if len(val) > 44:
            print(f"  {label:<24}")
            for chunk in textwrap.wrap(val, W - 4):
                print(f"    {chunk}")
        else:
            print(f"  {label:<24} {val}")


# ── File output ───────────────────────────────────────────────────────────────

_EMAILS = [
    ("initial_email", "INITIAL COLD EMAIL"),
    ("follow_up_1",   "FOLLOW-UP 1"),
    ("follow_up_2",   "FOLLOW-UP 2"),
    ("follow_up_3",   "FOLLOW-UP 3"),
]

_HUBSPOT_COLUMNS = [
    ("First Name",            "first_name"),
    ("Last Name",             "last_name"),
    ("Email Address",         "email"),
    ("Company Name",          "company"),
    ("Phone Number",          "phone"),
    ("Job Title",             "job_title"),
    ("Industry",              "industry"),
    ("Medical Specialty",     "specialty"),
    ("Lifecycle Stage",       "lifecycle_stage"),
    ("Lead Status",           "lead_status"),
    ("Lead Source",           "lead_source"),
    ("Create Date",           "create_date"),
    ("Notes",                 "notes"),
    ("Initial Email Subject", "initial_email_subject"),
    ("Follow-up 1 Subject",   "follow_up_1_subject"),
    ("Follow-up 2 Subject",   "follow_up_2_subject"),
    ("Follow-up 3 Subject",   "follow_up_3_subject"),
]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _write_text(data: dict, clinic: str, out: Path) -> Path:
    path = out / f"{_slug(clinic)}_outreach.txt"
    with path.open("w", encoding="utf-8") as f:
        f.write("TandemReach — Outreach Sequence\n")
        f.write(f"Clinic:    {clinic}\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write("=" * W + "\n")
        for key, label in _EMAILS:
            em = data[key]
            f.write(f"\n{'-' * W}\n{label}  *  Send Day {em['send_day']}\n{'-' * W}\n")
            f.write(f"Subject: {em['subject']}\n\n{em['body']}\n")
    return path


def _write_csv(data: dict, out: Path) -> Path:
    contact = data["hubspot_contact"]
    path = out / "hubspot_import.csv"
    headers = [col for col, _ in _HUBSPOT_COLUMNS]
    row = {col: contact[key] for col, key in _HUBSPOT_COLUMNS}
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    return path


# ── CLI ───────────────────────────────────────────────────────────────────────

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tandemreach",
        description="Generate personalised B2B cold outreach sequences for medical clinics.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python tandemreach.py -c 'Blue Ridge Cardiology' -s 'Cardiology'\n"
            "  python tandemreach.py -c 'Peak PT' -s 'Physical Therapy' -o ./campaigns\n"
            "  python tandemreach.py -c 'City Dermatology' -s 'Dermatology' --json\n"
        ),
    )
    p.add_argument("--clinic",     "-c", help="Clinic name")
    p.add_argument("--specialty",  "-s", help="Medical specialty")
    p.add_argument("--doctor",     "-d", help="Doctor's name for personalization")
    p.add_argument("--name",       "-n", help="Your name for email signatures")
    p.add_argument("--phone",      "-p", help="Your phone number for email signatures")
    p.add_argument(
        "--output-dir", "-o",
        default=".",
        help="Directory for output files (default: current directory)",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Also save the raw JSON response",
    )
    return p


def main() -> None:
    args = _parser().parse_args()

    clinic       = (args.clinic    or input("Clinic name:              ")).strip()
    specialty    = (args.specialty or input("Medical specialty:        ")).strip()
    doctor       = re.sub(r"^Dr\.?\s+", "", (args.doctor or input("Doctor's name (optional): ")).strip(), flags=re.IGNORECASE)
    sender_name  = (args.name      or input("Your name (for signature): ")).strip()
    sender_phone = (args.phone     or input("Your phone (for signature): ")).strip()

    if not clinic or not specialty:
        sys.exit("Error: clinic name and specialty are required.")

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("Error: ANTHROPIC_API_KEY environment variable is not set.")

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    client = anthropic.Anthropic(api_key=api_key)

    print(f"\nGenerating outreach for {clinic!r} ({specialty}) …", flush=True)

    try:
        data = generate_outreach(client, clinic, specialty, doctor, sender_name, sender_phone)
    except anthropic.APIError as exc:
        sys.exit(f"API error: {exc}")

    # ── Terminal display ──────────────────────────────────────────────────────
    print(f"\n{_rule('=')}")
    print(f"  TANDEMREACH  --  {clinic.upper()}")
    print(_rule("="))

    for key, label in _EMAILS:
        _print_email(label, data[key])

    _print_contact(data["hubspot_contact"])

    # ── Save files ────────────────────────────────────────────────────────────
    txt_path = _write_text(data, clinic, out)
    csv_path = _write_csv(data, out)

    saved_files = [txt_path, csv_path]
    if args.json:
        json_path = out / f"{_slug(clinic)}_outreach.json"
        json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        saved_files.append(json_path)

    num_emails = len(_EMAILS)

    print(f"\n{_rule('=')}")
    print("  SUMMARY")
    print(_rule("="))
    print(f"  Emails generated : {num_emails}  (1 initial + {num_emails - 1} follow-ups)")
    print(f"  Clinic           : {clinic}")
    if doctor:
        print(f"  Doctor           : Dr. {doctor}")
    if sender_name:
        sig = sender_name
        if sender_phone:
            sig += f"  |  {sender_phone}"
        print(f"  Signature        : {sig}")
    print(f"  Files saved      : {len(saved_files)}")
    print(_rule("-"))
    for p_ in saved_files:
        print(f"    {p_}")
    print()


if __name__ == "__main__":
    main()
