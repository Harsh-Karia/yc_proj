import os
import json
import uuid
import re
import requests
import typing
import hashlib
from dotenv import load_dotenv
from icalendar import Calendar
from datetime import datetime, timedelta, date, time
from typing import List, Optional, Dict, Any, Tuple
import base64
from email.mime.text import MIMEText

# --- Load .env *first* ---
load_dotenv()

from fastapi import FastAPI, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from groq import Groq
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request

# --- NEW: SQLAlchemy Database Imports ---
from sqlalchemy import create_engine, Column, String, Integer, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

# -----------------------------------------------------------------
# START: Database Setup
# -----------------------------------------------------------------

# Get the Vercel Postgres URL from environment variables
DATABASE_URL = os.getenv("POSTGRES_URL")
if not DATABASE_URL:
    print("WARNING: POSTGRES_URL environment variable not set. Using local fallback.")
    DATABASE_URL = "sqlite:///./test.db"

# SQLAlchemy setup
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- Database Models (Tables) ---
class Contact(Base):
    """Stores learned contacts."""
    __tablename__ = "contacts"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    email = Column(String)

class CompletedTask(Base):
    """Stores hashes of completed tasks to prevent re-adding."""
    __tablename__ = "completed_tasks"
    id = Column(Integer, primary_key=True, index=True)
    task_hash = Column(String, unique=True, index=True)

# Dependency to get a DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# -----------------------------------------------------------------
# END: Database Setup
# START: models.py (Pydantic models)
# -----------------------------------------------------------------

class Task(BaseModel):
    id: str = str(uuid.uuid4())
    title: str
    dueDate: Optional[datetime] = None
    duration: Optional[int] = 60
    planDay: str = "unscheduled"
    needsClarification: bool = False
    pendingQuestions: List[str] = []
    calendarEventId: Optional[str] = None
    isExternal: bool = False
    contactName: Optional[str] = None
    persistentHash: Optional[str] = None

class AppState(BaseModel):
    tasks: List[Task] = []

class AgentTextBody(BaseModel):
    text: str
class DeleteBody(BaseModel):
    taskId: str
class ClarifyBody(BaseModel):
    taskID: str
    question: str
    answer: str
class IcsBody(BaseModel):
    url: str
class NewEvent(BaseModel):
    title: str
    start_iso: str
    end_iso: str
    description: Optional[str] = None
    attendees: Optional[List[str]] = None

class DraftEmailBody(BaseModel):
    to_name: str
    purpose: str
    tone: str = "auto"  # auto, casual, formal

class SendEmailBody(BaseModel):
    to_email: str
    subject: str
    body: str

# -----------------------------------------------------------------
# END: models.py
# START: contacts.py (Now uses Database)
# -----------------------------------------------------------------

class Contacts:
    def find(self, name: str, db: Session) -> Optional[Dict[str, str]]:
        """Finds a contact in the database with fuzzy matching."""
        key = name.strip().lower()

        # Try exact match first
        contact = db.query(Contact).filter(Contact.name == key).first()
        if contact:
            return {"email": contact.email}

        # Try partial match (contact name contains search term)
        # e.g., searching "mom" will match "my mom"
        contacts = db.query(Contact).filter(Contact.name.like(f'%{key}%')).all()
        if len(contacts) == 1:
            print(f"DATABASE: Fuzzy matched '{key}' to '{contacts[0].name}'")
            return {"email": contacts[0].email}
        elif len(contacts) > 1:
            # Multiple matches - return first one but log warning
            print(f"DATABASE: Multiple matches for '{key}': {[c.name for c in contacts]}, using first")
            return {"email": contacts[0].email}

        return None

    def learn(self, name: str, email: str, db: Session):
        """Saves a new contact to the database with smart aliases."""
        key = name.strip().lower()
        existing = db.query(Contact).filter(Contact.name == key).first()
        if not existing:
            new_contact = Contact(name=key, email=email)
            db.add(new_contact)
            db.commit()
            print(f"DATABASE: Learned {name} = {email}")

            # Also store smart aliases for family/common names
            # e.g., "my mom" -> also store "mom"
            if key.startswith("my "):
                alias = key.replace("my ", "", 1)
                existing_alias = db.query(Contact).filter(Contact.name == alias).first()
                if not existing_alias:
                    alias_contact = Contact(name=alias, email=email)
                    db.add(alias_contact)
                    db.commit()
                    print(f"DATABASE: Also learned alias '{alias}' = {email}")

# -----------------------------------------------------------------
# END: contacts.py
# START: "COMPLETED" (MEMORY) FIX (Now uses Database)
# -----------------------------------------------------------------
def load_completed_tasks(db: Session) -> List[str]:
    """Loads all completed task hashes from the database."""
    hashes = db.query(CompletedTask.task_hash).all()
    return [h[0] for h in hashes]

def save_completed_task(task_hash: str):
    """Saves a new completed task hash to the database."""
    db = SessionLocal()
    try:
        existing = db.query(CompletedTask).filter(CompletedTask.task_hash == task_hash).first()
        if not existing:
            new_completed = CompletedTask(task_hash=task_hash)
            db.add(new_completed)
            db.commit()
            print(f"DATABASE: Saved completed task {task_hash}")
    except Exception as e:
        print(f"Error saving completed task, may already exist: {e}")
        db.rollback()
    finally:
        db.close()


def get_task_hash(title: str) -> str:
    """Creates a consistent, persistent hash for a task title."""
    core_title = title.lower().replace("(from email)", "").strip()
    core_title = re.sub(r'flowpilot: ', '', core_title)
    # Use MD5 for persistent hashing (not for security, just consistency)
    return hashlib.md5(core_title.encode('utf-8')).hexdigest()
# -----------------------------------------------------------------
# END: "COMPLETED" (MEMORY) FIX
# START: parser.py (Groq)
# -----------------------------------------------------------------

MODEL = "llama-3.1-8b-instant"

try:
    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
except Exception as e:
    print(f"CRITICAL: Failed to initialize Groq client. {e}")
    client = None

SYS_PROMPT_VOICE = (
    "You are an intent parser. Respond with ONLY a valid JSON object. "
    "The JSON object must match this schema: "
    '{"tasks": [{"title": "string", "contact_name": "string or null", "due": "ISO8601 string or null", "duration_minutes": "integer or null", "is_update": "boolean"}]}. '
    "--- UPDATE DETECTION (CRITICAL) ---"
    "If the user says they are RESCHEDULING, MOVING, CHANGING, or UPDATING an existing meeting/event, set 'is_update' to true. "
    "Keywords: 'moved', 'rescheduled', 'changed', 'update', 'move', 'reschedule', 'change', 'postponed', 'pushed back', 'moved forward' "
    "Example: 'my meeting with john was moved to 2pm' -> {'title': 'Meeting with john', 'contact_name': 'john', 'due': '2pm today', 'is_update': true} "
    "Example: 'reschedule the CEO meeting to Friday' -> {'title': 'Meeting with CEO', 'contact_name': 'CEO', 'due': 'Friday', 'is_update': true} "
    "Example: 'schedule a new meeting with john' -> {'title': 'Meeting with john', 'contact_name': 'john', 'is_update': false} "
    "--- TITLE LOGIC (CRITICAL) ---"
    "For MEETINGS: title should be 'Meeting: [topic]' or 'Meet with [name] - [topic]' or 'Meeting with [name]' "
    "Example: 'schedule a meeting with harsh about startup ideas' -> {'title': 'Meeting: Startup Ideas', 'contact_name': 'harsh'} "
    "Example: 'meet with john to discuss Q4 metrics' -> {'title': 'Meeting: Q4 Metrics', 'contact_name': 'john'} "
    "Example: 'my meeting with the CEO' -> {'title': 'Meeting with CEO', 'contact_name': 'CEO'} "
    "For REMINDERS (email/call): title includes action and context "
    "Example: 'email elkaim about amazon' -> {'title': 'Email elkaim about amazon', 'contact_name': 'elkaim'} "
    "For TASKS (no person): full descriptive title "
    "Example: 'Submit YC credits' -> {'title': 'Submit YC credits', 'contact_name': null} "
    "--- CONTACT_NAME LOGIC (CRITICAL) ---"
    "If the task involves a person (email, call, meet, meeting, schedule), 'contact_name' MUST be *only* the person's name. "
    "Example: 'schedule a meeting with Harsh Karia on friday' -> {'contact_name': 'Harsh Karia'} "
    "Example: 'meet harsh tomorrow' -> {'contact_name': 'harsh'} "
    "Example: 'call mom' -> {'contact_name': 'mom'} "
    "Example: 'my meeting with the CEO' -> {'contact_name': 'CEO'} "
    "--- TIME RANGE HANDLING (CRITICAL) ---"
    "If the user gives a range like 'from 9:30 to 10:30', 'due' MUST be the START time (9:30) and 'duration_minutes' MUST be the calculated duration (60). "
    "If the user says 'moved from X to Y', use the NEW time (Y) as 'due'. "
    "Example: 'moved from 9am to 2pm' -> {'due': '2pm today', 'duration_minutes': 60} "
    "If no duration or range is mentioned, 'duration_minutes' MUST be 60 for meetings, and 15 for reminders (email/call)."
    "--- DATE & TIME LOGIC ---"
    "If they say 'tomorrow at 3 PM', set 'due' to tomorrow at 3 PM (15:00). "
    "If they say 'on nov 5th at 3pm', parse as November 5th at 3 PM (15:00). "
    "If they say 'next wednesday', calculate the next Wednesday from today. "
    "Always respond with a valid JSON."
)

