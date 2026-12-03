# Vercel multi-service deployment

## Service layout

The repository root `vercel.json` declares two services in one Vercel project:

| Service | Root | Framework | Public route |
|---|---|---|---|
| `sourceiq-api` | `backend` | FastAPI | `/api/*` |
| `frontend` | `frontend` | Vite | `/*` after the API route |

Requests under `/api/` route to FastAPI first. All other paths route to the Vite frontend. The frontend service applies its SPA fallback for client-side routes. The API routes already begin with `/api`, and the frontend API client defaults to the same-origin `/api`; no path-prefix rewriting or `VITE_API_BASE_URL` override is needed. The API docs link uses `/api/docs`.

### Bindings

There are no service bindings. Browser-side frontend code calls the public same-origin `/api` route; it does not make a server-side request to another service. The FastAPI backend calls OpenAI directly using its server-side environment settings. A binding would not apply to browser fetches and must not be invented for this layout.

## Vercel project setup

1. Import the GitHub repository into Vercel with the repository root as the project root. Do not set `frontend` as the project root; the root `vercel.json` coordinates both services.
2. Keep the service definitions and ordered top-level rewrites in `vercel.json`.
3. Add backend-only environment variables in Vercel project settings. Store `OPENAI_API_KEY` there only, never in a `VITE_*` variable or frontend source. `OPENAI_MODEL` and `EXTRACTION_OPENAI_MODEL` are also server-side settings.
4. Enable Vercel Deployment Protection for the project before sharing a demo URL. Top-level project protection covers requests routed to both services.
5. Use `vercel dev` to run both services together locally when the Vercel CLI is installed and authenticated; use `vercel dev --local` for local-only service simulation.

## Deployment limitations and release safety

Vercel Services are currently documented as Beta. The configuration establishes routing and independent builds; it does not migrate the app's persistence layer. SourceIQ currently initializes SQLModel tables in a local SQLite file and stores uploaded documents on the local filesystem. Vercel function filesystems are not a durable shared database or object store. Do not rely on local SQLite or document writes surviving cold starts, concurrent function instances, or redeployments. Before using Vercel for a persistent live demo, move the database to a managed PostgreSQL service and uploaded documents to durable object storage, then verify migrations and extraction end to end.

The app has no application-level authentication or tenant authorization. Enable Vercel Deployment Protection and keep the deployment restricted to invited demo viewers. Do not add real supplier/buyer data or an OpenAI API key until protection and quota are verified. Vercel's service bindings provide reachability, not authorization.

The existing `render.yaml` and split-hosting notes remain an alternative for a demo that keeps SQLite and documents on a persistent service disk; Vercel multi-service mode does not make those local files durable.
