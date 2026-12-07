# ZuxterX

The React frontend uses Supabase Auth for sessions. Flask checks each access token with Supabase Auth and uses a restricted Postgres login to read and write the private application schema.

## Local development

Install the Python packages from requirements.txt and run python app.py from this directory. Install the frontend packages with npm ci and start Vite with npm run dev. The local app uses http://localhost:5173 and Flask listens on port 5000.

The root .env contains server-only DATABASE_URL (Supabase session pooler), SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and ADMIN_EMAILS. Vite uses VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY. Only these public values belong in the frontend environment. GROQ_API_KEY configures Groq (openai/gpt-oss-120b). BREVO_API_KEY and BREVO_SENDER_EMAIL configure support replies.

## Accounts

Register through Sign Up and confirm the email address. Password recovery uses an emailed link. The Admin tab uses an email listed in ADMIN_EMAILS and the server-only ADMIN_PASSWORD. Admin sessions expire after eight hours and are revoked on logout. Set the Supabase Auth Site URL and allowed redirect URLs to the deployed frontend and local development origin. In Supabase Auth SMTP settings, configure a verified sender address, set Sender name to ZuxterX, and enter the provider SMTP credentials. The Brevo API key for support replies is separate. Verify the From header on a fresh signup confirmation email.

## Database

The private zuxterx schema contains profiles, posts, tickets, achievements, messages and notifications. An Auth trigger creates the profile for each new user. The initial SQL is in backend/schema.sql. The live ZuxterX project already has this schema.