SYS_PROMPT_GMAIL = (
    "You are a priority agent. I will give you a list of email subjects and snippets. "
    "Your job is to find *actionable tasks* and *deadlines*. "
    "You MUST ignore spam, newsletters, marketing, and simple confirmations. "
    "Only find tasks with *explicit action verbs* (like 'apply', 'submit', 'review', 'complete') OR *explicit deadlines* (like 'due', 'deadline')."
    "Respond with ONLY a valid JSON object: "
    '{"tasks": [{"title": "string", "due": "ISO8601 string or null", "duration_minutes": "integer or null"}]}. '
    "Example: 'Subject: URGENT: YC App due Friday' -> {'title': 'Apply to YC (from Email)', 'due': 'this Friday at 5 PM', 'duration_minutes': 120}. "
    "Example: 'Subject: Meeting confirmation' -> (This is junk, IGNORE IT. Return []). "
    "Example: 'Snippet: Complete homework 4' -> {'title': 'Complete Homework 4 (from Email)', 'due': null, 'duration_minutes': 180}. "
    "If no *actionable* tasks are found, return {\"tasks\": []}."
)

SYS_PROMPT_AI_PLANNER = (
    "You are an autonomous planning agent for a busy student. "
    "I will give you a list of current calendar events and a new task with no deadline. "
    "Your *only* job is to estimate a reasonable due date for this task. "
    "Respond with ONLY a valid JSON object: "
    '{"due_date": "ISO8601 string"}. '
    "--- CONTEXT ---"
    "The user is a busy student. 'ASAP' means Today or Tomorrow. "
    "If a task mentions an event (e.g., 'YC Jam') and that event is *today*, the task is due *today*. "
    "--- EXAMPLES ---"
    "Current Events: 'YC Hackathon (All-day, Today, Nov 1)'."
    "Task: 'Submit credits for yc agent jam 25'"
    "Response: {\"due_date\": \"[Today's Date]T23:00:00\"} (It's urgent, due by end of day) "
   
    "Current Events: []"
    "Task: 'Apply for GM intern'"
    "Response: {\"due_date\": \"[Date 7 days from now]T17:00:00\"} (Not urgent) "

    "Current Events: 'omiHacks (All-day, Tomorrow, Nov 2)'."
    "Task: 'Join sf telegram chat for omihacks 2025'"
    "Response: {\"due_date\": \"[Today's Date]T20:00:00\"} (It's prep for tomorrow, due today) "
)

def _get_now() -> datetime:
    """Helper to get timezone-aware 'now'."""
    try:
        from zoneinfo import ZoneInfo
        PACIFIC_TIME = ZoneInfo("America/Los_Angeles")
        return datetime.now(PACIFIC_TIME)
    except ImportError:
        local_now = datetime.now()
        return local_now

def _normalize_due(text_due: str | None) -> datetime | None:
    if not text_due:
        return None
   
    now = _get_now()
    t = str(text_due).lower()
   
    try:
        parsed_date = datetime.fromisoformat(t.replace("Z", "+00:00"))
        if parsed_date.tzinfo is None:
            parsed_date = parsed_date.replace(tzinfo=now.tzinfo)
        return parsed_date
    except Exception:
        pass

    if t == "today":
        return now.replace(hour=17, minute=0, second=0, microsecond=0)
    if t == "tonight":
        return now.replace(hour=23, minute=59, second=0, microsecond=0)
    if t == "tomorrow":
        return (now + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
    if "this friday" in t:
        today = now.weekday()
        days_to_friday = (4 - today + 7) % 7
        return (now + timedelta(days=days_to_friday)).replace(hour=17, minute=0, second=0, microsecond=0)
    if t == "next week":
        return (now + timedelta(days=7)).replace(hour=17, minute=0, second=0, microsecond=0)
   
    match = re.search(r"tomorrow at (\d+):?(\d*) ?(am|pm)", t)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        ampm = match.group(3)
        if ampm == 'pm' and hour < 12: hour += 12
        if ampm == 'am' and hour == 12: hour = 0
        return (now + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)

    match_today = re.search(r"today at (\d+):?(\d*) ?(am|pm)", t)
    if match_today:
        hour = int(match_today.group(1))
        minute = int(match_today.group(2) or 0)
        ampm = match_today.group(3)
        if ampm == 'pm' and hour < 12: hour += 12
        if ampm == 'am' and hour == 12: hour = 0
        return now.replace(hour=hour, minute=minute, second=0, microsecond=0)
   
    match_relative = re.search(r"in (\d+) (hour|minute)s?", t)
    if match_relative:
        amount = int(match_relative.group(1))
        unit = match_relative.group(2)
        if unit == "hour":
            return now + timedelta(hours=amount)
        if unit == "minute":
            return now + timedelta(minutes=amount)

    return None

def parse_into_tasks(note: str, contacts: Contacts, db: Session) -> Tuple[List[Task], List[Dict[str, Any]]]:
    """
    Parses a single voice command.
    Returns: (tasks, update_requests) where update_requests contain info about updates to existing events
    """
    if not client: return [], []
    try:
        now_str = _get_now().isoformat()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYS_PROMPT_VOICE},
                {"role": "user", "content": f"It is currently {now_str}. Parse this: {note}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        raw_json = resp.choices[0].message.content
        print(f"AGENT: Groq raw response: {raw_json}")
        data: Dict[str, Any] = json.loads(raw_json)
        out: List[Task] = []
        update_requests: List[Dict[str, Any]] = []
        
        for item in data.get("tasks", []):
            title = item.get("title", "").strip()
            if not title: continue
            due = _normalize_due(item.get("due"))
            duration = item.get("duration_minutes")
            is_update = item.get("is_update", False)
           
            contact_name = item.get("contact_name")
            needs_clarification = False
            pending_questions: List[str] = []

            if contact_name:
                if contacts.find(contact_name.lower(), db) is None:
                    needs_clarification = True
                    pending_questions.append(f"Who is {contact_name.title()}? Provide an email/phone.")
           
            if duration is None:
                if title.lower().startswith("email") or title.lower().startswith("call"):
                    duration = 15
                else:
                    duration = 60

            if is_update:
                # This is an update request - store info to find and update existing event
                update_requests.append({
                    "title": title.capitalize(),
                    "contact_name": contact_name,
                    "new_due": due,
                    "new_duration": duration,
                    "needs_clarification": needs_clarification,
                    "pending_questions": pending_questions
                })
            else:
                # Normal new task
                out.append(Task(
                    id=str(uuid.uuid4()), title=title.capitalize(), dueDate=due,
                    duration=duration, planDay="unscheduled",
                    needsClarification=needs_clarification,
                    pendingQuestions=pending_questions,
                    contactName=contact_name,
                    persistentHash=get_task_hash(title)
                ))
        return out, update_requests
    except Exception as e:
        print(f"Error in Groq parser: {e}")
        return [], []

def parse_gmail_tasks(email_list_str: str, completed_hashes: List[str]) -> List[Task]:
    """Parses a list of emails into tasks."""
    if not client: return []
    try:
        now_str = _get_now().isoformat()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYS_PROMPT_GMAIL},
                {"role": "user", "content": f"It is currently {now_str}. Parse this email list:\n{email_list_str}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        raw_json = resp.choices[0].message.content
        print(f"AGENT: Groq Gmail raw response: {raw_json}")
        data: Dict[str, Any] = json.loads(raw_json)
        out: List[Task] = []
        for item in data.get("tasks", []):
            title = item.get("title", "").strip()
            if not title: continue
               
            task_hash = get_task_hash(title)
            if task_hash in completed_hashes:
                continue
               
            due = _normalize_due(item.get("due"))
            duration = item.get("duration_minutes")
            if duration is None: duration = 60
               
            out.append(Task(
                id=str(uuid.uuid4()), title=title.capitalize(), dueDate=due,
                duration=duration, planDay="unscheduled", isExternal=True,
                persistentHash=task_hash
            ))
        return out
    except Exception as e:
        print(f"Error in Groq Gmail parser: {e}")
        return []

SYS_PROMPT_AI_PRIORITY = (
    "You are a priority assessment agent for calendar management. "
    "I will give you two meetings/events and you must determine which is MORE IMPORTANT. "
    "Respond with ONLY a valid JSON object: "
    '{"more_important": "new" or "existing", "reason": "brief explanation"}. '
    "--- PRIORITY FACTORS (in order of importance) ---"
    "1. External meetings with real people (higher priority) vs internal tasks/reminders"
    "2. User-specified exact times (higher priority) vs auto-scheduled"
    "3. Meetings with deadlines/urgency keywords (due, deadline, urgent, important)"
    "4. Recurring meetings vs one-time"
    "5. Meetings with more attendees (higher priority)"
    "6. Recent events (just scheduled) vs older events"
    "--- EXAMPLES ---"
    "New: 'Meeting: Q1 Revenue Review with CEO' (user-specified time) | Existing: 'Email mom about weekend' (auto-scheduled)"
    "Response: {\"more_important\": \"new\", \"reason\": \"External meeting with CEO takes priority over reminder task\"} "
    ""
    "New: 'Call dentist to reschedule' (auto-scheduled) | Existing: 'YC Demo Day Prep' (user-specified, has deadline)"
    "Response: {\"more_important\": \"existing\", \"reason\": \"Existing event has deadline context and was user-specified\"} "
    ""
    "New: 'Standup with team' (recurring) | Existing: 'Schedule meeting with investor' (one-time, urgent)"
    "Response: {\"more_important\": \"existing\", \"reason\": \"One-time urgent meeting takes priority over routine standup\"} "
    ""
    "Always respond with valid JSON."
)

def compare_meeting_priorities(new_meeting_title: str, new_meeting_context: str, existing_event: dict) -> Dict[str, str]:
    """Uses AI to determine which meeting is more important."""
    if not client:
        # Default: new meeting is less important if existing is user-specified
        return {"more_important": "existing", "reason": "No AI available, defaulting to existing"}
    
    try:
        existing_title = existing_event.get('summary', 'Untitled Event')
        existing_desc = existing_event.get('description', '')
        existing_start = existing_event.get('start', {}).get('dateTime', '')
        existing_attendees = len(existing_event.get('attendees', []))
        is_recurring = 'recurringEventId' in existing_event
        
        existing_context = f"Title: {existing_title}\nDescription: {existing_desc}\nAttendees: {existing_attendees}\nRecurring: {is_recurring}\nScheduled: {existing_start}"
        
        prompt = f"""Compare these two calendar events:

NEW MEETING:
Title: {new_meeting_title}
Context: {new_meeting_context}

EXISTING EVENT:
{existing_context}

Which is MORE IMPORTANT? Consider: external meetings, user-specified times, urgency keywords, deadlines, attendees, recurring vs one-time."""
        
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYS_PROMPT_AI_PRIORITY},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.1,  # Low temperature for consistent priority assessment
        )
        
        raw_json = resp.choices[0].message.content
        print(f"AGENT: Priority comparison result: {raw_json}")
        data: Dict[str, Any] = json.loads(raw_json)
        
        return {
            "more_important": data.get("more_important", "existing"),
            "reason": data.get("reason", "No reason provided")
        }
        
    except Exception as e:
        print(f"AGENT: Error comparing priorities: {e}")
        return {"more_important": "existing", "reason": "Error in AI comparison, defaulting to existing"}

