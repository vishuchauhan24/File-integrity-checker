import http.server
import socketserver
import json
import hashlib
import os

# --- Configuration ---
PORT = 8001

# --- Core Logic ---
class IntegrityRequestHandler(http.server.BaseHTTPRequestHandler):
    
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204) # No Content
        self.end_headers()

    def do_POST(self):
        try:
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length).decode('utf-8')
            request_data = json.loads(post_data)

            action = request_data.get('action')
            project_id = request_data.get('projectId')
            directory_path = request_data.get('directoryPath')

            if not all([action, project_id, directory_path]):
                self.send_error_response("Missing required data: action, projectId, or directoryPath.")
                return

            if action == 'scan':
                self.handle_scan_request(project_id, directory_path)
            elif action == 'check':
                self.handle_check_request(project_id, directory_path)
            else:
                self.send_error_response("Invalid action specified.")
        
        except Exception as e:
            self.send_error_response(f"Server error: {e}")

    def handle_scan_request(self, project_id, directory_path):
        try:
            integrity_data = self.create_baseline(directory_path)
            self.save_baseline(project_id, integrity_data)
            self.send_json_response({"message": "Baseline created successfully."})
        except Exception as e:
            self.send_error_response(f"Scan failed: {e}")

    def handle_check_request(self, project_id, directory_path):
        try:
            saved_baseline = self.load_baseline(project_id)
            if not saved_baseline:
                self.send_error_response("No baseline found for this project ID. Please create one first.")
                return

            current_state = self.create_baseline(directory_path)
            report = self.compare_baselines(saved_baseline, current_state)
            self.send_json_response({"report": report})
        except Exception as e:
            self.send_error_response(f"Check failed: {e}")

    # RE-ADDED: This method is now needed again on the server
    def create_baseline(self, directory_path):
        baseline = {}
        if not os.path.isdir(directory_path):
            raise FileNotFoundError(f"The directory '{directory_path}' was not found. Make sure it's in the same folder as the server script.")

        for root, _, files in os.walk(directory_path):
            for filename in files:
                file_path = os.path.join(root, filename)
                try:
                    with open(file_path, 'rb') as f:
                        file_hash = hashlib.sha256(f.read()).hexdigest()
                        relative_path = os.path.relpath(file_path, directory_path)
                        baseline[relative_path.replace('\\', '/')] = file_hash
                except Exception:
                    continue
        return baseline

    def save_baseline(self, project_id, data):
        os.makedirs('databases', exist_ok=True)
        file_path = os.path.join('databases', f'{project_id}.json')
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=4)

    def load_baseline(self, project_id):
        file_path = os.path.join('databases', f'{project_id}.json')
        if not os.path.exists(file_path):
            return None
        with open(file_path, 'r') as f:
            return json.load(f)

    def compare_baselines(self, baseline, current_state):
        report = []
        all_files = set(baseline.keys()) | set(current_state.keys())
        for file in all_files:
            if file in baseline and file not in current_state:
                report.append({"status": "DELETED", "file": file})
            elif file in current_state and file not in baseline:
                report.append({"status": "ADDED", "file": file})
            elif baseline.get(file) != current_state.get(file):
                report.append({"status": "MODIFIED", "file": file})
        return report

    def send_json_response(self, data):
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def send_error_response(self, message, code=400):
        self.send_response(code)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({"error": message}).encode('utf-8'))
        
    def do_GET(self):
        if self.path == '/status':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok"}).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")

# --- Server Startup ---
if __name__ == "__main__":
    with socketserver.TCPServer(("", PORT), IntegrityRequestHandler) as httpd:
        print(f"Server running on http://127.0.0.1:{PORT}")
        print("Ready to accept requests.")
        httpd.serve_forever()
