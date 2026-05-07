# Google Flow Video Automation

Automated system to extract images from Google Docs and generate videos using Google Flow, with a REST API for integration.

## ðŸŽ¯ What This Project Does

1. **Extracts images from a Google Doc** â€” Parses a structured table containing image frames (start/end) and prompts
2. **Uploads frames to Google Flow** â€” Configures video settings (1080p, 16:9 aspect ratio)
3. **Pastes prompts and generates videos** â€” Automates text entry and video generation
4. **Downloads 1080p videos** â€” Automatically saves generated videos to disk
5. **Provides REST API** â€” Allows external tools (like project managers) to trigger batch jobs

**Example workflow:**
- Google Doc contains: Row 1 | start_frame.jpg | end_frame.jpg | "Generate a sunset video"
- System uploads both images to Flow, pastes the prompt, generates video, downloads 1080p MP4
- Results saved to `videos/` folder

---

## ðŸ“‹ Prerequisites

### Software Required
- **Python 3.10+** â€” Language runtime
- **Brave Browser** â€” For Google authentication and automation (must be logged into Google)
- **Google Account** â€” With access to the Google Doc and Google Flow

### Setup Steps

1. **Clone or download this project**
   ```bash
   cd d:\Video generator
   ```

2. **Create a Python virtual environment**
   ```bash
   python -m venv .venv
   ```

3. **Activate virtual environment**
   ```bash
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   
   # Or Windows CMD:
   .venv\Scripts\activate.bat
   ```

4. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

5. **Create `.env` file** in project root with:
   ```
   GOOGLE_DOC_ID=your_google_doc_id_here
   ```
   
   Find your Google Doc ID:
   - Open your Google Doc in browser
   - Copy from URL: `docs.google.com/document/d/`**`PASTE_THIS_PART`**`/edit`

6. **Launch Brave in debug mode** (required for automation)
   ```bash
   # Windows: Double-click this file
   launch_brave_debug.bat
   
   # Or run manually:
   "C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe" --remote-debugging-port=9222 --profile-directory=Default
   ```

   âœ… **Important**: Brave must be logged into your Google account and stay open during automation

---

## ðŸš€ Usage

### Option 1: Command Line (Simple)

Run a single row:
```bash
python automation_runner.py --start-row 1 --end-row 1
```

Run multiple rows:
```bash
python automation_runner.py --start-row 1 --end-row 8
```

Run all rows (from row 1 to end):
```bash
python automation_runner.py
```

### Option 2: Web UI Dashboard (Browser-based)

```bash
python api_dashboard_server.py
```

Then open: **http://localhost:5001** in your browser

- Enter start/end row numbers
- Click "Start Automation"
- Watch live logs update in real-time
- Auto-refreshes every 5 seconds

### Option 3: REST API (For Project Manager / External Tools)

Launch the API server:
```bash
python api_dashboard_server.py
```

Then use these endpoints:

#### **Create a new job**
```bash
curl -X POST http://localhost:5001/api/jobs \
  -H "Content-Type: application/json" \
  -d '{"start_row": 1, "end_row": 8}'
```

Response:
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "queued",
  "start_row": 1,
  "end_row": 8
}
```

#### **Check job status**
```bash
curl http://localhost:5001/api/jobs/550e8400-e29b-41d4-a716-446655440000
```

Response:
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "start_row": 1,
  "end_row": 8,
  "started_at": "2026-05-07T16:00:00",
  "finished_at": "2026-05-07T16:45:30",
  "result": {
    "success": [1, 2, 3, 4, 5, 6, 7, 8],
    "failed": []
  },
  "error": null
}
```

#### **Get live logs for a job**
```bash
curl http://localhost:5001/api/jobs/550e8400-e29b-41d4-a716-446655440000/logs
```