def get_ai_deadline(task_title: str, context: str) -> Optional[datetime]:
    if not client: return None
    try:
        now_str = _get_now().isoformat()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYS_PROMPT_AI_PLANNER},
                {"role": "user", "content": f"It is currently {now_str}. My calendar context is: {context}. Now, estimate deadline for: {task_title}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        raw_json = resp.choices[0].message.content
        print(f"AGENT: AI Planner response: {raw_json}")
        data: Dict[str, Any] = json.loads(raw_json)
       
        if data.get("due_date"):
            return _normalize_due(data.get("due_date"))
       
        days = data.get("days_to_complete", 3)
        return (_get_now() + timedelta(days=days)).replace(hour=17, minute=0, second=0, microsecond=0)

    except Exception as e:
        print(f"Error in AI Planner: {e}")
        return None

def extract_email_context(emails: List[Dict[str, Any]], user_query: str) -> str:
    """Uses LLM to extract relevant context from emails based on user query."""
    if not client or not emails:
        return ""

    try:
        # Format emails for LLM
        email_context = "\n\n".join([
            f"Email {i+1}:\nFrom: {email['from']}\nSubject: {email['subject']}\nDate: {email['date']}\nContent: {email['body']}"
            for i, email in enumerate(emails[:5])  # Limit to 5 most recent
        ])

        prompt = f"""You are extracting factual information from emails. Be EXTREMELY ACCURATE.

User's question: {user_query}

Emails:
{email_context}

CRITICAL INSTRUCTIONS:
1. Extract ONLY explicit facts from these emails - DO NOT make assumptions
2. Quote exact dates, times, and locations if mentioned
3. If information is not in the emails, say "Not mentioned in emails"
4. Do NOT infer, guess, or add information that isn't explicitly stated
5. Include the email subject/sender if relevant for credibility

Extract and list:
- Exact dates and times (if mentioned)
- Exact locations/addresses (if mentioned)
- Confirmed names of people/events (if mentioned)
- Any other relevant facts ONLY if explicitly stated

Format as a factual bullet-point list."""

        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a factual information extractor. Only extract explicitly stated information. Never infer or assume."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,  # Very low temperature for pure fact extraction
            max_tokens=500
        )

        context = response.choices[0].message.content
        print(f"AGENT: Extracted context: {context[:200]}...")
        return context

    except Exception as e:
        print(f"Error extracting email context: {e}")
        return ""

def draft_email_with_context(to_name: str, purpose: str, context: str, tone: str = "auto") -> Dict[str, str]:
    """Uses LLM to draft an email based on context and purpose."""
    if not client:
        return {"subject": "", "body": ""}

    try:
        # Detect tone if auto
        tone_instruction = ""
        if tone == "auto":
            if any(keyword in to_name.lower() for keyword in ["mom", "dad", "friend", "bro", "sis"]):
                tone_instruction = "Use a casual, friendly tone."
            elif any(keyword in to_name.lower() for keyword in ["professor", "dr", "manager", "boss", "team"]):
                tone_instruction = "Use a professional, respectful tone."
            else:
                tone_instruction = "Use a polite, professional tone."
        elif tone == "casual":
            tone_instruction = "Use a casual, friendly tone."
        elif tone == "formal":
            tone_instruction = "Use a formal, professional tone."

        prompt = f"""Draft an email to {to_name} about: {purpose}

FACTUAL INFORMATION FROM EMAILS:
{context}

CRITICAL REQUIREMENTS:
- {tone_instruction}
- Use ONLY the factual information provided above
- Do NOT make up, infer, or assume ANY information
- If key information is missing, acknowledge it (e.g., "I'll get back to you once I confirm...")
- Be concise, natural, and human-sounding
- Don't include placeholder text like [Your Name]
- Do NOT mention people, dates, or details that aren't in the context

Generate ONLY the email subject and body. Format as:
SUBJECT: [subject line]
BODY: [email body]"""

        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a factual email writing assistant. Only use information explicitly provided. Never make assumptions or add information."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,  # Lower temperature for more factual output
            max_tokens=500
        )

        draft = response.choices[0].message.content
        print(f"AGENT: Drafted email: {draft[:200]}...")

        # Parse subject and body
        subject = ""
        body = ""

        if "SUBJECT:" in draft:
            parts = draft.split("BODY:", 1)
            subject = parts[0].replace("SUBJECT:", "").strip()
            if len(parts) > 1:
                body = parts[1].strip()
        else:
            # Fallback if format not followed
            lines = draft.split('\n', 1)
            subject = lines[0].strip()
            body = lines[1].strip() if len(lines) > 1 else draft

        return {"subject": subject, "body": body}

    except Exception as e:
        print(f"Error drafting email: {e}")
        return {"subject": "", "body": ""}

# -----------------------------------------------------------------
# END: parser.py
# START: planner.py
# -----------------------------------------------------------------

def simple_plan(state: AppState):
    if not hasattr(state, 'tasks'):
        return
   
    now = _get_now()
   
    for task in state.tasks:
        if task.needsClarification:
            task.planDay = "unscheduled"
            continue

        if task.dueDate:
            if task.dueDate.date() == now.date():
                task.planDay = "today"
            elif task.dueDate.date() == (now + timedelta(days=1)).date():
                task.planDay = "tomorrow"
            else:
                task.planDay = "unscheduled"
        else:
            task.planDay = "unscheduled"

# -----------------------------------------------------------------
# END: planner.py
# START: google_services.py
# -----------------------------------------------------------------

# Define required Google API scopes
SCOPES = [
    'https://www.googleapis.com/auth/calendar',
    'https://www.googleapis.com/auth/contacts.readonly',
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send'  # For email agent
]

CRED_FILE = os.path.join(os.path.dirname(__file__), "credentials.json")
TOKEN_FILE = os.path.join(os.path.dirname(__file__), "token.json")

