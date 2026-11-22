import os
import csv
import base64
import email
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
QUERY = 'after:2022/01/01'      # filtrul de căutare (ca în Gmail)
FOLDER = 'emailuri'             # aici se salvează fișierele .eml
INDEX = 'index.csv'             # listă cu data, expeditor, subiect


def get_service():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)


def list_all_ids(service):
    ids = []
    request = service.users().messages().list(
        userId='me', q=QUERY, maxResults=500)
    while request is not None:
        results = request.execute(num_retries=5)
        ids.extend(m['id'] for m in results.get('messages', []))
        request = service.users().messages().list_next(request, results)
    return ids


def header(msg, name):
    value = msg.get(name, '')
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def main():
    service = get_service()
    os.makedirs(FOLDER, exist_ok=True)

    print("Caut mesajele...")
    ids = list_all_ids(service)
    print(f"{len(ids)} mesaje găsite.")

    new_index = not os.path.exists(INDEX)
    with open(INDEX, 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        if new_index:
            writer.writerow(['id', 'data', 'de_la', 'catre', 'subiect', 'marime_kb'])

        total_bytes = 0
        for i, msg_id in enumerate(ids, 1):
            path = os.path.join(FOLDER, f'{msg_id}.eml')
            if os.path.exists(path):
                # deja salvat (scriptul poate fi repornit oricând)
                total_bytes += os.path.getsize(path)
                continue

            try:
                data = service.users().messages().get(
                    userId='me', id=msg_id, format='raw').execute(num_retries=5)
            except Exception as e:
                print(f"Eroare la {msg_id}: {e}")
                continue

            raw = base64.urlsafe_b64decode(data['raw'])
            with open(path, 'wb') as out:
                out.write(raw)
            total_bytes += len(raw)

            msg = email.message_from_bytes(raw)
            try:
                date = parsedate_to_datetime(msg.get('Date')).isoformat()
            except Exception:
                date = msg.get('Date', '')
            writer.writerow([msg_id, date, header(msg, 'From'), header(msg, 'To'),
                             header(msg, 'Subject'), round(len(raw) / 1024, 1)])

            if i % 100 == 0:
                f.flush()
                print(f"{i}/{len(ids)} salvate, {total_bytes / 1024**3:.2f} GB până acum")

    print(f"Gata. {len(ids)} mesaje, {total_bytes / 1024**3:.2f} GB în folderul '{FOLDER}'.")


if __name__ == '__main__':
    main()