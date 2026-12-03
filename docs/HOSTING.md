# Hosting SourceIQ for a live demo

## Recommended deployment

Host the React/Vite frontend on Vercel and the FastAPI backend on Render. The backend currently stores its SQLite database and uploaded source documents on local disk. Vercel's Python functions are serverless, so they are not a safe fit for this storage layout without a database/object-storage migration. Render supports FastAPI services and a persistent disk; this keeps the existing backend architecture intact for a single-instance demo.

This setup uses the existing stack. It does not make SourceIQ production-ready or add authentication.

## Important access limitation

The application currently has no user authentication or authorization. CORS only controls browser-origin access; it does not protect the API from direct HTTP clients. Do not put real supplier or buyer data in this deployment, and do not configure an OpenAI key while the unauthenticated API is publicly reachable. For a private demonstration, add application-level authentication or an identity-aware gateway in front of both the frontend and API before sharing the URL. The existing OpenAI quota issue is separate and will still need to be resolved for live AI features.

## Deploy the API to Render

1. Commit and push the reviewed application version to the GitHub repository. Do not include `.env`, local databases, uploaded documents, or credentials.
2. In Render, create a Blueprint from the repository. Render reads the root `render.yaml` and proposes a Singapore Python web service with a persistent disk mounted at `/var/data`.
3. Confirm the paid service/disk cost shown by Render before creating it. The disk is required because uploads and SQLite are written to disk. The disk-backed service is single-instance and deploys can briefly interrupt service.
4. Set the Blueprint's `CORS_ORIGINS` value to a JSON array containing the exact Vercel production origin, for example `["https://your-project.vercel.app"]`.
5. Do not set `OPENAI_API_KEY` or `OPENAI_MODEL` until API access is protected. If authentication is added later, set those values in Render's environment settings, never in Git or Vite variables.
6. Wait for the deploy to become healthy. Verify `https://<render-service>.onrender.com/api/health` returns `{"status":"ok","database":"ok"}`.

The first deployment creates an empty database. To create the synthetic demonstration RFx, use **Open seeded demo draft** in the app, or use the existing idempotent demo-open workflow. Existing local SQLite state is not copied by this Blueprint; migrate/export it deliberately if it must be preserved.

## Deploy the frontend to Vercel

1. Import the same GitHub repository into Vercel.
2. Set **Root Directory** to `frontend` and use the Vite framework preset. The checked-in `frontend/vercel.json` specifies the build and SPA route fallback.
3. Set the production environment variable `VITE_API_BASE_URL` to `https://<render-service>.onrender.com/api` (no trailing slash).
4. Deploy and verify the home page, event listing, a draft workflow, and `/api/health` through the app.

The Vercel origin must exactly match the `CORS_ORIGINS` value on Render. Update the Render value and redeploy if the Vercel production domain changes.

## Netlify alternative for the frontend

The frontend can instead be deployed as a Netlify static site with base directory `frontend`, build command `npm run build`, publish directory `dist`, and `VITE_API_BASE_URL` set to the Render API URL. Add a single page redirect from `/*` to `/index.html` with status `200`. Keep the FastAPI API on Render; this repository does not contain a Netlify-native FastAPI backend.

## Current limitations

- No account login, user authorization, tenant isolation, or production API rate limiting.
- No migration path for copying the current ignored local database and uploaded object directory.
- SQLite on a single persistent disk is suitable only for a small, single-instance demo. Scale-out requires a managed database and shared object storage.
- AI remains dependent on valid server-side OpenAI credentials and available project quota.
- This deployment guide and configuration do not mean the app has been published or that deployment has been tested against provider accounts.