class GoogleServices:
    def __init__(self):
        self.cal_service = None
        self.people_service = None
        self.gmail_service = None
        self.creds = None
        self._ensure()

    def _ensure(self):
        if self.creds and self.creds.valid:
            return
        creds = None
        env_creds = os.getenv("GOOGLE_CREDENTIALS")
        env_token = os.getenv("GOOGLE_TOKEN")
        if env_creds and env_token:
            print("AGENT: Loading Google credentials from Vercel environment.")
            creds_info = json.loads(env_creds).get("installed")
            token_info = json.loads(env_token)
            creds = Credentials(
                token=token_info.get("token"),
                refresh_token=token_info.get("refresh_token"),
                token_uri=creds_info.get("token_uri"),
                client_id=creds_info.get("client_id"),
                client_secret=creds_info.get("client_secret"),
                scopes=SCOPES
            )
            if not creds.valid and creds.expired and creds.refresh_token:
                print("AGENT: Vercel token expired. Refreshing...")
                creds.refresh(Request())
        elif os.path.exists(TOKEN_FILE):
            print("AGENT: Loading Google credentials from local token.json file.")
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
            if not creds.valid and creds.expired and creds.refresh_token:
                print("AGENT: Local token expired. Refreshing...")
                creds.refresh(Request())
                with open(TOKEN_FILE, "w") as token:
                    token.write(creds.to_json())
        elif os.path.exists(CRED_FILE):
            print("AGENT: No token found. Running local auth flow...")
            flow = InstalledAppFlow.from_client_secrets_file(CRED_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
            with open(TOKEN_FILE, "w") as token:
                token.write(creds.to_json())
        else:
            print("ERROR: Cannot find Google credentials. App will not auth.")
            return

        if creds:
            self.creds = creds
            self.cal_service = build("calendar", "v3", credentials=creds, cache_discovery=False)
            self.people_service = build("people", "v1", credentials=creds, cache_discovery=False)
            self.gmail_service = build("gmail", "v1", credentials=creds, cache_discovery=False)
            print("AGENT: Google Calendar, People, and Gmail services are ready.")

    def create_event(self, title: str, start_iso: str, end_iso: str, description: str | None = None, attendees: List[str] = []) -> str:
        self._ensure()
        if not self.cal_service: return "ERROR: Google Calendar service not available."
       
        event_body = {
            "summary": title,
            "description": description or "",
            "start": {"dateTime": start_iso, "timeZone": "America/Los_Angeles"},
            "end": {"dateTime": end_iso, "timeZone": "America/Los_Angeles"},
            "attendees": [{"email": email} for email in attendees],
        }
       
        send_updates = "all" if attendees else "none"
       
        event = self.cal_service.events().insert(
            calendarId="primary",
            body=event_body,
            sendUpdates=send_updates
        ).execute()
       
        print(f"AGENT: Successfully created event '{title}'. Sent invites: {send_updates}")
        return event.get("id")

    def smart_schedule_event(self, title: str, start_time: datetime, duration_minutes: int, 
                           description: str | None = None, attendees: List[str] = [],
                           respect_user_time: bool = False, context: str = "") -> str:
        """
        Intelligently schedules an event with conflict resolution.
        - Detects conflicts
        - Uses AI to compare priorities
        - Auto-reschedules less important events
        """
        self._ensure()
        if not self.cal_service: return "ERROR: Google Calendar service not available."
        
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        # Check for conflicts
        conflicts = self.get_conflicting_events(start_time, end_time)
        
        if not conflicts:
            # No conflicts, schedule normally
            print(f"AGENT: No conflicts detected for '{title}', scheduling at {start_time.isoformat()}")
            return self.create_event(
                title=title,
                start_iso=start_time.isoformat(),
                end_iso=end_time.isoformat(),
                description=description,
                attendees=attendees
            )
        
        print(f"AGENT: Found {len(conflicts)} conflict(s) for '{title}' at {start_time.isoformat()}")
        
        # For each conflict, compare priorities
        for conflict in conflicts:
            conflict_title = conflict.get('summary', 'Untitled Event')
            conflict_id = conflict.get('id')
            
            # Build context for new meeting
            new_context = f"User-requested: {respect_user_time}\nAttendees: {len(attendees)}\nContext: {context}"
            
            # Compare priorities
            priority_result = compare_meeting_priorities(title, new_context, conflict)
            more_important = priority_result.get("more_important", "existing")
            reason = priority_result.get("reason", "")
            
            print(f"AGENT: Priority comparison - {more_important} is more important. Reason: {reason}")
            
            if more_important == "new":
                # New meeting is more important - reschedule the conflicting event
                print(f"AGENT: New meeting '{title}' is more important. Rescheduling '{conflict_title}'...")
                
                # Get conflict duration
                conflict_start = datetime.fromisoformat(conflict.get('start', {}).get('dateTime'))
                conflict_end = datetime.fromisoformat(conflict.get('end', {}).get('dateTime'))
                conflict_duration = int((conflict_end - conflict_start).total_seconds() / 60)
                
                # Find new slot for the conflicting event (after the new meeting)
                new_conflict_start = self.find_free_slot(end_time, conflict_duration, respect_user_time=False)
                new_conflict_end = new_conflict_start + timedelta(minutes=conflict_duration)
                
                # Reschedule the conflicting event
                if self.update_event_time(conflict_id, new_conflict_start, new_conflict_end):
                    print(f"AGENT: Successfully rescheduled '{conflict_title}' to {new_conflict_start.isoformat()}")
                    # Update STATE if this event is tracked
                    for task in STATE.tasks:
                        if task.calendarEventId == conflict_id:
                            task.dueDate = new_conflict_start
                            print(f"AGENT: Updated STATE task '{task.title}' to new time")
                            break
                else:
                    print(f"AGENT: Warning: Failed to reschedule '{conflict_title}', continuing anyway")
            else:
                # Existing event is more important - find new slot for new meeting
                print(f"AGENT: Existing meeting '{conflict_title}' is more important. Finding new slot for '{title}'...")
                # Find new slot after the conflicting event ends
                conflict_end = datetime.fromisoformat(conflict.get('end', {}).get('dateTime'))
                start_time = self.find_free_slot(conflict_end, duration_minutes, respect_user_time=False)
                end_time = start_time + timedelta(minutes=duration_minutes)
        
        # Schedule the new event at the final determined time
        print(f"AGENT: Scheduling '{title}' at {start_time.isoformat()}")
        return self.create_event(
            title=title,
            start_iso=start_time.isoformat(),
            end_iso=end_time.isoformat(),
            description=description,
            attendees=attendees
        )

    def delete_event(self, event_id: str):
        self._ensure()
        if not self.cal_service: return
        try:
            self.cal_service.events().delete(calendarId='primary', eventId=event_id, sendUpdates="all").execute()
            print(f"AGENT: Successfully deleted event '{event_id}' from Google Calendar.")
        except Exception as e:
            print(f"AGENT: Failed to delete event '{event_id}'. Error: {e}")

    def find_free_slot(self, start_time: datetime, duration_minutes: int, respect_user_time: bool = False) -> datetime:
        self._ensure()
        if not self.cal_service:
            print("AGENT: No GCal service, returning original time.")
            return start_time

        print(f"AGENT: Finding free slot for {duration_minutes} min after {start_time.isoformat()}")

        WORK_START_HOUR = 9
        WORK_END_HOUR = 18

        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=_get_now().tzinfo)

        # Only enforce work hours if this is NOT a user-specified time
        if not respect_user_time:
            if start_time.hour < WORK_START_HOUR:
                start_time = start_time.replace(hour=WORK_START_HOUR, minute=0)
            elif start_time.hour >= WORK_END_HOUR:
                next_day = start_time.date() + timedelta(days=1)
                start_time = datetime.combine(next_day, time(WORK_START_HOUR, 0))
                start_time = start_time.replace(tzinfo=_get_now().tzinfo)

        time_min = start_time.isoformat()
        time_max = (start_time + timedelta(days=3)).isoformat()
       
        try:
            events_result = self.cal_service.freebusy().query(body={
                "timeMin": time_min,
                "timeMax": time_max,
                "items": [{"id": "primary"}],
                "timeZone": "America/Los_Angeles"
            }).execute()
           
            busy_slots = events_result.get('calendars', {}).get('primary', {}).get('busy', [])
           
            current_time = start_time
           
            for _ in range(96):
                end_time = current_time + timedelta(minutes=duration_minutes)

                # Only check work hours if this is NOT a user-specified time
                if not respect_user_time:
                    if current_time.hour < WORK_START_HOUR or (end_time.hour > WORK_END_HOUR or (end_time.hour == WORK_END_HOUR and end_time.minute > 0)):
                        next_day = current_time.date() + timedelta(days=1)
                        current_time = datetime.combine(next_day, time(WORK_START_HOUR, 0))
                        current_time = current_time.replace(tzinfo=start_time.tzinfo)
                        continue

                is_free = True
                for slot in busy_slots:
                    slot_start = datetime.fromisoformat(slot['start'])
                    slot_end = datetime.fromisoformat(slot['end'])
                   
                    if (current_time < slot_end) and (end_time > slot_start):
                        is_free = False
                        current_time = slot_end
                        if current_time.minute % 5 != 0:
                            current_time = current_time + timedelta(minutes=(5 - current_time.minute % 5))
                        break
               
                if is_free:
                    print(f"AGENT: Found free slot! {current_time.isoformat()}")
                    return current_time
           
            print("AGENT: Could not find a free slot, returning original time.")
            return start_time

        except Exception as e:
            print(f"AGENT: Error in find_free_slot: {e}")
            return start_time

    def get_conflicting_events(self, start_time: datetime, end_time: datetime) -> List[dict]:
        """Gets all events that conflict with the given time range."""
        self._ensure()
        if not self.cal_service: return []
        
        try:
            # Use freebusy to quickly find busy slots
            events_result = self.cal_service.freebusy().query(body={
                "timeMin": start_time.isoformat(),
                "timeMax": end_time.isoformat(),
                "items": [{"id": "primary"}],
                "timeZone": "America/Los_Angeles"
            }).execute()
            
            busy_slots = events_result.get('calendars', {}).get('primary', {}).get('busy', [])
            if not busy_slots:
                return []
            
            # Get all events in the time range with a single API call
            events = self.cal_service.events().list(
                calendarId='primary',
                timeMin=start_time.isoformat(),
                timeMax=end_time.isoformat(),
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            conflicting_events = []
            for event in events.get('items', []):
                event_start_str = event.get('start', {}).get('dateTime')
                event_end_str = event.get('end', {}).get('dateTime')
                
                if event_start_str and event_end_str:
                    evt_start = datetime.fromisoformat(event_start_str)
                    evt_end = datetime.fromisoformat(event_end_str)
                    
                    # Check for actual overlap
                    if (start_time < evt_end) and (end_time > evt_start):
                        conflicting_events.append(event)
            
            return conflicting_events
        except Exception as e:
            print(f"AGENT: Error getting conflicting events: {e}")
            return []

    def update_event_time(self, event_id: str, new_start: datetime, new_end: datetime):
        """Updates an event's time and sends updates to attendees."""
        self._ensure()
        if not self.cal_service: return False
        
        try:
            # Get existing event
            event = self.cal_service.events().get(calendarId='primary', eventId=event_id).execute()
            
            # Update times
            event['start'] = {"dateTime": new_start.isoformat(), "timeZone": "America/Los_Angeles"}
            event['end'] = {"dateTime": new_end.isoformat(), "timeZone": "America/Los_Angeles"}
            
            # Add note about rescheduling
            original_desc = event.get('description', '')
            reschedule_note = "\n\n[Auto-rescheduled by FlowPilot due to conflict]"
            event['description'] = original_desc + reschedule_note
            
            # Update event
            updated_event = self.cal_service.events().update(
                calendarId='primary',
                eventId=event_id,
                body=event,
                sendUpdates='all'
            ).execute()
            
            print(f"AGENT: Successfully rescheduled event '{event.get('summary', 'Untitled')}' to {new_start.isoformat()}")
            return True
        except Exception as e:
            print(f"AGENT: Error rescheduling event: {e}")
            return False

    def find_event_by_title_and_contact(self, title_keywords: str, contact_name: Optional[str] = None) -> Optional[dict]:
        """Finds an existing calendar event matching title keywords and optionally contact."""
        self._ensure()
        if not self.cal_service: return None
        
        try:
            # Get upcoming events
            now = datetime.utcnow().isoformat() + "Z"
            events = self.cal_service.events().list(
                calendarId='primary',
                timeMin=now,
                maxResults=100,
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            # Normalize title keywords - remove "FlowPilot:" prefix if present, lowercase
            title_lower = title_keywords.lower().replace("flowpilot:", "").strip()
            title_words = set(title_lower.split())
            contact_lower = contact_name.lower() if contact_name else None
            
            best_match = None
            best_score = 0
            
            for event in events.get('items', []):
                event_title = event.get('summary', '').lower().replace("flowpilot:", "").strip()
                event_desc = event.get('description', '').lower()
                
                # Calculate title match score (how many keywords match)
                event_words = set(event_title.split())
                title_match_score = len(title_words.intersection(event_words))
                
                # Check contact match if provided
                contact_match = True
                if contact_lower:
                    # Check in attendees
                    attendees = event.get('attendees', [])
                    contact_match = any(
                        contact_lower in attendee.get('email', '').lower() 
                        or contact_lower in attendee.get('displayName', '').lower()
                        for attendee in attendees
                    )
                    # Also check in description/title
                    if not contact_match:
                        contact_match = contact_lower in event_desc or contact_lower in event_title
                
                # Combined score: title match + contact match bonus
                score = title_match_score
                if contact_match:
                    score += 1
                
                # Require at least 2 matching words or 1 word + contact match
                if score > best_score and (title_match_score >= 2 or (title_match_score >= 1 and contact_match)):
                    best_match = event
                    best_score = score
            
            if best_match:
                print(f"AGENT: Found best matching event: '{best_match.get('summary')}' (score: {best_score})")
                return best_match
            
            return None
        except Exception as e:
            print(f"AGENT: Error finding event: {e}")
            import traceback
            traceback.print_exc()
            return None

    def list_upcoming_events(self, maxResults: int = 50) -> List[dict]:
        self._ensure()
        if not self.cal_service: return []
        now = datetime.utcnow().isoformat() + "Z"
        events_result = (
            self.cal_service.events()
            .list(calendarId="primary", timeMin=now, maxResults=maxResults, singleEvents=True, orderBy="startTime")
            .execute()
        )
        return events_result.get("items", [])

    def sync_google_contacts(self, contacts: Contacts, db: Session):
        """Syncs Google Contacts to the database."""
        self._ensure()
        if not self.people_service:
            print("ERROR: Google People service not available.")
            return
        print("AGENT: Syncing Google Contacts...")
        try:
            results = self.people_service.people().connections().list(
                resourceName='people/me', pageSize=500, personFields='names,emailAddresses'
            ).execute()
            connections = results.get('connections', [])
            count = 0
            for person in connections:
                names = person.get('names', [])
                emails = person.get('emailAddresses', [])
                if names and emails:
                    name = names[0].get('displayName')
                    email = emails[0].get('value')
                    if name and email:
                        contacts.learn(name.lower(), email, db)
                        first_name = name.split(' ')[0]
                        contacts.learn(first_name.lower(), email, db)
                        count += 1
            print(f"AGENT: Synced {count} contacts from Google.")
        except Exception as e:
            print(f"AGENT: Error syncing Google Contacts: {e}")

    def get_or_create_label(self, label_name: str) -> Optional[str]:
        """Gets or creates a Gmail label and returns its ID."""
        self._ensure()
        if not self.gmail_service:
            return None

        try:
            # Check if label already exists
            results = self.gmail_service.users().labels().list(userId='me').execute()
            labels = results.get('labels', [])

            for label in labels:
                if label['name'] == label_name:
                    print(f"AGENT: Found existing label '{label_name}' with ID {label['id']}")
                    return label['id']

            # Create label if it doesn't exist
            label_object = {
                'name': label_name,
                'labelListVisibility': 'labelShow',
                'messageListVisibility': 'show'
            }
            created_label = self.gmail_service.users().labels().create(userId='me', body=label_object).execute()
            print(f"AGENT: Created new label '{label_name}' with ID {created_label['id']}")
            return created_label['id']

        except Exception as e:
            print(f"AGENT: Error getting/creating label: {e}")
            return None

    def mark_email_as_processed(self, message_id: str, label_id: str):
        """Marks an email with the FlowPilot/Processed label."""
        self._ensure()
        if not self.gmail_service or not label_id:
            return False

        try:
            self.gmail_service.users().messages().modify(
                userId='me',
                id=message_id,
                body={'addLabelIds': [label_id]}
            ).execute()
            return True
        except Exception as e:
            print(f"AGENT: Error marking email as processed: {e}")
            return False

    def sync_gmail(self, completed_hashes: List[str]) -> List[Task]:
        """Syncs Gmail, checking against completed hashes and marking processed emails."""
        self._ensure()
        if not self.gmail_service:
            print("ERROR: Google Gmail service not available.")
            return []

        print("AGENT: Syncing Gmail...")
        try:
            # Get or create the FlowPilot/Processed label
            processed_label_id = self.get_or_create_label("FlowPilot/Processed")

            # Exclude emails with FlowPilot/Processed label
            query = "-category:(promotions OR social OR forums) -label:FlowPilot/Processed"
            results = self.gmail_service.users().messages().list(userId='me', maxResults=20, q=query).execute()
            messages = results.get('messages', [])

            if not messages:
                print("AGENT: No unprocessed Gmail messages found.")
                return []

            email_list_str = ""
            message_ids = []

            for msg in messages:
                msg_data = self.gmail_service.users().messages().get(userId='me', id=msg['id'], format='metadata', metadataHeaders=['subject', 'from']).execute()
                payload = msg_data.get('payload', {})
                headers = payload.get('headers', [])
                snippet = msg_data.get('snippet', '')

                subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), 'No Subject')
                sender = next((h['value'] for h in headers if h['name'].lower() == 'from'), 'No Sender')

                email_list_str += f"From: {sender}\nSubject: {subject}\nSnippet: {snippet}\n---\n"
                message_ids.append(msg['id'])

            tasks = parse_gmail_tasks(email_list_str, completed_hashes)

            # Mark ALL checked emails as processed (even if no tasks extracted)
            # This prevents re-processing spam, newsletters, or already-completed tasks
            if processed_label_id and message_ids:
                print(f"AGENT: Marking {len(message_ids)} emails as processed...")
                for msg_id in message_ids:
                    self.mark_email_as_processed(msg_id, processed_label_id)

            return tasks

        except Exception as e:
            print(f"AGENT: Error syncing Gmail: {e}")
            return []

    def search_emails(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """Search Gmail for emails matching query and return detailed content."""
        self._ensure()
        if not self.gmail_service:
            print("ERROR: Gmail service not available.")
            return []

        # Enhance query to prioritize recent emails (last 30 days)
        enhanced_query = f"{query} newer_than:30d"
        print(f"AGENT: Searching Gmail for: '{enhanced_query}'")

        try:
            # Search for messages
            results = self.gmail_service.users().messages().list(
                userId='me',
                q=enhanced_query,
                maxResults=max_results
            ).execute()

            messages = results.get('messages', [])
            email_threads = []

            for msg in messages:
                # Get full message details
                msg_data = self.gmail_service.users().messages().get(
                    userId='me',
                    id=msg['id'],
                    format='full'
                ).execute()

                payload = msg_data.get('payload', {})
                headers = payload.get('headers', [])

                # Extract headers
                subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), 'No Subject')
                sender = next((h['value'] for h in headers if h['name'].lower() == 'from'), 'Unknown')
                date = next((h['value'] for h in headers if h['name'].lower() == 'date'), '')

                # Extract body
                body = ""
                if 'parts' in payload:
                    for part in payload['parts']:
                        if part['mimeType'] == 'text/plain':
                            if 'data' in part['body']:
                                body = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8')
                                break
                elif 'body' in payload and 'data' in payload['body']:
                    body = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8')

                snippet = msg_data.get('snippet', '')

                email_threads.append({
                    'id': msg['id'],
                    'subject': subject,
                    'from': sender,
                    'date': date,
                    'snippet': snippet,
                    'body': body[:5000] if body else snippet  # Increased limit for better context
                })

            print(f"AGENT: Found {len(email_threads)} emails")
            return email_threads

        except Exception as e:
            print(f"AGENT: Error searching Gmail: {e}")
            return []

    def send_email(self, to: str, subject: str, body: str) -> bool:
        """Send an email via Gmail API."""
        self._ensure()
        if not self.gmail_service:
            print("ERROR: Gmail service not available.")
            return False

        try:
            # Create message
            message = MIMEText(body)
            message['to'] = to
            message['subject'] = subject
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

            send_message = {'raw': raw}
            self.gmail_service.users().messages().send(
                userId='me',
                body=send_message
            ).execute()

            print(f"AGENT: Successfully sent email to {to}")
            return True

        except Exception as e:
            print(f"AGENT: Error sending email: {e}")
            return False

