# ZuxterX

ZuxterX is an open-source study app that students can run on their own computers. With one account, you can turn a syllabus into a study plan, generate practice questions, summarize notes, and connect with other students. React and Flask run locally. You need a Supabase project for sign-in and database storage, and a Groq API key for the AI study tools.

[Local setup](#local-setup) · [Feature guide](#feature-guide) · [Project guide / white paper (PDF)](NOTES/ZuxterX-Project-Guide.pdf)

## Feature guide

On the **Sign Up** screen, enter your name, email, and password. Open the link in your confirmation email, then sign in. On desktop, select a tool from the sidebar. On mobile, some labels are shorter, including **Plan**, **Connect**, **Badges**, and **Rank**.

| Task | How to do it |
| --- | --- |
| Plan exam preparation | In **Study Planner**, paste your syllabus, select the number of days available, and generate a plan. For a week of physics revision, enter your chapter list and select 7 days. |
| Generate practice questions | In **Questions**, enter a topic or syllabus and choose beginner, advanced, or mixed difficulty. |
| Summarize notes | In **AI Summary**, paste the chapter text, choose a style, and generate a summary. All three study tools let you copy the result with **Copy** or download it with **PDF**. |
| Find a student | In **ZuxterConnect**, enter a name in **Search people by name...**. Select a result to view the student's profile and posts, then select **Follow**. |
| Share with classmates | In the **ZuxterConnect** feed, post text or an image. To share an existing post, use its share control and choose a recipient. The post appears in their chat. You can also comment on posts. |
| Send a private message | Open a conversation in **Messages**. The recipient's privacy settings determine who can message them. Update your own settings, bio, and avatar in **Profile**. |
| Track progress | View badges and challenges in **Achievements**. The **Leaderboard** shows the top 10 students by recorded XP. Recent alerts appear in **Notifications**. |
| Get help | Submit a ticket through **Support**. When signed in, you can check its status and read replies in **My Tickets**. Guests can submit a ticket from the login screen. |

## White paper diagrams

These diagrams show the workflows described on pages 2–8 of the project guide.

### Accounts and data flow

```mermaid
flowchart LR
    Browser[React browser app] -->|Sign up or sign in| Auth[Supabase Auth]
    Auth -->|Session| Browser
    Browser -->|Request with access token| API[Flask]
    API -->|Verify token| Auth
    API -->|Profiles, posts, chats, and tickets| DB[(PostgreSQL)]
    API -->|Study prompt| Groq[Groq]
    API -->|Support reply email| Brevo[Brevo]
```

A database trigger creates the student's profile at sign-up. When the student signs in, the browser loads that profile through Flask.

### Study results and progress tracking

```mermaid
flowchart TD
    Input[Syllabus or notes] --> Tool[Plan, Questions, or Summary]
    Tool --> AI[Groq via Flask]
    AI --> Result[Result in browser]
    Result --> Save[Copy or download PDF]
    Result --> Activity[Separate activity request]
    Activity --> Profile[Update XP, streak, and badges]
    Profile --> Rank[Leaderboard]
```

| Recorded activity | XP | Each block represents 5 XP |
| --- | ---: | --- |
| Study plan | 20 | ████ |
| Question set | 15 | ███ |
| Summary | 10 | ██ |

Recording each activity once on the same day earns **45 XP** and counts as **one active day**. If a result appears but your XP stays the same, check the status of the activity request.

### Community and support

```mermaid
flowchart LR
    Search[Search by name] --> Person[Student profile]
    Person --> Follow[Follow]
    Feed[Connect feed] --> Post[Post]
    Post --> Reply[Like or comment]
    Post --> Share[Share with a recipient]
    Share --> Chat[Direct message]
    Ticket[Member or guest ticket] --> Admin[Admin queue]
    Admin --> Status[Saved reply and ticket status]
    Admin --> Email[Email via Brevo]
```

## Local setup

Install Git, Python 3.11 or later, and Node.js 22.12 or later with npm. Clone the repository, then run the setup commands from the directory containing both `package.json` and `app.py`.

```sh
git clone https://github.com/vedvishwakarma9120/ZuxterX.git
cd ZuxterX
```

### 1. Set up the database and email sign-in

1. In the SQL Editor of a new Supabase project, run the following command. Replace the placeholder with a strong, unique database password.

   ```sql
   CREATE ROLE zuxterx_app LOGIN PASSWORD 'REPLACE_WITH_A_STRONG_PASSWORD';
   ```

2. Run [backend/schema.sql](backend/schema.sql) once in the same project. It creates the tables, grants permissions to the restricted role, and installs the trigger that creates a profile at sign-up. Create your first account after this step.
3. In Supabase Auth, enable email/password sign-in and email confirmation. For local development, set the Site URL to `http://localhost:5173` and add it to the allowed redirect URLs. For sign-up and password recovery emails, enter your provider credentials and verified sender email in the Auth SMTP settings. Set the sender name to **ZuxterX**.

### 2. Configure the environment

Create a `.env` file in the repository root. Use your Supabase project URL, publishable key, and **session pooler** connection details. Include both the restricted role name and the project reference in the pooler username. Percent-encode any URL-special characters in the password when building the connection string.

```dotenv
DATABASE_URL=postgresql://zuxterx_app.PROJECT_REF:ENCODED_PASSWORD@SESSION_POOLER_HOST:5432/postgres?sslmode=require
SUPABASE_URL=https://PROJECT_REF.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
VITE_SUPABASE_URL=https://PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
```

Add the variables for the features you use to the same file. Keep the database password, admin password, and provider keys on the server. Use the `VITE_` prefix only for public values included in the browser bundle.

| Feature | Server variables |
| --- | --- |
| AI study tools | `GROQ_API_KEY` |
| Admin login, moderation, and ticket management | `ADMIN_EMAILS` (comma-separated), `ADMIN_PASSWORD` |
| Support reply emails | `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` (verified sender) |

### 3. Start the backend and frontend

On Windows, start the backend in a PowerShell terminal.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux, start the backend with these commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open a second terminal in the repository root and start the frontend.

```sh
npm ci
npm run dev
```

Open the [local app](http://localhost:5173) in your browser. Use the [Flask health check](http://localhost:5000/) to verify database connectivity. To test the full workflow, confirm your account, generate a short plan in **Study Planner**, and check **Achievements** for the **First Plan** badge.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| The sign-up email or recovery link does not work | Check your spam folder, the Supabase Auth SMTP settings, and the redirect URL. |
| The profile does not load after sign-in | Check the Flask terminal. Verify that the frontend and backend use the same Supabase project, then check the database role, schema, and sign-up trigger. |
| An AI tool returns HTTP 503 | Check the Flask server's `GROQ_API_KEY` and restart the backend. |
| A ticket shows a reply, but the email has not arrived | Check sender verification in Brevo and the Flask delivery logs. Saving the reply and delivering the email are separate steps. |

## Code reference

| Area | File or folder |
| --- | --- |
| App navigation and screens | [App.jsx](src/App.jsx), [components](src/components/) |
| AI forms and PDF export | [AIPages.jsx](src/components/ai/AIPages.jsx), [pdf.js](src/utils/pdf.js) |
| API routes and permission checks | [backend/app.py](backend/app.py), [backend/auth.py](backend/auth.py) |
| Database tables and profile trigger | [backend/schema.sql](backend/schema.sql) |

The repository currently has no project-wide license file. Check with the maintainer about terms for redistribution and commercial reuse.