Response:
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "logs": [
    "[16:00:00] Starting automation for rows 1 to 8",
    "[16:00:05] Row 1: Uploading start frame...",
    "[16:02:30] Row 1: Video generated successfully",
    "[16:02:35] Row 1: Downloaded to videos/row_001_*.mp4"
  ]
}
```

#### **List all jobs**
```bash
curl http://localhost:5001/api/jobs
```

Response:
```json
[
  {
    "job_id": "550e8400-e29b-41d4-a716-446655440000",
    "status": "completed",
    "start_row": 1,
    "end_row": 8,
    "started_at": "2026-05-07T16:00:00",
    "finished_at": "2026-05-07T16:45:30"
  }
]
```

---

## ðŸ“ Project Structure

```
d:\Video generator/
â”œâ”€â”€ config.py                    # Central configuration (paths, timeouts, selectors)
â”œâ”€â”€ automation_runner.py                      # Orchestrator & CLI entry point
â”œâ”€â”€ api_dashboard_server.py                    # Flask web UI + REST API server
â”œâ”€â”€ requirements.txt             # Python dependencies
â”œâ”€â”€ .env                         # Configuration (GOOGLE_DOC_ID) â€” not in repo
â”œâ”€â”€ launch_brave_debug.bat       # Batch file to launch Brave in debug mode
â”œâ”€â”€ README.md                    # This file
â”‚
â”œâ”€â”€ modules/
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ brave_browser_cdp.py               # Brave CDP connection
â”‚   â”œâ”€â”€ google_doc_row_extractor.py        # Google Doc parsing & image download
â”‚   â”œâ”€â”€ google_flow_automation.py       # Google Flow UI automation
â”‚   â””â”€â”€ output_manager.py            # Output management & failure logging
â”‚
â”œâ”€â”€ videos/                      # Generated videos (output)
â”œâ”€â”€ images/                      # Downloaded frames from Google Doc
â””â”€â”€ logs/
    â”œâ”€â”€ run.log                  # Main execution log
    â””â”€â”€ failed_rows.json         # Failed row details for debugging
```

---

## ðŸ”§ How It Works (Architecture)

### Phase 1: Browser Connection
- Connects to Brave via Chrome DevTools Protocol (CDP) on port 9222
- Uses existing Google authentication session

### Phase 2: Document Extraction
- Fetches Google Doc as HTML
- Parses table: `NUMBER | START FRAME | END FRAME | PROMPT`
- Downloads each image and detects format (JPG, PNG, WebP)
- Saves to `images/row{N}_start.{ext}` / `images/row{N}_end.{ext}`

### Phase 3: Video Generation Loop
For each row:
1. **Create new Flow project**
2. **Apply config** â€” Set Video output, Frames input, 16:9 aspect, 1x zoom
3. **Upload frames** â€” Start and End images
4. **Paste prompt** â€” Populate text field
5. **Monitor generation** â€” Poll for completion (up to 10 minutes)
6. **Download 1080p** â€” Interact with Flow's download menu

### Phase 4: Output Management
- Saves videos to `videos/row_{number}_*.mp4`
- Logs failures to `logs/failed_rows.json`
- Prints summary with success/failure counts

---

## âš™ï¸ Configuration

Edit [config.py](config.py) to customize:

```python
# Timeouts
GENERATION_TIMEOUT = 600_000     # Max wait for video generation (10 min)
IMAGE_RENDER_TIMEOUT = 120_000   # Max wait for frame upload (2 min)

# Paths
VIDEOS_DIR = Path("videos")
IMAGES_DIR = Path("images")

