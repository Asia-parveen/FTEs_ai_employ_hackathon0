# Quickstart: Bronze MVP — Digital FTE Foundation

**Feature**: 1-bronze-mvp
**Date**: 2026-01-20

## Prerequisites

Before starting, ensure you have:

1. **Python 3.11+** installed
2. **Obsidian** installed (for viewing the vault)
3. **Gmail account** with API access enabled
4. **Google Cloud Project** with Gmail API enabled

## Setup Steps

### Step 1: Clone and Install

```bash
# Clone the repository
git clone <repository-url>
cd digital-fte

# Install dependencies
pip install -e .
# or with poetry:
poetry install
```

### Step 2: Configure Gmail API

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing
3. Enable the Gmail API
4. Create OAuth 2.0 credentials (Desktop application)
5. Download `credentials.json`
6. Place `credentials.json` in the project root (NOT in the vault)

### Step 3: Set Environment Variables

Create a `.env` file in the project root:

```bash
# .env
VAULT_PATH=/path/to/your/obsidian/vault
GMAIL_CREDENTIALS_PATH=./credentials.json
GMAIL_TOKEN_PATH=./token.json
POLLING_INTERVAL_MINUTES=5
```

### Step 4: Initialize the Vault

```bash
python main.py init
```

This creates:
- `/Needs_Action/` folder
- `/In_Progress/` folder
- `/Pending_Approval/` folder
- `/Approved/` folder
- `/Done/` folder
- `/Logs/` folder
- `Dashboard.md`
- `Company_Handbook.md`

### Step 5: Authenticate Gmail (First Run)

```bash
python main.py auth
```

This opens a browser for Google OAuth. After authentication, `token.json` is created.

### Step 6: Open Vault in Obsidian

1. Open Obsidian
2. Open folder as vault → select `VAULT_PATH`
3. You should see Dashboard.md and the folder structure

## Running the System

### Manual Run (Testing)

```bash
# Run one processing cycle
python main.py run
```

### Scheduled Run (Production)

#### Windows (Task Scheduler)

1. Open Task Scheduler
2. Create Basic Task → "Digital FTE"
3. Trigger: Daily, repeat every 5 minutes
4. Action: Start a program
   - Program: `python`
   - Arguments: `-m src.main run`
   - Start in: `<project-path>`

#### macOS/Linux (Cron)

```bash
# Edit crontab
crontab -e

# Add line (runs every 5 minutes)
*/5 * * * * cd /path/to/digital-fte && python main.py run >> /tmp/fte.log 2>&1
```

## Usage

### Viewing Status

From command line:

```bash
python main.py status
```

Or open `Dashboard.md` in Obsidian to see:
- Task counts per folder
- Recent activity
- System health

### Reviewing Logs

Open `/Logs/YYYY-MM-DD.md` for today's audit trail.

### Modifying Rules

Edit `Company_Handbook.md` to change what actions are simple vs sensitive.

Changes take effect on next run (no restart needed).

### Manual Task Management

- **Dismiss a task**: Move file from `/Needs_Action/` to `/Done/`
- **Re-process a task**: Move file back to `/Needs_Action/`
- **Review processing**: Check the "Processing Notes" section in task files

## Verification Checklist

After setup, verify:

- [ ] `Dashboard.md` exists and shows correct folder counts
- [ ] `Company_Handbook.md` exists with default rules
- [ ] All 6 folders exist in vault
- [ ] `credentials.json` exists (outside vault)
- [ ] `token.json` created after auth
- [ ] `.env` file configured
- [ ] Test email creates task file in `/Needs_Action/`
- [ ] Brain run moves simple task to `/Done/`
- [ ] Log entry created in `/Logs/`

## Troubleshooting

### "Handbook not found" error

Ensure `Company_Handbook.md` exists at vault root with valid YAML frontmatter.

### "Gmail authentication failed"

1. Delete `token.json`
2. Run `python main.py auth` again
3. Complete OAuth flow in browser

### "No new emails detected"

Check:
- Gmail API is enabled in Google Cloud Console
- OAuth scopes include `gmail.readonly`
- Emails exist in inbox (not spam/trash)

### Tasks not appearing in Dashboard

Run the brain loop: `python main.py run`

Dashboard updates only when brain runs.

### Duplicate task files

Check `.processed_emails.json` exists. If corrupted, delete it (will re-process recent emails).

## File Locations

| File | Location | Purpose |
|------|----------|---------|
| `credentials.json` | Project root | Google OAuth credentials |
| `token.json` | Project root | OAuth access token |
| `.env` | Project root | Configuration |
| `.processed_emails.json` | Project root | Email deduplication |
| Vault files | `VAULT_PATH` | All task/status files |

## Next Steps

After Bronze is working:

1. Monitor for 24 hours to verify stability
2. Check logs for any errors
3. Adjust handbook rules as needed
4. Proceed to Silver features (WhatsApp, approval workflow)

## Support

- Check `/Logs/` for error details
- Review `Dashboard.md` for system health
- Constitution and spec files in `/specs/1-bronze-mvp/`
