import html
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

DEFAULT_BASE_URL = "https://book.padelstore.co.il"
DEFAULT_CLUB_SLUG = "hamacabiahramatgan"
COOKIE_FILE = ".session_cookies.json"
GREEN_API_BASE = "https://api.greenapi.com"


class PadelClient:
    def __init__(self, base_url: str, club_slug: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.club_slug = club_slug
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/123.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def load_cookies(self, path: str = COOKIE_FILE) -> bool:
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        self.session.cookies = requests.utils.cookiejar_from_dict(raw)
        return True

    def save_cookies(self, path: str = COOKIE_FILE) -> None:
        raw = requests.utils.dict_from_cookiejar(self.session.cookies)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f, indent=2)

    def _extract_csrf_token(self, html_text: str) -> str:
        match = re.search(r'name="csrf-token" content="([^"]+)"', html_text)
        if not match:
            raise RuntimeError("Could not find CSRF token on sign-in page.")
        return match.group(1)

    def login(self, email: str, password: str) -> None:
        sign_in_url = self._url("/users/sign_in")
        response = self.session.get(sign_in_url, timeout=30)
        response.raise_for_status()
        csrf = self._extract_csrf_token(response.text)

        payload = {
            "authenticity_token": csrf,
            "user[email]": email,
            "user[password]": password,
            "user[remember_me]": "1",
            "commit": "Sign in",
        }
        headers = {
            "Referer": sign_in_url,
            "X-CSRF-Token": csrf,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        post = self.session.post(sign_in_url, data=payload, headers=headers, timeout=30)
        post.raise_for_status()
        if "/users/sign_in" in post.url:
            raise RuntimeError("Login failed (still on sign-in page). Check email/password.")

    def ensure_authenticated(self, email: Optional[str], password: Optional[str]) -> None:
        self.load_cookies()
        try:
            self.discover_context()
            return
        except Exception:
            pass

        if not email or not password:
            raise RuntimeError(
                "Session is not authenticated. Provide --email/--password or set PADEL_EMAIL/PADEL_PASSWORD."
            )
        self.login(email, password)
        self.save_cookies()

    def discover_context(self) -> Tuple[int, int]:
        response = self.session.get(self._url(f"/book/{self.club_slug}"), timeout=30)
        response.raise_for_status()
        if "/account/verify_account" in response.url:
            raise RuntimeError(
                "Your account requires verification on this host. "
                f"Open {self.base_url}/account/verify_account in a browser, "
                "complete verification, then run login and upcoming again."
            )

        text = html.unescape(response.text)
        facility_match = re.search(r'"facility_id"\s*:\s*(\d+)', text)
        user_match = re.search(r'"current_user"\s*:\s*\{[^\}]*"id"\s*:\s*(\d+)', text)

        if not facility_match:
            raise RuntimeError("Could not detect facility_id from booking page.")
        if not user_match:
            raise RuntimeError("Could not detect logged-in user id from booking page.")

        user_id = int(user_match.group(1))
        if user_id == 0:
            raise RuntimeError("Session appears unauthenticated (user id = 0).")

        return int(facility_match.group(1)), user_id

    def get_upcoming_activity(self, facility_id: int, user_id: int) -> Any:
        params = {"user_id": user_id, "facility_id": facility_id}
        response = self.session.get(self._url("/api/users/activity"), params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_available_courts(
        self,
        facility_id: int,
        date: str,
        start_hour: str,
        hour_end: str,
        sport: str = "padel",
        kind: str = "reservation",
    ) -> Any:
        params = {
            "date": date,
            "start_hour": start_hour,
            "hour_end": hour_end,
            "sport": sport,
            "kind": kind,
        }
        response = self.session.get(
            self._url(f"/api/facilities/{facility_id}/available_courts"),
            params=params,
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

    def list_facilities(self) -> List[Dict[str, Any]]:
        response = self.session.get(self._url("/api/facilities"), timeout=30)
        response.raise_for_status()
        data = response.json()
        if isinstance(data, dict) and isinstance(data.get("facilities"), list):
            return data["facilities"]
        if isinstance(data, list):
            return data
        raise RuntimeError("Unexpected facilities response format.")

    def book_court(
        self,
        facility_id: int,
        date: str,
        start_hour: str,
        hour_end: str,
        court_id: int,
        number_of_players: int,
        payment_method: str = "at_counter",
        users: Optional[List[Dict[str, Any]]] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        reservation = {
            "date": date,
            "hour_start": start_hour,
            "hour_end": hour_end,
            "number_of_players": number_of_players,
            "kind": "reservation",
            "court_id": court_id,
        }
        users_payload = users or []

        candidates = [
            (
                "/api/reservations",
                {
                    "booking": {
                        "reservation": reservation,
                        "users": users_payload,
                        "payment": {"payment_method": payment_method},
                    }
                },
            ),
            (
                f"/api/facilities/{facility_id}/reservations",
                {
                    "booking": {
                        "reservation": reservation,
                        "users": users_payload,
                        "payment": {"payment_method": payment_method},
                    }
                },
            ),
            ("/api/reservations", {"reservation": reservation}),
        ]

        if dry_run:
            return {"dry_run": True, "candidates": [{"url": c[0], "payload": c[1]} for c in candidates]}

        errors: List[Dict[str, Any]] = []
        for path, payload in candidates:
            response = self.session.post(
                self._url(path),
                data=json.dumps(payload),
                headers={"Content-Type": "application/json"},
                timeout=30,
            )
            if 200 <= response.status_code < 300:
                try:
                    return {"endpoint": path, "response": response.json()}
                except ValueError:
                    return {"endpoint": path, "response_text": response.text}

            errors.append({"endpoint": path, "status": response.status_code, "body": response.text[:350]})

        raise RuntimeError(
            "Booking failed on all known endpoints. The club may require a slightly different payload.\n"
            + json.dumps(errors, indent=2)
        )


class WhatsAppClient:
    def __init__(self, instance_id: str, token: str) -> None:
        self.instance_id = instance_id
        self.token = token

    def _url(self, method: str) -> str:
        return f"{GREEN_API_BASE}/waInstance{self.instance_id}/{method}/{self.token}"

    def get_groups(self) -> List[Dict[str, Any]]:
        response = requests.get(self._url("getChats"), timeout=30)
        response.raise_for_status()
        chats = response.json()
        return [c for c in chats if str(c.get("id", "")).endswith("@g.us")]

    def send_poll(
        self,
        chat_id: str,
        title: str,
        options: List[str],
        multiple_answers: bool = True,
    ) -> Dict[str, Any]:
        if not chat_id.endswith("@g.us"):
            chat_id = f"{chat_id}@g.us"

        payload = {
            "chatId": chat_id,
            "message": title,
            "options": [{"optionName": item} for item in options[:12]],
            "multipleAnswers": multiple_answers,
        }
        response = requests.post(self._url("sendPoll"), json=payload, timeout=30)
        response.raise_for_status()
        return response.json()


def print_wa_groups(groups: List[Dict[str, Any]]) -> None:
    if not groups:
        print("No WhatsApp groups found.")
        return

    print(f"{'ID':<35} NAME")
    print("-" * 70)
    for group in groups:
        gid = str(group.get("id", "")).replace("@g.us", "")
        name = str(group.get("name") or group.get("chatName") or "(unnamed)")
        print(f"{gid:<35} {name}")
