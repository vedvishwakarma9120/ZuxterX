# ZuxterX

ZuxterX students ke liye ek open-source study app hai. Koi bhi ise apne system par chala sakta hai. Isme syllabus se study plan banana, practice questions nikalna, notes summarize karna aur doosre students se connect karna ek hi account se hota hai. Local setup mein React aur Flask tumhare computer par chalte hain. Login aur database ke liye apna Supabase project chahiye, aur AI tools ke liye Groq API key.

[Apne system par setup](#local-setup) · [Feature guide](#feature-guide) · [Project guide / white paper (PDF)](NOTES/ZuxterX-Project-Guide.pdf)

## Feature guide

Sign Up par naam, email aur password do. Confirmation email ka link kholo, phir sign in karo. Desktop par sidebar se tool chuno. Mobile par kuch labels chhote hain, jaise **Plan**, **Connect**, **Badges** aur **Rank**.

| Kya karna hai | Kahan aur kaise |
| --- | --- |
| Exam ki taiyari plan karni hai | **Study Planner** mein syllabus paste karo, available days chuno aur generate karo. Saat din ke physics revision ke liye chapters ki list aur 7 days se shuru karo. |
| Practice karni hai | **Questions** mein topic ya syllabus do aur beginner, advanced ya mixed difficulty chuno. App us input se practice questions banata hai. |
| Notes chhote karne hain | **AI Summary** mein chapter ka text paste karo, style chuno aur generate karo. Teeno study tools ke result ko **Copy** ya **PDF** se save kar sakte ho. |
| Kisi student ko dhoondhna hai | **ZuxterConnect → Search people by name...** mein naam likho. Result chuno, profile aur posts dekho, phir **Follow** karo. |
| Class ke saath kuch share karna hai | **ZuxterConnect → Feed** mein text ya image post karo. Kisi post par comment karo ya share control se recipient chuno. Shared post uski chat mein jaati hai. |
| Private baat karni hai | **Messages** mein conversation kholo. Recipient ki privacy setting tay karti hai kaun message bhej sakta hai. Apni setting, bio aur avatar **Profile** mein badlo. |
| Progress dekhni hai | **Achievements** mein badges aur challenges dekho. **Leaderboard** stored XP ke hisaab se top 10 dikhata hai. **Notifications** mein recent alerts milte hain. |
| Madad chahiye | **Support** mein ticket bhejo. Signed-in users **My Tickets** mein status aur reply dekh sakte hain. Login screen se guest ticket bhi bhej sakte ho. |

## White paper ke graphs

Ye diagrams project guide ke pages 2–8 mein diye gaye workflows ko dikhate hain. XP chart mein har block **5 XP** hai.

### Account aur data ka raasta

```mermaid
flowchart LR
    Browser[React browser app] -->|Signup aur login| Auth[Supabase Auth]
    Auth -->|Session| Browser
    Browser -->|Access token ke saath request| API[Flask]
    API -->|Token verify| Auth
    API -->|Profiles, posts, chats aur tickets| DB[(PostgreSQL)]
    API -->|Study prompt| Groq[Groq]
    API -->|Support reply email| Brevo[Brevo]
```

Signup ke waqt database trigger student ki profile banata hai. Sign in hone par browser Flask se wahi profile load karta hai.

### Study result se progress tak

```mermaid
flowchart TD
    Input[Syllabus ya notes] --> Tool[Plan, Questions ya Summary]
    Tool --> AI[Flask ke through Groq]
    AI --> Result[Browser mein result]
    Result --> Save[Copy ya PDF download]
    Result --> Activity[Alag activity request]
    Activity --> Profile[XP, streak aur badge update]
    Profile --> Rank[Leaderboard]
```

| Save hui activity | XP | Har block 5 XP |
| --- | ---: | --- |
| Study plan | 20 | ████ |
| Question set | 15 | ███ |
| Summary | 10 | ██ |

Teeno activities ek hi din ek-ek baar save hone par **45 XP** aur **ek active day** milta hai. Agar result dikh gaya lekin XP nahi badha, activity request ka status check karo.

### Community aur support

```mermaid
flowchart LR
    Search[Naam search karo] --> Person[Student profile]
    Person --> Follow[Follow]
    Feed[Connect feed] --> Post[Post]
    Post --> Reply[Like ya comment]
    Post --> Share[Recipient ko share]
    Share --> Chat[Direct message]
    Ticket[Member ya guest ticket] --> Admin[Admin queue]
    Admin --> Status[Saved reply aur status]
    Admin --> Email[Brevo se email]
```

## Local setup

Git, Python 3.11+ aur Node.js 22.12+ with npm se shuru karo. Neeche ke commands repository ke us folder mein chalao jahan `package.json` aur `app.py` dono hain.

```sh
git clone https://github.com/vedvishwakarma9120/ZuxterX.git
cd ZuxterX
```

### 1. Apna database aur email login taiyar karo

1. Fresh Supabase project ke SQL Editor mein neeche ka command chalao. Placeholder ki jagah apna unique database password rakho.
   
   ```sql
   CREATE ROLE zuxterx_app LOGIN PASSWORD 'REPLACE_WITH_A_STRONG_PASSWORD';
   ```

2. Usi project mein [backend/schema.sql](backend/schema.sql) ek baar run karo. Ye tables, restricted role ke grants aur signup par profile banane wala trigger install karta hai. Pehla account is step ke baad banao.
3. Supabase Auth mein email/password sign-in aur email confirmation enable karo. Local development ke liye Site URL aur allowed redirect URLs mein `http://localhost:5173` configure karo. Signup aur password recovery emails ke liye Auth SMTP settings mein apne provider ke credentials, verified sender email aur sender name **ZuxterX** do.

### 2. Environment configure karo

Repository root mein `.env` banao. Apne Supabase project ki URL, publishable key aur **session pooler** connection details use karo. Pooler username mein restricted role aur project reference dono rakho. Password mein URL-special characters hon to connection string mein unhe percent-encode karo.

```dotenv
DATABASE_URL=postgresql://zuxterx_app.PROJECT_REF:ENCODED_PASSWORD@SESSION_POOLER_HOST:5432/postgres?sslmode=require
SUPABASE_URL=https://PROJECT_REF.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
VITE_SUPABASE_URL=https://PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
```

In features ke liye isi file mein relevant values add karo. Database password, admin password aur provider keys server par rakho. Browser bundle mein sirf public values ko `VITE_` prefix do.

| Feature | Server variables |
| --- | --- |
| AI study tools | `GROQ_API_KEY` |
| Admin login, moderation aur ticket management | `ADMIN_EMAILS` (comma-separated), `ADMIN_PASSWORD` |
| Support reply ki email delivery | `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` (verified sender) |

### 3. Backend aur frontend chalao

Pehla terminal, Windows PowerShell se:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

macOS ya Linux par pehle terminal ke equivalent commands:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Doosra terminal bhi repository root mein kholo:

```sh
npm ci
npm run dev
```

Browser mein [local app](http://localhost:5173) kholo. [Flask health check](http://localhost:5000/) se database connectivity check karo. Pehli end-to-end check ke liye signup confirm karo, **Study Planner** se ek chhota plan banao aur **Achievements** mein **First Plan** dekho.

### Agar kuch atak jaye

| Symptom | Kahan check karein |
| --- | --- |
| Signup email ya recovery link kaam nahi karta | Supabase Auth ki SMTP settings, spam folder aur redirect URL dekho. |
| Login ke baad profile load nahi hoti | Flask terminal dekho. Dono apps ka Supabase project same hona chahiye. Database role, schema aur signup trigger check karo. |
| AI tool 503 deta hai | Flask ki `GROQ_API_KEY` check karo aur backend restart karo. |
| Ticket mein reply hai, email nahi aayi | Brevo sender verification aur Flask delivery logs dekho. Ticket save aur email delivery alag steps hain. |

## Code mein kahan dekhein

| Kaam | File ya folder |
| --- | --- |
| App navigation aur screens | [App.jsx](src/App.jsx), [components](src/components/) |
| AI forms aur PDF export | [AIPages.jsx](src/components/ai/AIPages.jsx), [pdf.js](src/utils/pdf.js) |
| API routes aur permission checks | [backend/app.py](backend/app.py), [backend/auth.py](backend/auth.py) |
| Database tables aur profile trigger | [backend/schema.sql](backend/schema.sql) |

Repository mein project-wide license file abhi listed nahi hai. Redistribution aur commercial reuse ki terms ke liye maintainer se confirm karein.