# -----------------------------------------------------------------
# END: google_services.py
# START: canvas_ics.py
# -----------------------------------------------------------------

def import_canvas_ics(ics_url: str, state: AppState, completed_hashes: List[str]) -> int:
    """Imports Canvas, checking against completed hashes."""
    try:
        r = requests.get(ics_url, timeout=15)
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"Failed to fetch ICS url: {e}")
        return 0
    cal = Calendar.from_ical(r.content)
    added = 0
    for component in cal.walk():
        if component.name == "VEVENT":
            title = str(component.get("summary"))
           
            task_hash = get_task_hash(title)
            if task_hash in completed_hashes:
                continue
           
            dtstart = component.get("dtstart").dt
            due = dtstart if isinstance(dtstart, datetime) else None
            if not due: continue
           
            if due.tzinfo is None:
                try:
                    due = due.replace(tzinfo=_get_now().tzinfo)
                except Exception:
                    due = due.replace(tzinfo=timedelta(0))

            task_id = f"ics-{hash(title+str(due))}"
            duration = 60
            if component.get("dtend"):
                dtend = component.get("dtend").dt
                duration = int((dtend - dtstart).total_seconds() / 60)
            t = Task(
                id=task_id, title=title, dueDate=due, duration=duration,
                planDay="unscheduled", isExternal=True,
                persistentHash=task_hash
            )
            if not any(x.id == t.id for x in state.tasks):
                state.tasks.append(t)
                added += 1
    return added

