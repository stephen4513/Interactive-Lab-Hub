import os
import sys
import json
import csv
import signal
import shutil
import subprocess
from pathlib import Path
from datetime import datetime
from uuid import uuid4

# ===== Testing Configuration =====

os.umask(0o077)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
TESTS = Path.home() / "WakeFrame_User_Testing"

def timestamp():
    return datetime.now().astimezone().isoformat()

print("\n" + "=" * 55)
print("           WAKEFRAME | USER EXPERIENCE TEST")
print("=" * 55)

print("\nParticipation is voluntary.")
print("We will save derived sensor readings and your responses.")
print("Your optional Cornell NetID is stored separately for participation records. Do not enter identifying information in your feedback answers.")
print("You may stop at any time or skip any survey question.")
print("No actual sleep deprivation is required.")

consent = input("\nDo you consent to this testing and data collection? [y/N]: ")

if consent.strip().lower() != "y":
    sys.exit("Session cancelled. No testing started.")

# ===== Anonymous Participant Session =====

participant = (
    datetime.now().strftime("P_%Y%m%d_%H%M%S")
    + "_" + uuid4().hex[:4]
)

TESTS.mkdir(mode=0o700, exist_ok=True)
session = TESTS / participant
session.mkdir(mode=0o700)

record = {
    "participant_id": participant,
    "consent": True,
    "survey_version": 2,
    "rating_direction": "1 = lowest, 5 = highest",
    "started": timestamp(),
    "trials": [],
    "responses": {},
    "survey_complete": False
}

def save():
    temp = session / "session.tmp"
    temp.write_text(json.dumps(record, indent=2))
    temp.replace(session / "session.json")

    with (session / "responses.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["participant_id", "question", "response"])
        for question, answer in record["responses"].items():
            writer.writerow([participant, question, answer])

save()

# ===== Run Participant Experience =====

try:
    while True:
        print("\n===== SELECT YOUR EXPERIENCE =====")
        print("1. Audio Mode")
        print("2. LED Mode")

        choice = input("Choose [1/2]: ").strip()

        if choice not in ("1", "2"):
            continue

        if choice == "2":
            confirmed = input(
                "Operator: power path verified and glasses on desk? [y/N]: "
            ).strip().lower()

            if confirmed != "y":
                print("Physical LED trial unavailable.")
                continue

        mode = "Audio" if choice == "1" else "LED"
        trial_number = len(record["trials"]) + 1

        before = set(DATA.rglob("*.csv"))

        trial = {
            "mode": mode,
            "started": timestamp(),
            "sensor_files": []
        }

        record["trials"].append(trial)
        save()

        print(f"\nStarting {mode} Mode.")
        print("Press Ctrl+C to finish this trial.\n", flush=True)

        # Allow Ctrl+C to stop Fusion without stopping
        # the participant questionnaire.
        previous_handler = signal.signal(
            signal.SIGINT, lambda *_: None
        )

        try:
            process = subprocess.Popen(
                [sys.executable, "-u",
                 str(ROOT / "wakeframe_final.py")],
                cwd=ROOT,
                stdin=subprocess.PIPE,
                text=True
            )

            selection = choice + "\n"
            if choice == "2":
                selection += "y\n"

            process.communicate(input=selection)
            trial["exit_code"] = process.returncode

        finally:
            signal.signal(signal.SIGINT, previous_handler)

        # Copy only new sensor CSV files from this trial.
        after = set(DATA.rglob("*.csv"))
        new_files = sorted(after - before)

        destination = session / f"trial_{trial_number:02d}_{mode.lower()}"
        destination.mkdir()

        for file in new_files:
            relative = file.relative_to(DATA)
            copied = destination / relative
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, copied)
            trial["sensor_files"].append(
                str(copied.relative_to(session))
            )

        trial["ended"] = timestamp()
        save()

        print(f"\nSaved {len(new_files)} new sensor CSV file(s).")
        print("If no files were found, notify the operator.")

        again = input(
            "\nWould you like to try another mode? [y/N]: "
        ).strip().lower()

        if again != "y":
            break

    # ===== Participant Questionnaire =====

    print("\n" + "=" * 55)
    print("          WAKEFRAME | USER FEEDBACK")
    print("=" * 55)
    print("Press Enter to skip any question.\n")

    questions = [
        ("initial_impression",
         "What was your initial impression of WakeFrame?"),

        ("ease_of_use",
         "How easy was WakeFrame to use? (1 = Very difficult, 5 = Very easy)"),

        ("button_intuitiveness",
         "How intuitive were the three buttons? (1 = Very confusing, 5 = Very intuitive)"),

        ("helpfulness",
         "How helpful were the fatigue reminders? (1 = Not helpful, 5 = Extremely helpful)"),

        ("preferred_mode",
         "Which mode did you prefer? (Audio/LED/Neither/Only tried one)"),

        ("preference_reason",
         "Why did you prefer that feedback mode?"),

        ("festive_experience",
         "What did you think of the festive stretch break?"),

        ("distraction",
         "Did any feedback feel distracting or uncomfortable?"),

        ("design_feedback",
         "What would you change about WakeFrame?"),

        ("future_use",
         "Would you realistically use WakeFrame while studying? Why?")
    ]

    for number, (key, question) in enumerate(questions, 1):
        print(f"\n{number}/{len(questions)}. {question}")

        while True:
            answer = input("> ").strip()

            if key in (
                "ease_of_use",
                "button_intuitiveness",
                "helpfulness"
            ) and answer not in ("", "1", "2", "3", "4", "5"):
                print("Please enter 1-5, or Enter to skip.")
                continue

            break

        record["responses"][key] = answer

        # Save after every answer.
        save()

    print("\n===== PARTICIPATION RECORD =====")
    print("Your NetID is stored separately from survey responses.")

    netid = input(
        "Cornell NetID (or Enter to skip): "
    ).strip().lower()

    if netid:
        private = Path.home() / "WakeFrame_Private_NetIDs"
        private.mkdir(mode=0o700, exist_ok=True)

        if private.stat().st_mode & 0o077:
            raise PermissionError("NetID directory is not private")

        with (private / f"{participant}.json").open("x") as f:
            json.dump({
                "participant_id": participant,
                "netid": netid
            }, f, indent=2)

    record["survey_complete"] = True

except KeyboardInterrupt:
    print("\nSession ended early. Saving partial responses.")

finally:
    record["ended"] = timestamp()
    save()

    print("\n" + "=" * 55)
    print("          PARTICIPANT SESSION SAVED")
    print("=" * 55)
    print("Participant:", participant)
    print("Trials:", len(record["trials"]))
    print("Responses:", len(record["responses"]))
    print("Saved to:", session)
    print("\nThank you for testing WakeFrame!")

