import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
import json
import time
import sqlite3
import os

BASE_URL = "http://127.0.0.1:8000"

def audit_api():
    print("\n--- API Security & Performance Audit ---")
    
    # Session setup
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    
    def log_in(email, password):
        data = urllib.parse.urlencode({"email": email, "password": password}).encode()
        try:
            req = urllib.request.Request(f"{BASE_URL}/login", data=data)
            resp = opener.open(req)
            return resp.getcode() == 200 or "dashboard" in resp.geturl()
        except Exception as e:
            print(f"Login failed for {email}: {e}")
            return False

    # 1. Test Rep Access
    print("Testing Role: Sales Rep (rep@test.com)")
    if log_in("rep@test.com", "Password123!"):
        # Check Dashboard (RBAC check)
        start = time.time()
        try:
            resp = opener.open(f"{BASE_URL}/dashboard")
            latency = (time.time() - start) * 1000
            print(f"  [VULN] /dashboard access: SUCCESS (200 OK) in {latency:.1f}ms (Should be restricted?)")
        except urllib.error.HTTPError as e:
            print(f"  [OK] /dashboard access: BLOCKED ({e.code})")

        # Check Settings (RBAC check)
        try:
            resp = opener.open(f"{BASE_URL}/settings/roles")
            print(f"  [FAIL] /settings/roles access: SUCCESS (Should be restricted!)")
        except urllib.error.HTTPError as e:
            print(f"  [OK] /settings/roles access: BLOCKED ({e.code})")
        except Exception:
            # Check redirect if 302
            print(f"  [INFO] /settings/roles access: Likely redirected (Standard behavior)")

    # 2. Test Admin Access
    print("\nTesting Role: Admin (admin@test.com)")
    if log_in("admin@test.com", "Password123!"):
        start = time.time()
        try:
            opener.open(f"{BASE_URL}/settings/roles")
            latency = (time.time() - start) * 1000
            print(f"  [OK] /settings/roles access: SUCCESS in {latency:.1f}ms")
        except Exception as e:
            print(f"  [FAIL] /settings/roles access: FAILED ({e})")

def audit_db():
    print("\n--- Database Integrity Audit ---")
    conn = sqlite3.connect("crm.db")
    cursor = conn.cursor()
    
    # 1. Unique Constraints
    print("Checking Unique Constraints:")
    try:
        cursor.execute("INSERT INTO users (email, hashed_password) VALUES ('admin@test.com', 'dummy');")
        print("  [FAIL] Duplicate user email allowed!")
    except sqlite3.IntegrityError:
        print("  [OK] Duplicate user email blocked (IntegrityError)")
    
    # 2. Relationship Checks
    print("Checking Orphaned Leads/Deals:")
    cursor.execute("SELECT COUNT(*) FROM leads WHERE owner_id NOT IN (SELECT id FROM users)")
    orphans = cursor.fetchone()[0]
    if orphans == 0:
        print("  [OK] No orphaned leads found.")
    else:
        print(f"  [FAIL] Found {orphans} leads with invalid owner_id!")

    conn.close()

if __name__ == "__main__":
    try:
        audit_api()
        audit_db()
    except Exception as e:
        print(f"Audit aborted: {e}")