# -----------------------------------------------------------------
# END: canvas_ics.py
# START: FastAPI App
# -----------------------------------------------------------------

app = FastAPI(title="FlowPilot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Create database tables on startup ---
@app.on_event("startup")
def on_startup():
    print("AGENT: Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("AGENT: Database tables created.")

# --- Global state is now just for the single session ---
STATE = AppState()
CONTACTS = Contacts()
GOOGLE = GoogleServices()

# --- Agent Flows (Now using DB) ---

def run_agent_flow(text: str):
    """Handles parsing and executing a single voice command."""
    db = SessionLocal()
    try:
        print(f"AGENT: Received text: '{text}'")
        new_tasks, update_requests = parse_into_tasks(text, contacts=CONTACTS, db=db)
        
        # Handle update requests first
        if update_requests:
            print(f"AGENT: Processing {len(update_requests)} update request(s)...")
            for update_req in update_requests:
                try:
                    title = update_req["title"]
                    contact_name = update_req.get("contact_name")
                    new_due = update_req.get("new_due")
                    new_duration = update_req.get("new_duration", 60)
                    
                    # Resolve contact if needed
                    contact_email = None
                    if contact_name:
                        email_info = CONTACTS.find(contact_name.lower(), db)
                        if email_info:
                            contact_email = email_info['email']
                    
                    # First check STATE tasks for matching task
                    matching_task = None
                    title_lower = title.lower()
                    for task in STATE.tasks:
                        task_title_lower = task.title.lower()
                        # Check if titles match (accounting for variations)
                        if any(word in task_title_lower for word in title_lower.split() if len(word) > 2):
                            if contact_name:
                                # Check contact match
                                if task.contactName and contact_name.lower() == task.contactName.lower():
                                    matching_task = task
                                    break
                            else:
                                # No contact specified, match by title
                                matching_task = task
                                break
                    
                    existing_event = None
                    event_id = None
                    
                    if matching_task and matching_task.calendarEventId:
                        # Found matching task with event ID - get the event
                        try:
                            existing_event = GOOGLE.cal_service.events().get(
                                calendarId='primary',
                                eventId=matching_task.calendarEventId
                            ).execute()
                            event_id = matching_task.calendarEventId
                            print(f"AGENT: Found existing task '{matching_task.title}' with event ID.")
                        except Exception as e:
                            print(f"AGENT: Could not fetch event for task: {e}")
                            existing_event = None
                    
                    # If not found in STATE, search calendar
                    if not existing_event:
                        existing_event = GOOGLE.find_event_by_title_and_contact(title, contact_email)
                        
                        if not existing_event:
                            # Try finding by title only (contact might be in different format)
                            existing_event = GOOGLE.find_event_by_title_and_contact(title, None)
                        
                        if existing_event:
                            event_id = existing_event.get('id')
                    
                    if existing_event:
                        print(f"AGENT: Found existing event '{existing_event.get('summary')}' to update.")
                        
                        # Calculate new time
                        if new_due:
                            new_start = new_due
                            new_end = new_due + timedelta(minutes=new_duration)
                            
                            # Use smart scheduling to handle conflicts
                            print(f"AGENT: Updating event to {new_start.isoformat()}")
                            
                            # Check for conflicts at new time
                            conflicts = GOOGLE.get_conflicting_events(new_start, new_end)
                            if conflicts:
                                # Remove self from conflicts
                                conflicts = [c for c in conflicts if c.get('id') != event_id]
                            
                            if conflicts:
                                print(f"AGENT: Found conflicts at new time, using smart scheduling...")
                                # Use smart scheduling which will handle conflicts
                                temp_event_id = GOOGLE.smart_schedule_event(
                                    title=existing_event.get('summary', title),
                                    start_time=new_start,
                                    duration_minutes=new_duration,
                                    description=existing_event.get('description', ''),
                                    attendees=[a.get('email') for a in existing_event.get('attendees', [])],
                                    respect_user_time=True,
                                    context=f"Rescheduled: {title}"
                                )
                                # If smart scheduling created a new event (due to conflicts), delete old one
                                if temp_event_id and temp_event_id != event_id:
                                    GOOGLE.delete_event(event_id)
                                    print(f"AGENT: Deleted old event and created new one at optimized time.")
                                    # Update STATE
                                    if matching_task:
                                        matching_task.calendarEventId = temp_event_id
                                        matching_task.dueDate = new_start
                                        matching_task.duration = new_duration
                                    else:
                                        # Find task by event ID
                                        for task in STATE.tasks:
                                            if task.calendarEventId == event_id:
                                                task.calendarEventId = temp_event_id
                                                task.dueDate = new_start
                                                task.duration = new_duration
                                                break
                                else:
                                    # Just update the existing event
                                    GOOGLE.update_event_time(event_id, new_start, new_end)
                                    # Update STATE
                                    if matching_task:
                                        matching_task.dueDate = new_start
                                        matching_task.duration = new_duration
                                    else:
                                        for task in STATE.tasks:
                                            if task.calendarEventId == event_id:
                                                task.dueDate = new_start
                                                task.duration = new_duration
                                                break
                            else:
                                # No conflicts, just update
                                GOOGLE.update_event_time(event_id, new_start, new_end)
                                # Update STATE
                                if matching_task:
                                    matching_task.dueDate = new_start
                                    matching_task.duration = new_duration
                                else:
                                    for task in STATE.tasks:
                                        if task.calendarEventId == event_id:
                                            task.dueDate = new_start
                                            task.duration = new_duration
                                            break
                        else:
                            print(f"AGENT: No new time specified for update, skipping.")
                    else:
                        print(f"AGENT: Could not find existing event matching '{title}' with contact '{contact_name}'. Creating new event instead.")
                        # Fall through to create as new task if not found
                        if update_req.get("needs_clarification"):
                            # Add as task requiring clarification
                            new_tasks.append(Task(
                                id=str(uuid.uuid4()),
                                title=title,
                                dueDate=new_due,
                                duration=new_duration,
                                planDay="unscheduled",
                                needsClarification=True,
                                pendingQuestions=update_req.get("pending_questions", []),
                                contactName=contact_name,
                                persistentHash=get_task_hash(title)
                            ))
                        else:
                            # Add as regular task
                            new_tasks.append(Task(
                                id=str(uuid.uuid4()),
                                title=title,
                                dueDate=new_due,
                                duration=new_duration,
                                planDay="unscheduled",
                                needsClarification=False,
                                pendingQuestions=[],
                                contactName=contact_name,
                                persistentHash=get_task_hash(title)
                            ))
                except Exception as e:
                    print(f"AGENT: Failed to process update request: {e}")
                    import traceback
                    traceback.print_exc()
        
        if not new_tasks and not update_requests:
            print("AGENT: No tasks or updates parsed.")
            return

        if new_tasks:
            print(f"AGENT: Parsed {len(new_tasks)} new tasks.")
            STATE.tasks.extend(new_tasks)

            print("AGENT: Executing actions (Google Calendar)...")
            tasks_to_schedule = [t for t in new_tasks if not t.needsClarification]

            for task in tasks_to_schedule:
                try:
                    attendees = []
                    is_reminder = False

                    title_lower = task.title.lower()
                    if title_lower.startswith("email") or title_lower.startswith("call"):
                        task_duration = task.duration if task.duration is not None else 15
                        is_reminder = True
                    else:
                        task_duration = task.duration if task.duration is not None else 60
                        if task.contactName:
                            email_info = CONTACTS.find(task.contactName.lower(), db)
                            if email_info:
                                attendees.append(email_info['email'])
                                print(f"AGENT: Found contact for meeting: {email_info['email']}")
                            else:
                                print(f"AGENT: WARNING: Meeting scheduled but contact '{task.contactName}' not found.")

                    if task.dueDate:
                        start_time = task.dueDate
                        # User specified exact time - use smart scheduling with conflict resolution
                        print(f"AGENT: Scheduling '{task.title}' at user-specified time {start_time.isoformat()}")
                        event_id = GOOGLE.smart_schedule_event(
                            title=f"FlowPilot: {task.title}",
                            start_time=start_time,
                            duration_minutes=task_duration,
                            description=f"Task ID: {task.id}",
                            attendees=attendees,
                            respect_user_time=True,
                            context=f"User-requested meeting: {task.title}"
                        )
                    else:
                        # No time specified - find next available work hour slot
                        start_time = GOOGLE.find_free_slot(_get_now(), task_duration, respect_user_time=False)
                        print(f"AGENT: Scheduling '{task.title}' at auto-found time {start_time.isoformat()}")
                        event_id = GOOGLE.smart_schedule_event(
                            title=f"FlowPilot: {task.title}",
                            start_time=start_time,
                            duration_minutes=task_duration,
                            description=f"Task ID: {task.id}",
                            attendees=attendees,
                            respect_user_time=False,
                            context=f"Auto-scheduled task: {task.title}"
                        )
                    
                    # Get the actual scheduled time from the event
                    if event_id and event_id != "ERROR: Google Calendar service not available.":
                        try:
                            event = GOOGLE.cal_service.events().get(calendarId='primary', eventId=event_id).execute()
                            event_start = event.get('start', {}).get('dateTime')
                            if event_start:
                                final_start_time = datetime.fromisoformat(event_start)
                                task.dueDate = final_start_time
                                print(f"AGENT: Task '{task.title}' scheduled at {final_start_time.isoformat()}")
                        except Exception as e:
                            print(f"AGENT: Could not fetch event time: {e}")
                            # Fallback to original time
                            task.dueDate = start_time if task.dueDate else start_time
                    else:
                        print(f"AGENT: ERROR: Failed to create event for '{task.title}'. Event ID: {event_id}")
                    
                    task.calendarEventId = event_id

                except Exception as e:
                    print(f"AGENT: Failed to schedule task '{task.title}'. Error: {e}")
                    import traceback
                    traceback.print_exc()

        simple_plan(STATE)
        print("AGENT: Voice flow complete.")
    except Exception as e:
        print(f"AGENT: CRITICAL ERROR in run_agent_flow: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


def run_full_sync(canvas_url: str):
    """This is the new "hands-off" flow. It syncs everything."""
    db = SessionLocal()
    try:
        print("AGENT: --- Starting Full Auto-Sync ---")

        # 1. Sync Contacts to the database
        GOOGLE.sync_google_contacts(CONTACTS, db)

        completed_hashes = load_completed_tasks(db)

        # 2. Sync Google Calendar
        events = GOOGLE.list_upcoming_events()
        now = _get_now()
        added_gcal = 0
        for event in events:
            title = event.get('summary', 'Untitled Event')
            start_time, end_time = None, None

            if event.get('start', {}).get('date'):
                start_date = date.fromisoformat(event['start']['date'])
                end_date = date.fromisoformat(event['end']['date']) - timedelta(days=1)

                if start_date <= now.date() <= end_date:
                    start_time = now.replace(hour=9, minute=0)
                    end_time = now.replace(hour=17, minute=0)
                elif start_date == (now + timedelta(days=1)).date():
                    start_time = (now + timedelta(days=1)).replace(hour=9, minute=0)
                    end_time = (now + timedelta(days=1)).replace(hour=17, minute=0)
                else:
                    continue

            elif event.get('start', {}).get('dateTime'):
                start_time = datetime.fromisoformat(event['start']['dateTime'])
                end_time = datetime.fromisoformat(event['end']['dateTime'])

            if not start_time or not end_time:
                continue

            duration = int((end_time - start_time).total_seconds() / 60)
            task_id = event.get('id')
            if not task_id: continue

            if not any(x.id == task_id for x in STATE.tasks):
                is_external = not title.startswith("FlowPilot:")
                task_hash = get_task_hash(title)

                if task_hash in completed_hashes:
                    continue

                task = Task(
                    id=task_id, title=title, dueDate=start_time, duration=duration,
                    planDay="unscheduled", isExternal=is_external,
                    calendarEventId=task_id if not is_external else None,
                    persistentHash=task_hash
                )
                STATE.tasks.append(task)
                added_gcal += 1
        print(f"AGENT: Synced {added_gcal} new external events from Google Calendar.")

        # 3. Sync Canvas
        if canvas_url and "YOUR_CALENDAR_ICS_URL_HERE" not in canvas_url:
            added_canvas = import_canvas_ics(canvas_url, STATE, completed_hashes)
            print(f"AGENT: Synced {added_canvas} new tasks from Canvas.")
        else:
            print("AGENT: Skipping Canvas sync (no URL provided).")

        # 4. Sync Gmail
        gmail_tasks = GOOGLE.sync_gmail(completed_hashes)
        gmail_added = 0
        if gmail_tasks:
            for task in gmail_tasks:
                is_duplicate = False
                for existing_task in STATE.tasks:
                    if (existing_task.persistentHash == task.persistentHash):
                        is_duplicate = True
                        break

                if not is_duplicate:
                    STATE.tasks.append(task)
                    gmail_added += 1
            print(f"AGENT: Synced {gmail_added} new tasks from Gmail.")

        # 5. AI PLANNER
        tasks_to_plan = [t for t in STATE.tasks if t.dueDate is None and t.planDay == "unscheduled" and not t.needsClarification]

        calendar_context = "\n".join([f"- {t.title} (due: {t.dueDate.isoformat()})" for t in STATE.tasks if t.dueDate])

        if tasks_to_plan:
            print(f"AGENT: Found {len(tasks_to_plan)} tasks with no deadline. Asking AI to plan them...")
            for task in tasks_to_plan:
                ai_due_date = get_ai_deadline(task.title, calendar_context)
                if ai_due_date:
                    task.dueDate = ai_due_date
                    print(f"AGENT: AI auto-scheduled '{task.title}' for {ai_due_date.isoformat()}")

        # 6. Schedule ALL tasks that just received an AI deadline
        tasks_to_schedule = [t for t in tasks_to_plan if t.dueDate]
        gmail_tasks_with_dates = [t for t in gmail_tasks if t.dueDate and t not in tasks_to_schedule]
        tasks_to_schedule.extend(gmail_tasks_with_dates)

        print(f"AGENT: Found {len(tasks_to_schedule)} tasks to auto-schedule on calendar...")

        for task in tasks_to_schedule:
            try:
                start_time = task.dueDate
                task_duration = task.duration if task.duration is not None else 60

                event_id = GOOGLE.smart_schedule_event(
                    title=f"FlowPilot: {task.title}",
                    start_time=start_time,
                    duration_minutes=task_duration,
                    description=f"Task ID: {task.id} (Auto-scheduled)",
                    attendees=[],
                    respect_user_time=False,
                    context=f"Auto-scheduled from sync: {task.title}"
                )
                
                # Get the actual scheduled time from the event
                if event_id and event_id != "ERROR: Google Calendar service not available.":
                    try:
                        event = GOOGLE.cal_service.events().get(calendarId='primary', eventId=event_id).execute()
                        event_start = event.get('start', {}).get('dateTime')
                        if event_start:
                            final_start_time = datetime.fromisoformat(event_start)
                            task.dueDate = final_start_time
                    except Exception as e:
                        print(f"AGENT: Could not fetch event time: {e}")
                        task.dueDate = start_time
                
                task.calendarEventId = event_id
            except Exception as e:
                print(f"AGENT: Failed to schedule auto-task '{task.title}'. Error: {e}")
   
        # 7. Final plan
        simple_plan(STATE)
        print("AGENT: --- Full Auto-Sync Complete ---")
    finally:
        db.close()


# --- API ENDPOINTS (Now use `Depends(get_db)`) ---

@app.get("/api")
async def root():
    return {"message": "FlowPilot API is running"}

@app.get("/api/demo_state", response_model=AppState)
async def demo_state():
    """Returns the current state *after* re-running the planner."""
    simple_plan(STATE)
    return STATE

@app.post("/api/sync_all")
async def sync_all(body: IcsBody, background_tasks: BackgroundTasks):
    """Syncs Contacts, GCal, Gmail, and Canvas."""
    # Clear the in-memory state for this new sync
    STATE.tasks = []
    background_tasks.add_task(run_full_sync, body.url)
    return {"ok": True, "message": "Full sync started."}

@app.post("/api/parse_and_plan")
async def parse_and_plan(body: AgentTextBody, background_tasks: BackgroundTasks):
    """Handles a single voice command."""
    background_tasks.add_task(run_agent_flow, body.text)
    return {"ok": True, "message": "Agent flow started."}

@app.post("/api/delete_task")
async def delete_task(body: DeleteBody, background_tasks: BackgroundTasks):
    """Deletes a task and adds it to the completed list."""
    print(f"AGENT: Received request to delete task {body.taskId}")
    task_to_delete = None
    for task in STATE.tasks:
        if task.id == body.taskId:
            task_to_delete = task
            break
    if task_to_delete:
        STATE.tasks.remove(task_to_delete)

        # Always generate/save hash to prevent re-adding
        task_hash = task_to_delete.persistentHash
        if not task_hash:
            # Generate hash if missing (shouldn't happen, but safety check)
            task_hash = get_task_hash(task_to_delete.title)
        background_tasks.add_task(save_completed_task, task_hash)
        print(f"AGENT: Added hash {task_hash} to completed list for task '{task_to_delete.title}'.")

        if not task_to_delete.isExternal and task_to_delete.calendarEventId:
            background_tasks.add_task(GOOGLE.delete_event, task_to_delete.calendarEventId)

        return {"ok": True, "message": "Task deleted."}
    return {"ok": False, "message": "Task not found."}

@app.post("/api/clarify")
async def clarify(body: ClarifyBody, background_tasks: BackgroundTasks):
    task_found = False
    for t in STATE.tasks:
        if t.id == body.taskID and t.needsClarification:
            original_question = next((q for q in t.pendingQuestions if q.startswith("Who is")), None)
            if original_question:
                t.pendingQuestions = []
                t.needsClarification = False
                task_found = True

                name_match = re.search(r"Who is (.*?)\?", original_question)

                if name_match:
                    name = name_match.group(1)
                    # Save contact in background task
                    cloned_task = t.copy(deep=True)
                    cloned_task.contactName = name
                    background_tasks.add_task(schedule_clarified_task, cloned_task, body.answer, name)

                break

    if not task_found:
        return {"ok": False, "message": "Task not found"}

    return {"ok": True}

def schedule_clarified_task(task: Task, email: str, contact_name: str):
    """This runs in the background to schedule a task *after* it's been clarified."""
    db = SessionLocal()
    try:
        print(f"AGENT: Scheduling clarified task: {task.title}")

        # First, save the contact
        CONTACTS.learn(contact_name.lower(), email, db)

        attendees = []
        is_reminder = False

        title_lower = task.title.lower()
        if title_lower.startswith("email") or title_lower.startswith("call"):
            task_duration = task.duration if task.duration is not None else 15
            is_reminder = True
        else:
            task_duration = task.duration if task.duration is not None else 60
            attendees.append(email)

        if task.dueDate:
            start_time = task.dueDate
            # User specified exact time - use smart scheduling
            event_id = GOOGLE.smart_schedule_event(
                title=f"FlowPilot: {task.title}",
                start_time=start_time,
                duration_minutes=task_duration,
                description=f"Task ID: {task.id}",
                attendees=attendees,
                respect_user_time=True,
                context=f"Clarified user-requested meeting: {task.title}"
            )
        else:
            # No time specified - find next available work hour slot
            start_time = GOOGLE.find_free_slot(_get_now(), task_duration, respect_user_time=False)
            event_id = GOOGLE.smart_schedule_event(
                title=f"FlowPilot: {task.title}",
                start_time=start_time,
                duration_minutes=task_duration,
                description=f"Task ID: {task.id}",
                attendees=attendees,
                respect_user_time=False,
                context=f"Clarified auto-scheduled meeting: {task.title}"
            )

        # Get the actual scheduled time from the event
        final_start_time = start_time
        if event_id and event_id != "ERROR: Google Calendar service not available.":
            try:
                event = GOOGLE.cal_service.events().get(calendarId='primary', eventId=event_id).execute()
                event_start = event.get('start', {}).get('dateTime')
                if event_start:
                    final_start_time = datetime.fromisoformat(event_start)
            except Exception as e:
                print(f"AGENT: Could not fetch event time: {e}")

        for t in STATE.tasks:
            if t.id == task.id:
                t.calendarEventId = event_id
                t.dueDate = final_start_time
                t.needsClarification = False
                break

        simple_plan(STATE)
        print(f"AGENT: Clarified task '{task.title}' scheduled successfully.")

    except Exception as e:
        print(f"AGENT: Failed to schedule clarified task. Error: {e}")
    finally:
        db.close()

# -----------------------------------------------------------------
# EMAIL AGENT ENDPOINTS
# -----------------------------------------------------------------

@app.post("/api/draft_email")
async def draft_email(body: DraftEmailBody):
    """Drafts an email by searching context and using LLM."""
    try:
        # 1. Resolve contact email
        db = SessionLocal()
        try:
            contact_info = CONTACTS.find(body.to_name.lower(), db)
            if not contact_info:
                return {"ok": False, "message": f"Contact '{body.to_name}' not found. Please add their email first."}
            to_email = contact_info['email']
        finally:
            db.close()

        # 2. Search emails for context
        search_query = body.purpose
        emails = GOOGLE.search_emails(search_query, max_results=5)

        if not emails:
            return {"ok": False, "message": f"No emails found about '{body.purpose}'. Cannot draft without context."}

        # 3. Extract context using LLM
        context = extract_email_context(emails, body.purpose)

        # 4. Draft email using LLM
        draft = draft_email_with_context(body.to_name, body.purpose, context, body.tone)

        return {
            "ok": True,
            "to_email": to_email,
            "to_name": body.to_name,
            "subject": draft["subject"],
            "body": draft["body"],
            "context_used": len(emails),
            "context_summary": context[:200] + "..." if len(context) > 200 else context
        }

    except Exception as e:
        print(f"Error in draft_email: {e}")
        return {"ok": False, "message": f"Error: {str(e)}"}

@app.post("/api/send_email")
async def send_email(body: SendEmailBody):
    """Sends an email via Gmail API."""
    try:
        success = GOOGLE.send_email(body.to_email, body.subject, body.body)

        if success:
            return {"ok": True, "message": f"Email sent to {body.to_email}"}
        else:
            return {"ok": False, "message": "Failed to send email"}

    except Exception as e:
        print(f"Error in send_email: {e}")
        return {"ok": False, "message": f"Error: {str(e)}"}