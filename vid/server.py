#!/usr/bin/env python3
"""
Simple HTTP server for LeRobot video recordings viewer.
Serves static files and handles JSON updates.
"""

import json
import os
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse

class RecordingsHandler(SimpleHTTPRequestHandler):
    """Custom handler for serving files and handling JSON updates."""
    
    def __init__(self, *args, **kwargs):
        # Set the directory to serve
        super().__init__(*args, directory=str(Path(__file__).parent), **kwargs)
    
    def end_headers(self):
        """Add CORS headers and disable caching for JSON files."""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        # Disable caching for JSON files
        if self.path.endswith('.json') or '.json?' in self.path:
            self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate, max-age=0')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Expires', '0')
            self.send_header('Last-Modified', self.date_time_string())
        super().end_headers()
    
    def do_OPTIONS(self):
        """Handle OPTIONS request for CORS."""
        self.send_response(200)
        self.end_headers()
    
    def do_POST(self):
        """Handle POST request to save recordings."""
        parsed_path = urlparse(self.path)
        
        if parsed_path.path == '/save':
            # Read the request body
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            
            try:
                # Parse JSON data
                recordings = json.loads(post_data.decode('utf-8'))
                
                # Save to recordings.json
                recordings_file = Path(__file__).parent / 'recordings.json'
                with open(recordings_file, 'w') as f:
                    json.dump(recordings, f, indent=2)
                
                # Send success response
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'status': 'success'}).encode())
                
                print(f"✅ Updated recordings.json with {len(recordings)} entries")
                
            except Exception as e:
                # Send error response
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'status': 'error', 'message': str(e)}).encode())
                print(f"❌ Error saving recordings: {e}")
        else:
            self.send_response(404)
            self.end_headers()
    
    def log_message(self, format, *args):
        """Custom log format."""
        print(f"[{self.log_date_time_string()}] {format % args}")


def clean_recordings_json():
    """Remove entries for videos that no longer exist."""
    vid_dir = Path(__file__).parent
    recordings_file = vid_dir / 'recordings.json'
    
    if not recordings_file.exists():
        return
    
    try:
        with open(recordings_file, 'r') as f:
            recordings = json.load(f)
        
        initial_count = len(recordings)
        valid_recordings = []
        
        for recording in recordings:
            video_path = vid_dir / recording['video_path']
            if video_path.exists():
                valid_recordings.append(recording)
            else:
                print(f"  ✗ Removing missing video: {recording['video_path']}")
        
        if len(valid_recordings) < initial_count:
            with open(recordings_file, 'w') as f:
                json.dump(valid_recordings, f, indent=2)
            print(f"  ✓ Cleaned recordings.json: {initial_count} → {len(valid_recordings)} entries")
        else:
            print(f"  ✓ All {initial_count} video(s) exist")
            
    except Exception as e:
        print(f"  ⚠ Error cleaning recordings.json: {e}")


def main():
    """Start the server."""
    port = 8000
    server_address = ('', port)
    
    # Change to vid directory
    vid_dir = Path(__file__).parent
    os.chdir(vid_dir)
    
    # Clean up recordings.json on startup
    print("\nCleaning recordings database...")
    clean_recordings_json()
    
    print(f"""
╔════════════════════════════════════════════════════════╗
║                                                        ║
║         🤖 LeRobot Video Recordings Server            ║
║                                                        ║
╚════════════════════════════════════════════════════════╝

Server running at:
  → http://localhost:{port}
  → http://127.0.0.1:{port}

Serving from: {vid_dir}

Press Ctrl+C to stop the server
""")
    
    try:
        httpd = HTTPServer(server_address, RecordingsHandler)
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n\n✋ Server stopped by user")
        httpd.shutdown()


if __name__ == '__main__':
    main()
