# LeRobot Video Recordings Viewer

A simple web interface to view, filter, and manage robot video recordings.

## Features

- 📹 View all recorded videos
- 🏷️ Filter videos by task
- 📊 View statistics (total videos, tasks, avg success rate)
- ✏️ Edit success rate directly in browser
- 🎨 Clean, modern UI

## Quick Start

### 1. Start the Server

```bash
cd vid
python3 server.py
```

### 2. Open in Browser

Navigate to: http://localhost:8000

## Usage

### Viewing Videos

- All videos are displayed in a grid
- Click on any video to play
- Videos show:
  - Task name
  - Timestamp
  - Duration and frame count
  - Policy used (if applicable)
  - Robot type
  - Current success rate

### Filtering by Task

- Use the filter tags at the top
- Click on task names to filter
- Multiple tasks can be selected
- Deselect all to show all videos

### Editing Success Rate

1. Find the video you want to update
2. Enter a value (0-100) in the "Success Rate" field
3. Click "Save"
4. The value will be saved to `recordings.json`

Success rates are color-coded:
- 🟢 Green: ≥ 80%
- 🟡 Yellow: 50-79%
- 🔴 Red: < 50%

## File Structure

```
vid/
├── index.html              # Web interface
├── server.py              # Python HTTP server
├── recordings.json        # Video metadata (auto-generated)
├── README.md             # This file
└── YYYY-MM-DD_HH-MM-SS/  # Recording folders
    ├── YYYY-MM-DD_HH-MM-SS.mp4
    └── metadata.json
```

## recordings.json Format

```json
[
  {
    "timestamp": "2025-11-16_14-30-00",
    "video_path": "vid/2025-11-16_14-30-00/2025-11-16_14-30-00.mp4",
    "task": "Push the plate to the middle and grab the block into it.",
    "policy": "/path/to/policy",
    "robot_type": "bi_so100_follower",
    "frame_count": 1000,
    "duration_seconds": 33.33,
    "estimated_success_rate": 85.5
  }
]
```

## Troubleshooting

### Server won't start

- Make sure you're in the `vid/` directory
- Check if port 8000 is already in use
- Try a different port by editing `server.py`

### Videos won't play

- Check that video files exist in the correct location
- Ensure video paths in `recordings.json` are correct
- Try using a different browser (Chrome/Firefox recommended)

### Can't save success rate

- Make sure the server is running
- Check browser console for errors
- Verify write permissions on `recordings.json`

## Requirements

- Python 3.6+
- Modern web browser (Chrome, Firefox, Safari, Edge)
- No additional Python packages required

## Development

The interface is a single HTML file with embedded CSS and JavaScript.
No build process or dependencies required!

To customize:
- Edit `index.html` for UI changes
- Edit `server.py` for backend logic
- All styles are in the `<style>` tag
- All JavaScript is in the `<script>` tag
