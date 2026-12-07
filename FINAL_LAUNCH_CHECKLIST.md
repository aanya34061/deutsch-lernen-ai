# Final Launch Checklist

## Cloudflare Workers AI Preview verification

| Item | Status | Verification evidence | Responsible | Remaining action |
|---|---|---|---|---|
| AI-only backend and frontend changes | COMPLETE | Isolated release worktree contains only 8 AI implementation/test files; unrelated root worktree was not staged or edited. | Engineering | None |
| Backend regression suite | COMPLETE | 152 tests passed using an isolated localhost MongoDB test database. | Engineering | None |
| Frontend regression suite | COMPLETE | 28 tests passed. | Engineering | None |
| Frontend production build | COMPLETE | `vite build` succeeded; Vite emitted an existing large-chunk advisory. | Engineering | Optional future code splitting |
| Preview `AI_PROVIDER` | COMPLETE | Branch-scoped Vercel Preview variable confirmed present. | Engineering | None |
| Preview model variables | COMPLETE | Chat, embedding, and speech model variables confirmed present and branch-scoped. | Engineering | None |
| Preview `AI_API_KEY` | MANUAL ACTION REQUIRED | Sensitive Production value is not readable by the Vercel integration, and no Preview value is present. | Project owner | Enter the Cloudflare token as a sensitive Preview variable in Vercel; do not share it in chat. |
| Preview Cloudflare Account ID and API base URL | MANUAL ACTION REQUIRED | Required by backend configuration; no account ID was available through connected integrations. | Project owner | Supply the Cloudflare Account ID; set the base URL to `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1`. |
| Workers Free plan confirmation | MANUAL ACTION REQUIRED | Plan cannot be verified through connected account access. | Project owner | Confirm the Cloudflare account is on Workers Free before setting the application confirmation flag. |
| Preview deployment | BLOCKED | Deployment would not have valid provider configuration and cannot demonstrate working inference yet. | Engineering | Complete the three owner actions above, then deploy the approved AI-only release to Preview. |
| Actual hosted inference, embeddings, speech, RAG | BLOCKED | No valid Preview token/account configuration or deployment is available to call Cloudflare. | Engineering | Verify actual provider responses after Preview configuration. |
| Production environment and deployment | NOT APPLICABLE | Production changes and deployment are expressly outside this task. | Project owner | None for Preview verification. |

## Required Preview variables

Configure these on the Vercel project `deutsch-lernen-ai`, scoped to Preview branch `codex/vercel-preview-fix`:

- `AI_PROVIDER=cloudflare-workers-ai`
- `AI_API_KEY` (sensitive Cloudflare API token)
- `CLOUDFLARE_ACCOUNT_ID` (Cloudflare account identifier)
- `CLOUDFLARE_WORKERS_FREE_CONFIRMED=true` (only after confirming the plan)
- `AI_API_BASE_URL=https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1`
- `AI_MODEL=@cf/zai-org/glm-4.7-flash`
- `AI_EMBED_MODEL=@cf/google/embeddinggemma-2`
- `AI_WHISPER_MODEL=@cf/openai/whisper-large-v3-turbo`

Never configure the token as a frontend/Vite variable. Production variables remain untouched.
