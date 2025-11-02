# FlowPilot - AI Calendar Agent

FlowPilot is an AI-powered calendar assistant that manages your schedule using natural language. It integrates with Gmail, Google Calendar, and Google Contacts to automatically schedule meetings, track tasks, and manage your time intelligently.

## Features

- **Natural Language Processing**: Schedule tasks with simple commands like "schedule a meeting with John next Friday at 2pm"
- **Smart Scheduling**: Automatically finds free slots and handles conflicts
- **Gmail Integration**: Extracts actionable tasks from your emails
- **Google Calendar Sync**: Two-way sync with your Google Calendar
- **Contact Learning**: Remembers contacts and their email addresses
- **AI Planning**: Estimates deadlines for tasks without explicit due dates
- **Meeting Invites**: Automatically sends calendar invites to attendees
- **Canvas/ICS Import**: Sync tasks from Canvas or any ICS calendar feed

## Tech Stack

- **Backend**: Python FastAPI, Groq LLM, SQLAlchemy
- **Frontend**: Vanilla JavaScript
- **Database**: PostgreSQL (Vercel) with SQLite fallback for local development
- **APIs**: Google Calendar API, Gmail API, Google People API
- **Deployment**: Vercel

## Prerequisites

- Python 3.9+
- Google Cloud Project with Calendar, Gmail, and People APIs enabled
- Groq API key
- (Optional) Vercel account for deployment

## Local Development Setup

### 1. Clone and Install Dependencies

```bash
cd yc_proj
pip install -r requirements.txt
```

### 2. Set Up Google API Credentials

#### a. Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Enable the following APIs:
   - Google Calendar API
   - Gmail API
   - Google People API (for Contacts)

#### b. Create OAuth 2.0 Credentials

1. Go to "APIs & Services" > "Credentials"
2. Click "Create Credentials" > "OAuth client ID"
3. Choose "Desktop app" as the application type
4. Download the credentials JSON file
5. Save it as `backend/credentials.json`

### 3. Set Up Environment Variables

```bash
# Copy the example file
cp .env.example .env

# Edit .env and add your API keys
nano .env
```

Add your Groq API key:
```
GROQ_API_KEY=your_groq_api_key_here
```

Get your Groq API key from: https://console.groq.com/keys

### 4. (Optional) Configure Canvas/ICS Sync

If you want to sync tasks from Canvas or another calendar:

1. Get your calendar's ICS URL
2. Open `frontend/app.js`
3. Set `DEMO_CALENDAR_ICS_URL` on line 7 to your ICS URL

### 5. Run the Application

```bash
# Start the backend server
cd backend
python -m uvicorn main:app --reload --port 8000
```

In a new terminal, serve the frontend:
```bash
# Serve the frontend
cd frontend
python -m http.server 3000
```

Open your browser to `http://localhost:3000`

### 6. First Run - Google OAuth

On your first run:
1. Click "Sync All" in the UI
2. You'll be prompted to authorize the app in your browser
3. Grant access to Calendar, Gmail, and Contacts
4. A `backend/token.json` file will be created with your auth token

## Usage

### Basic Commands

- **Schedule a meeting**: "Meet with Sarah tomorrow at 2pm"
- **Add a task**: "Submit YC application by Friday"
- **Email reminder**: "Email John about the demo"
- **Call reminder**: "Call mom tonight at 7pm"

### Contact Clarification

If FlowPilot doesn't know a contact's email, it will ask:
1. The task will appear in the "Clarify" section
2. Enter the person's email address
3. FlowPilot will remember it for next time

### Sync All

The "Sync All" button will:
1. Sync your Google Contacts
2. Import events from Google Calendar
3. Scan Gmail for actionable tasks
4. Import Canvas/ICS calendar items (if configured)
5. Use AI to estimate deadlines for tasks without due dates
6. Schedule everything on your calendar

## Vercel Deployment

### 1. Install Vercel CLI

```bash
npm install -g vercel
```

### 2. Set Up PostgreSQL Database

1. Go to your Vercel project settings
2. Add Vercel Postgres from the Storage tab
3. The `POSTGRES_URL` environment variable will be set automatically

### 3. Configure Environment Variables

In Vercel project settings, add:

```
GROQ_API_KEY=your_groq_api_key_here
```

For Google API credentials, you need to:

1. Copy the contents of `backend/credentials.json`:
```bash
cat backend/credentials.json | tr -d '\n'
```

2. Copy the contents of `backend/token.json` (after running locally once):
```bash
cat backend/token.json | tr -d '\n'
```

3. In Vercel, add these as environment variables:
   - `GOOGLE_CREDENTIALS` = (contents of credentials.json as a single line)
   - `GOOGLE_TOKEN` = (contents of token.json as a single line)

### 4. Deploy

```bash
vercel --prod
```

## Project Structure

```
yc_proj/
├── backend/
│   ├── main.py              # FastAPI app with all logic
│   ├── credentials.json     # Google OAuth credentials (gitignored)
│   └── token.json          # Google OAuth token (gitignored)
├── frontend/
│   ├── index.html          # Main HTML
│   ├── app.js              # Frontend JavaScript
│   └── style.css           # Styles
├── requirements.txt         # Python dependencies
├── vercel.json             # Vercel configuration
├── .env.example            # Environment variables template
└── README.md               # This file
```

## How It Works

### 1. Natural Language Parsing

When you type a command:
1. Groq LLM parses it into structured task data
2. Extracts: title, due date, duration, and contact name
3. If contact is unknown, asks for clarification

### 2. Smart Scheduling

FlowPilot uses Google Calendar's Free/Busy API to:
1. Find available time slots
2. Respect working hours (9 AM - 6 PM)
3. Avoid conflicts with existing events
4. Schedule during the next available slot

### 3. AI Planning

For tasks without explicit deadlines:
1. Analyzes your calendar context
2. Considers urgency indicators ("ASAP", event names, etc.)
3. Estimates a reasonable deadline
4. Auto-schedules the task

### 4. Gmail Task Extraction

Scans your recent emails for:
- Explicit action verbs (apply, submit, review, complete)
- Deadline mentions (due, deadline)
- Filters out spam, newsletters, and marketing

### 5. Persistent Memory

Uses PostgreSQL to remember:
- Contacts and their emails
- Completed tasks (prevents re-adding from email/ICS)

## Troubleshooting

### "Token expired" error

Your Google OAuth token expired. Delete `backend/token.json` and run the app again to re-authenticate.

### "SCOPES have changed" error

The required permissions changed. Delete `backend/token.json` and re-authenticate.

### Tasks not appearing

1. Check browser console for errors
2. Verify backend is running (`http://localhost:8000/api` should return a message)
3. Check backend logs for error messages

### Google API errors

Make sure you've:
1. Enabled all three APIs (Calendar, Gmail, People) in Google Cloud Console
2. Created OAuth credentials for "Desktop app"
3. Added your email as a test user (if app is not published)

## Security Notes

- Never commit `credentials.json` or `token.json` to version control
- Keep your Groq API key secret
- For production, implement proper rate limiting and authentication
- Review Google's OAuth best practices

## Future Improvements

- [ ] Mobile app
- [ ] Voice input support
- [ ] Multiple calendar support
- [ ] Team scheduling
- [ ] Task prioritization with importance scoring
- [ ] Integration with Slack, Notion, etc.
- [ ] Recurring tasks
- [ ] Time tracking

## License

MIT

## Contributing

This is a hackathon MVP. Feel free to fork and improve!

## Support

For issues or questions, please open an issue on GitHub.