# Flow UI Selectors (Radix components)
FLOW_SELECTORS = {
    "Video": "button[id^='radix-'][id$='-trigger-VIDEO']",
    ...
}
```

---

## ðŸ› Troubleshooting

### âŒ "Could not connect to Brave at http://localhost:9222"
**Solution:** Launch Brave in debug mode:
```bash
launch_brave_debug.bat
```
Then run automation again.

### âŒ "No rows found in the Google Doc"
**Solution:** Verify Google Doc has correct table format:
```
NUMBER | START FRAME | END FRAME | PROMPT
1      | image1.jpg  | image2.jpg| Generate sunset video
2      | image3.jpg  | image4.jpg| Create night sky
```

### âŒ Row keeps failing on "Resolution selector timeout"
**Solution:** 
- Ensure Brave has stable internet connection
- Check that Google Flow is accessible (try manually navigating to flow.google.com)
- Review logs: `type logs/failed_rows.json`

### âŒ Videos downloaded but still marked as "failed"
**Solution:** Check `logs/run.log` for exact error. Common causes:
- Timeout waiting for download completion
- Video generation took longer than timeout (increase `GENERATION_TIMEOUT` in config.py)

### âŒ "Timeout waiting for more button" or similar UI errors
**Solution:** Google Flow UI may have changed. Check [google_flow_automation.py](modules/google_flow_automation.py) for selector updates or open an issue.

---

## ðŸ“Š Monitoring & Logs

**Real-time logs:**
- Web UI: http://localhost:5001 (auto-refresh)
- Terminal: Direct output when running CLI

**Log files:**
```bash
# Full execution log
cat logs/run.log

# Failed rows with error details
type logs/failed_rows.json

# Video output
dir videos/
```

---

## ðŸ” Security & Privacy

- **No external API calls** â€” All automation is local (browser-based)
- **No data uploaded** â€” Images and prompts stay on your machine
- **Brave authentication** â€” Leverages your existing Google session (no credentials stored)
- **.env not in repo** â€” Google Doc ID kept local only

---

## ðŸ“¦ Dependencies

See [requirements.txt](requirements.txt):

- **Playwright 1.44.0** â€” Browser automation via CDP
- **BeautifulSoup 4.12.3** â€” HTML parsing
- **Flask 3.0.0+** â€” Web UI & REST API
- **python-dotenv 1.0.0** â€” .env configuration
- **lxml 5.0.0+** â€” XML/HTML processing
- **requests 2.31.0** â€” HTTP requests
- **pyperclip 1.8.2** â€” Clipboard operations

---

## ðŸš¦ Performance Tips

1. **Fast machines** â€” Reduce timeouts in config.py
2. **Slow internet** â€” Increase `GENERATION_TIMEOUT` and `IMAGE_RENDER_TIMEOUT`
3. **Batch runs** â€” Use `--start-row X --end-row Y` to process in chunks
4. **Monitor logs** â€” Watch logs to catch early failures and adjust

---

## ðŸ“ Example: Calling API from Project Manager Tool

Python example:
```python
import requests
import time

# Create job
response = requests.post(
    'http://localhost:5001/api/jobs',
    json={'start_row': 1, 'end_row': 5}
)
job_data = response.json()
job_id = job_data['job_id']

# Poll for completion
while True:
    status_response = requests.get(f'http://localhost:5001/api/jobs/{job_id}')
    status_data = status_response.json()
    
    if status_data['status'] == 'completed':
        print(f"âœ… Complete! {len(status_data['result']['success'])} videos generated")
        break
    
    print(f"â³ Still running...")
    time.sleep(5)
```

JavaScript/Node.js example:
```javascript
async function runAutomation() {
  const job = await fetch('http://localhost:5001/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ start_row: 1, end_row: 5 })
  }).then(r => r.json());

  const jobId = job.job_id;
  
  // Poll for status
  let status = 'running';
  while (status === 'running') {
    const result = await fetch(`http://localhost:5001/api/jobs/${jobId}`)
      .then(r => r.json());
    status = result.status;
    console.log(`Status: ${status}`);
    await new Promise(r => setTimeout(r, 5000));
  }
  
  console.log('âœ… Done!', result);
}
```

---

## ðŸ“ž Support

For issues or questions:
1. Check [Troubleshooting](#-troubleshooting) section
2. Review logs in `logs/run.log` and `logs/failed_rows.json`
3. Ensure Brave is running in debug mode (`launch_brave_debug.bat`)
4. Verify Google Doc ID in `.env` is correct

---

## ðŸ“„ License

This project is for automation and integration purposes.

---

**Last Updated:** May 2026  
**Tested with:** Python 3.14, Playwright 1.44.0, Brave Browser


