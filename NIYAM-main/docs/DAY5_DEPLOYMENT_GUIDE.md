# NIYAM — Deployment & Operations Guide (`v1.0.0`)

**Supported Target:** Private Windows 10/11 Workstation or Internal On-Premises Windows Server behind a TLS-terminating reverse proxy.  
_(Linux, macOS, and cloud-managed container deployments are NOT verified in this release; do not claim cross-OS verification without separate testing.)_

---

## 1. Local Workstation Startup (`start.ps1` / `stop.ps1`)

1. Run `powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1` once after cloning/extracting.
2. Set `GEMINI_API_KEY` (or `LLM_PROVIDER=openai_compatible` + `LLM_BASE_URL` + `LLM_API_KEY` + `LLM_MODEL`) in `.env`.
3. Launch backend and frontend cleanly:
   ```powershell
   .\start.ps1
   ```
4. Access **`http://localhost:3000`** cleanly in the browser (`localhost` matches loopback CORS & `SameSite=Lax` cookies).
5. Stop both processes safely using:
   ```powershell
   .\stop.ps1
   ```

---

## 2. Private Server / On-Premises Deployment Hardening

If hosting NIYAM on a dedicated Windows server for an internal law-firm team:

1. **TLS Reverse Proxy Required:** Place FastAPI (`127.0.0.1:8000`) and the built TanStack/Nitro production server (`node .output/server/index.mjs`, NOT Vite dev mode `--reload`) behind a trusted internal reverse proxy (IIS ARR, Caddy, or Nginx) terminating HTTPS/TLS.
2. **Cookie & Origin Hardening:** Set `COOKIE_SECURE=true`, `ENABLE_LAN_CORS=false`, and explicit `CORS_ORIGINS=https://niyam.internal.example` in `.env` so `niyam_session` cookies carry the `Secure` flag and cross-origin requests remain blocked.
3. **Network Binding:** Bind Uvicorn strictly to `127.0.0.1:8000` behind the proxy — never expose FastAPI port `8000` directly to an untrusted network.
4. **Secret Protection:** Restrict NTFS file permissions on `.env` and `storage\niyam.db` exclusively to the service account running NIYAM.
5. **Persistent Volumes / Paths:** Preserve `.env`, `storage\niyam.db`, `data\uploads\`, and `reports\`. `storage\chroma\` can be rebuilt from SQLite at any time via `/api/retrieval/reindex`.
6. **Log Retention:** Rotate `storage\backend.stdout.log` and `storage\backend.stderr.log` periodically and monitor `llm_usage_logs` retention per firm policy.
7. **Backup & Restore:** Stop services (`.\stop.ps1`), copy `storage\niyam.db`, `data\uploads\`, `reports\`, and `.env` to encrypted backup storage; restore by placing files back and running `python scripts\upgrade_db.py --check`.
8. **Safe Uninstall:** `uninstall.ps1` removes `.venv`, `node_modules`, `.output`, and `.nitro` while preserving `.env`, `storage\`, `data\uploads\`, and `reports\` unless `-RemoveUserData` is explicitly passed.
