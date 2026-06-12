import urllib.request
import urllib.parse
import json
import os
import io

boundary = '----WebKitFormBoundary7MA4YWxkTrZu0gW'

file_path = 'debug_user_pdf.png'
with open(file_path, 'rb') as f:
    file_data = f.read()

filename = os.path.basename(file_path)

body = bytearray()
body.extend(f'--{boundary}\r\n'.encode('utf-8'))
body.extend(f'Content-Disposition: form-data; name="master_scan"; filename="{filename}"\r\n'.format(filename).encode('utf-8'))
body.extend(b'Content-Type: image/png\r\n\r\n')
body.extend(file_data)
body.extend(b'\r\n')
body.extend(f'--{boundary}--\r\n'.encode('utf-8'))

req = urllib.request.Request('http://127.0.0.1:5000/api/register_answer', data=body)
req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')

try:
    with urllib.request.urlopen(req) as response:
        res = response.read()
        data = json.loads(res.decode('utf-8'))
        
        # Check visually where the file is saved or what it detected
        print("Status", response.status)
        print("Pattern:", data.get("pattern"))
        print("Count:", data.get("count"))
        if data.get("visual_url"):
            print("Visual URL:", data.get("visual_url"))
        
        # To see exactly what answers were registered, we can read the JSON file directly
        answers_file = 'model_answers.json'
        if os.path.exists(answers_file):
            with open(answers_file, 'r', encoding='utf-8') as f:
                ans = json.load(f)
                print("Registered Answers:")
                print(json.dumps(ans, indent=2))
        
except urllib.error.HTTPError as e:
    print('HTTP Error', e.code, e.reason)
    print(e.read().decode('utf-8'))
